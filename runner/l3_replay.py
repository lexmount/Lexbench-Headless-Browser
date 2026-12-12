"""Exact, offline HTTP(S) replay owned by the fixture server.

Archives are private runtime artifacts. This module never opens an upstream
socket: a miss closes the client connection, including inside CONNECT tunnels.
"""
from __future__ import annotations

import base64
import copy
import gzip
import functools
import hashlib
import http.server
import json
import pathlib
import re
import socket
import ssl
import subprocess
import tempfile
import threading
import urllib.parse
import zlib
from typing import Any

from runner.l3 import file_digest

ARCHIVE_LOCK = threading.RLock()

FORMAT = "lexbench-replay/1"
DROP_HEADERS = {"content-encoding", "content-length", "transfer-encoding",
                "connection", "proxy-connection", "keep-alive", "trailer", "upgrade"}
TOKEN = re.compile(r"\{\{gold:([a-z0-9_]+)\}\}")


def request_key(method: str, url: str, body: bytes = b"") -> tuple[str, str, str]:
    # Preserve query order, escapes, trailing slash and scheme. No path fallback.
    return method, url, hashlib.sha256(body).hexdigest()


def sanitize_headers(headers: dict[str, str], body: bytes) -> dict[str, str]:
    out = {}
    connection = str(headers.get("connection", headers.get("Connection", "")))
    dropped = DROP_HEADERS | {v.strip().lower() for v in connection.split(",")}
    for key, value in headers.items():
        key = key.lower()
        if key in dropped or key in out:
            continue
        if not re.fullmatch(r"[!#$%&'*+.^_`|~0-9a-z-]+", key):
            raise ValueError("invalid archive header name")
        out[key] = str(value).splitlines()[0].strip() if str(value).splitlines() else ""
        if "\0" in out[key]:
            raise ValueError("invalid archive header value")
    ct = out.get("content-type", "")
    if body and ("text/html" in ct.lower() or not ct) and "charset=" not in ct.lower():
        try:
            body.decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            pass
        else:
            out["content-type"] = (ct or "text/html") + "; charset=utf-8"
    return out


class Archive:
    def __init__(self, data: Any):
        if not isinstance(data, dict) or data.get("format") != FORMAT:
            raise ValueError("unsupported replay archive format")
        self.data = data
        self.records = {}
        if not isinstance(data.get("gold"), dict) or not isinstance(data.get("records"), list):
            raise ValueError("archive requires gold and records")
        for rec in data["records"]:
            if (not isinstance(rec, dict) or not {"method", "url", "request_body_sha256", "status", "headers", "body"} <= set(rec)
                    or not isinstance(rec["method"], str) or not isinstance(rec["url"], str)
                    or not isinstance(rec["headers"], dict) or type(rec["status"]) is not int):
                raise ValueError("malformed archive response record")
            method, url = rec["method"], rec["url"]
            if method != method.upper() or urllib.parse.urlsplit(url).scheme not in {"http", "https"}:
                raise ValueError("invalid archive request")
            digest = rec["request_body_sha256"]
            if not re.fullmatch("[0-9a-f]{64}", digest):
                raise ValueError("invalid request body digest")
            key = method, url, digest
            body = base64.b64decode(rec["body"], validate=True)
            if not 200 <= rec["status"] <= 599:
                raise ValueError("invalid archive status")
            headers = sanitize_headers(rec["headers"], body)
            if 300 <= rec["status"] < 400 and rec["status"] != 304 and "location" not in headers:
                raise ValueError("redirect missing Location")
            value = {"status": rec["status"], "headers": headers, "body": body,
                     "resource_type": rec.get("resource_type", "")}
            if key in self.records:
                raise ValueError("duplicate archive request key")
            self.records[key] = value
        if not self.records:
            raise ValueError("empty replay archive")

    @classmethod
    def load(cls, path: pathlib.Path, expected_sha256: str | None = None) -> Archive:
        path = path.resolve()
        with ARCHIVE_LOCK:
            stat = path.stat()
            if expected_sha256 and file_digest(path) != expected_sha256:
                raise ValueError("replay archive checksum mismatch")
            return _load_archive(path, stat.st_mtime_ns, stat.st_size)

    def verify_recipe(self, spec: dict[str, Any], root: pathlib.Path) -> None:
        path = root / spec["env"]["archive"]["recipe"]
        if file_digest(path) != self.data.get("recipe_sha256"):
            raise ValueError("archive was recorded with a different recipe checksum")
        recipe = json.loads(path.read_text())
        if recipe.get("recorder_sha256") != self.data.get("recorder_sha256"):
            raise ValueError("archive recorder pin differs from recipe")

    def lookup(self, method: str, url: str, body: bytes = b"") -> dict[str, Any] | None:
        return self.records.get(request_key(method, url, body))

    def resolve(self, value: Any) -> Any:
        if isinstance(value, dict):
            return {k: self.resolve(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self.resolve(v) for v in value]
        if isinstance(value, str):
            def replacement(match):
                result = self.data["gold"].get(match[1])
                if not isinstance(result, str):
                    raise ValueError(f"archive gold missing: {match[1]}")
                return result
            return TOKEN.sub(replacement, value)
        return value


@functools.lru_cache(maxsize=128)
def _load_archive(path: pathlib.Path, mtime_ns: int, size: int) -> Archive:
    try:
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            return Archive(json.load(stream))
    except (TypeError, KeyError, AttributeError, EOFError, zlib.error) as exc:
        raise ValueError(f"malformed replay archive: {exc}") from exc


class ReplayProxy:
    def __init__(self, archive: Archive, tls: ssl.SSLContext, entry_url: str):
        self.archive, self.tls, self.entry_url = archive, tls, entry_url
        self._lock = threading.RLock()
        self._requests: list[dict[str, Any]] = []
        proxy = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def setup(self):
                super().setup()
                self.connection.settimeout(10)

            def __getattr__(self, name):
                if name.startswith("do_"):
                    return self.replay
                raise AttributeError(name)

            def log_message(self, *args):
                pass

            def do_CONNECT(self):
                # No tunnel to the origin is ever opened. Only local TLS.
                if not re.fullmatch(r"[A-Za-z0-9.-]+:[0-9]{1,5}", self.path):
                    self.abort()
                    return
                self.send_response_only(200, "Connection Established")
                self.end_headers()
                try:
                    wrapped = proxy.tls.wrap_socket(self.connection, server_side=True)
                    self.connection = wrapped
                    self.rfile = wrapped.makefile("rb")
                    self.wfile = wrapped.makefile("wb")
                    self.tunnel_host = self.path
                    self.close_connection = False
                    self.handle_one_request()
                except (OSError, ssl.SSLError):
                    self.close_connection = True

            def abort(self):
                self.close_connection = True
                try:
                    self.connection.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

            def replay(self):
                self.connection.settimeout(10)
                if self.headers.get("Transfer-Encoding") or not self.headers.get("Content-Length", "0").isdigit():
                    self.abort()
                    return
                length = int(self.headers.get("Content-Length", "0"))
                if length > 1024 * 1024:
                    self.abort()
                    return
                body = self.rfile.read(length)
                if hasattr(self, "tunnel_host"):
                    host = self.tunnel_host.removesuffix(":443")
                    url = "https://" + host + self.path
                else:
                    url = self.path
                rec = proxy.archive.lookup(self.command, url, body)
                with proxy._lock:
                    proxy._requests.append({"method": self.command, "url": url,
                        "body_sha256": hashlib.sha256(body).hexdigest(), "hit": rec is not None,
                        "destination": self.headers.get("Sec-Fetch-Dest", "") or (rec.get("resource_type", "") if rec else ""),
                        "status": rec["status"] if rec else None})
                if rec is None:
                    self.abort()
                    return
                self.send_response_only(rec["status"])
                for name, value in rec["headers"].items():
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(rec["body"])))
                self.send_header("Connection", "close")
                self.end_headers()
                try:
                    if self.command != "HEAD":
                        self.wfile.write(rec["body"])
                except OSError:
                    pass
                self.close_connection = True

            do_GET = do_POST = do_HEAD = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = replay

        class OfflineServer(http.server.ThreadingHTTPServer):
            request_queue_size = 128
        self.server = OfflineServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.url = "http://127.0.0.1:" + str(self.server.server_port)
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()

    def receipt(self) -> dict[str, Any]:
        with self._lock:
            requests = copy.deepcopy(self._requests)
        docs = [r for r in requests if r["destination"] == "document" and r["hit"] and r["status"] == 200]
        return {"served": sum(r["hit"] for r in requests), "missed": sum(not r["hit"] for r in requests),
                "misses": [r for r in requests if not r["hit"]], "documents": docs,
                "requests": requests}

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)


class ReplayService:
    """Fixture lifecycle owner; every attempt gets its own listener and archive."""
    def __init__(self):
        self._temp = None
        self._lock = threading.RLock()
        self.proxies: dict[str, ReplayProxy] = {}

    def _certificate(self):
        if self._temp is not None:
            return
        self._temp = tempfile.TemporaryDirectory(prefix="l3-replay-tls-")
        directory = pathlib.Path(self._temp.name)
        cert, key = directory / "cert.pem", directory / "key.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                        "-days", "2", "-subj", "/CN=l3-replay.local", "-keyout", str(key), "-out", str(cert)],
                       check=True, capture_output=True)
        public = subprocess.run(["openssl", "x509", "-in", str(cert), "-pubkey", "-noout"], check=True, capture_output=True).stdout
        der = subprocess.run(["openssl", "pkey", "-pubin", "-outform", "DER"], input=public, check=True, capture_output=True).stdout
        self.spki = base64.b64encode(hashlib.sha256(der).digest()).decode()
        self.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.tls.load_cert_chain(cert, key)
        self.cert_path = str(cert)

    def open(self, session: str, spec: dict[str, Any], root: pathlib.Path) -> ReplayProxy:
        with self._lock:
            if session in self.proxies:
                return self.proxies[session]
            self._certificate()
            ref = spec["env"]["archive"]
            path = root / ref["ref"]
            digest = ref["sha256"]
            archive = Archive.load(path, digest)
            archive.verify_recipe(spec, root)
            archive.resolve(spec)  # Fail before launching for missing gold.
            proxy = ReplayProxy(archive, self.tls, archive.data["entry_url"])
            self.proxies[session] = proxy
            return proxy

    def close(self, session: str):
        with self._lock:
            proxy = self.proxies.pop(session, None)
        if proxy:
            proxy.stop()

    def stop(self):
        for session in list(self.proxies):
            self.close(session)
        if self._temp:
            self._temp.cleanup()


UNSUPPORTED = {
    "obscura": "The registered Obscura serve launch has no verified HTTPS MITM proxy/trust configuration; replay stays unsupported until that launch is qualified.",
    "kitesurf": "The pinned local Kitesurf launcher has no verified per-attempt HTTP(S) proxy/trust configuration; the offline replay transport is explicitly unsupported for this launch profile.",
}
