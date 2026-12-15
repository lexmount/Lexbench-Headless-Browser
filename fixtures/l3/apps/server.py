"""Frozen app transitions and transports, registered through mount(registry).

The core owns scope creation, grading and attempt lifecycles. This module owns
validated app transitions and auxiliary listeners. AppsServer exposes the same
fixture for manual tests; it is not a qualification entrypoint.
"""
from __future__ import annotations

import argparse
import base64
import copy
import hashlib
import http.server
import json
import pathlib
import posixpath
import re
import secrets
import socket
import struct
import threading
import time
import urllib.parse
from typing import Any

from fixtures.l3.apps import cases

ROOT = pathlib.Path(__file__).resolve().parent
PREFIX = "/__l3__/apps/"
MAX_BODY = 32768
GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
# Core IDs concatenate a 64-character run ID, a driver-expanded task ID,
# engine, attempt and seed. Preserve that identity rather than truncating it.
IDENTIFIER = re.compile(r"[A-Za-z0-9_-]{1,512}\Z")
CORE_ASSETS = frozenset({"/fixtures/l3/apps/demo_checkout.html", "/fixtures/l3/apps/demo_checkout.js"})
PRIVATE_FILES = ("server.py", "cases.py", "build.mjs", "build-lock.json", "coverage.json",
                 "package.json", "package-lock.json", ".npmrc")
PRIVATE_DIRS = ("shared/", "licenses/", "node_modules/", "__pycache__/")


class RequestError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _exact(sock: socket.socket, length: int) -> bytes:
    parts = bytearray()
    while len(parts) < length:
        part = sock.recv(length - len(parts))
        if not part:
            raise ConnectionError("closed websocket")
        parts.extend(part)
    return bytes(parts)


def _frame(sock: socket.socket, data: bytes, opcode: int = 1) -> None:
    size = len(data)
    head = bytes((0x80 | opcode, size)) if size < 126 else struct.pack("!BBH", 0x80 | opcode, 126, size)
    sock.sendall(head + data)


class AppsMount:
    def __init__(self) -> None:
        self.sessions: dict[str, dict] = {}
        self.lock = threading.RLock()
        self.search_changed = threading.Condition(self.lock)
        self.search_races: dict[str, dict] = {}
        self.control_token = secrets.token_hex(24)  # harness control, never delivered to a page
        self.seeds: dict[str, str] = {}
        self.main_origin = ""
        self.auxiliary_origin = ""
        self.auxiliary: http.server.ThreadingHTTPServer | None = None
        self.aux_thread: threading.Thread | None = None
        self.auxiliary_ipv6: http.server.ThreadingHTTPServer | None = None
        self.aux_ipv6_thread: threading.Thread | None = None
        self.sockets: dict[str, set[socket.socket]] = {}
        self.finished: set[str] = set()
        self.core_store: Any = None

    def reset(self, session: str, episode_id: str) -> dict:
        if not isinstance(session, str) or not IDENTIFIER.fullmatch(session):
            raise RequestError("invalid session")
        try:
            c = cases.find_case(episode_id)
        except ValueError as exc:
            raise RequestError(str(exc)) from exc
        with self.lock:
            self.discard(session)
            self.finished.discard(session)
            self.sessions[session] = cases.initial(c)
            self.search_races[session] = {"started": False, "queries": {}, "applied": None}
            self.seeds[session] = "apps-frozen-1729"
            return cases.public(self.sessions[session])

    def state(self, session: str) -> dict:
        if not isinstance(session, str) or not IDENTIFIER.fullmatch(session):
            raise RequestError("invalid session")
        if session not in self.sessions:
            raise RequestError("unknown attempt", 404)
        return self.sessions[session]

    def grade(self, session: str) -> dict:
        with self.lock:
            return cases.grade(self.state(session))

    def discard(self, session: str) -> None:
        with self.lock:
            self.sessions.pop(session, None)
            self.finished.add(session)
            self.seeds.pop(session, None)
            self.search_races.pop(session, None)
            self.search_changed.notify_all()
            for sock in self.sockets.pop(session, set()):
                # Wake blocked readers when the harness ends the attempt.
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

    def core_state(self, session: str) -> dict:
        """Core EpisodeStore format, derived exclusively from locked server state."""
        with self.lock:
            state = self.state(session)
            outcome = state["outcome"]
            receipts = [] if outcome is None else [{
                "app": state["case"]["app"], "episode_id": state["case"]["id"],
                "record": copy.deepcopy(outcome["record"]), "kind": outcome["kind"],
                "validated": cases.grade(state)["ok"], "sequence": 1}]
            return {"episode_id": state["case"]["id"], "seed": self.seeds[session],
                    "apps_state": copy.deepcopy(state),
                    "events": copy.deepcopy(state["history"]),
                    "orders": copy.deepcopy(receipts) if state["case"]["app"] in {"shop", "travel"} else [],
                    "submissions": receipts}

    def _publish(self, session: str) -> None:
        if self.core_store is not None:
            status, _ = self.core_store.request("POST", "events", session,
                {"control": self.control_token, "receipt": self.core_state(session)})
            if status != 200:
                raise RequestError("attempt ended", 404)

    def transition(self, state: dict, path: str, payload: dict) -> tuple[int, dict]:
        # Only Python fixture handlers can publish computed receipts. A page
        # cannot append a validated flag through the generic L3 endpoints.
        if (set(payload) != {"control", "receipt"} or payload["control"] != self.control_token
                or not isinstance(payload["receipt"], dict)):
            return 403, {"error": "app receipts are server-owned"}
        receipt = payload["receipt"]
        if receipt.get("episode_id") != state["episode_id"] or receipt.get("seed") != state["seed"]:
            return 409, {"error": "attempt identity mismatch"}
        for collection in ("events", "orders", "submissions", "apps_state"):
            state[collection] = copy.deepcopy(receipt[collection])
        return 200, {"ok": True}

    def dispatch(self, handler: Any, parsed: Any) -> None:
        """Core mount callback. The core owns attempt identity and write drain."""
        session = urllib.parse.parse_qs(parsed.query).get("session", [""])[0]
        with self.lock:
            if session in self.finished:
                self._reply(handler, {"error": "attempt ended"}, 404)
                return
            if not self.main_origin:
                self.main_origin = f"http://127.0.0.1:{handler.server.server_port}"
                self.start_auxiliary()
            if session and session not in self.sessions:
                state = self.core_store.state(session)
                if state and state["episode_id"] in {c["id"] for c in cases.cases()}:
                    self.reset(session, state["episode_id"])
                    self.seeds[session] = state["seed"]
        self.handle(handler)

    def _channel(self, session: str, channel: str) -> None:
        with self.lock:
            state = self.state(session)
            if channel not in state["channels"]:
                state["channels"].append(channel)
            self._publish(session)

    def mutate(self, session: str, payload: dict, *, auxiliary: bool = False) -> dict:
        action = payload.get("action")
        if not isinstance(action, str):
            raise RequestError("action required")
        with self.lock:
            state = self.state(session)
            app = state["case"]["app"]
            if state["outcome"] is not None:
                raise RequestError("record already committed", 409)
            if action in {"authorize", "pay", "handshake"}:
                if not auxiliary:
                    raise RequestError("widget origin required", 403)
                if action == "authorize" and app == "mail":
                    state["authorized"] = True
                elif action == "handshake" and app in {"shop", "travel"}:
                    self._channel(session, "widget")
                elif action == "pay" and app in {"shop", "travel"}:
                    if "widget" not in state["channels"] or not state["draft"] or (app == "shop" and not state["cart"]):
                        raise RequestError("payment is not ready", 409)
                    state["paid_cents"] = cases.amount(state)
                else:
                    raise RequestError("action unavailable")
            elif action == "reference":
                if app not in {"inventory", "forum", "travel", "helpdesk"}:
                    raise RequestError("reference unavailable")
                state["reference"] = True
            elif action in {"add", "remove", "quantity"} and app == "shop":
                product = payload.get("id")
                if product not in {p["id"] for p in cases.PRODUCTS}:
                    raise RequestError("unknown product")
                if action == "remove":
                    state["cart"].pop(product, None)
                elif action == "add":
                    color = payload.get("color")
                    if color not in {"moss", "slate"}:
                        raise RequestError("unknown color")
                    item = state["cart"].setdefault(product, {"quantity": 0, "color": color})
                    item["quantity"] = min(item["quantity"] + 1, 9)
                    item["color"] = color
                else:
                    quantity = payload.get("quantity")
                    if type(quantity) is not int or not 1 <= quantity <= 9 or product not in state["cart"]:
                        raise RequestError("invalid quantity")
                    state["cart"][product]["quantity"] = quantity
                state["paid_cents"] = None
            elif action == "save":
                draft = payload.get("record")
                if not isinstance(draft, dict) or not draft:
                    raise RequestError("record required")
                expected = cases.goal(state["case"])
                if set(draft) - set(expected):
                    raise RequestError("unknown business field")
                for key, value in draft.items():
                    if type(value) is not type(expected[key]):
                        raise RequestError("invalid field type")
                    if isinstance(value, str) and (len(value) > 500 or "\x00" in value):
                        raise RequestError("invalid field length")
                    if type(value) is int and not 0 <= value <= 100000:
                        raise RequestError("invalid field range")
                if payload.get("revision") != state["revision"]:
                    raise RequestError("stale revision; reload and retry", 409)
                hits = payload.get("pointer_hits", [])
                control = {"calendar": "Meeting hour", "travel": "Checked bags"}.get(app)
                if not isinstance(hits, list) or len(hits) > (1 if control else 0):
                    raise RequestError("invalid pointer trace")
                for hit in hits:
                    if (not isinstance(hit, dict) or set(hit) != {"control", "value"}
                            or hit["control"] != control or type(hit["value"]) is not int
                            or not 0 <= hit["value"] <= 18):
                        raise RequestError("invalid pointer trace")
                state["draft"].update(copy.deepcopy(draft))
                state["pointer_hits"] = copy.deepcopy(hits)
                if app in {"shop", "travel"}:
                    state["paid_cents"] = None
            elif action == "commit":
                if set(state["draft"]) != set(cases.goal(state["case"])):
                    raise RequestError("complete every record field", 409)
                if "sse" not in state["channels"]:
                    raise RequestError("wait for live synchronization", 409)
                if app in {"calendar", "travel"} and not state["pointer_hits"]:
                    raise RequestError("activate the slider with pointer input", 409)
                if app in {"inventory", "forum", "travel", "helpdesk"} and not state["reference"]:
                    raise RequestError("acknowledge the reference", 409)
                if app == "mail" and not state["authorized"]:
                    raise RequestError("connect your account", 409)
                if app in {"shop", "travel"} and state["paid_cents"] != cases.amount(state):
                    raise RequestError("payment required", 409)
                if app in {"forum", "helpdesk"} and "ws" not in state["channels"]:
                    raise RequestError("wait for collaboration connection", 409)
                if app == "helpdesk" and state["draft"]["reply"] not in state["messages"]:
                    raise RequestError("send the reply and wait for acknowledgement", 409)
                kind = {"shop": "order", "inventory": "inventory_update", "forum": "post",
                        "mail": "message", "calendar": "event", "travel": "booking", "helpdesk": "ticket"}[app]
                state["outcome"] = {"kind": kind, "id": f"{kind.upper()}-0001",
                                    "record": copy.deepcopy(state["draft"])}
                if app == "shop":
                    state["outcome"].update(cart=copy.deepcopy(state["cart"]), amount_cents=cases.amount(state))
            else:
                raise RequestError("unknown action")
            state["revision"] += 1
            state["history"].append({"action": action, "revision": state["revision"]})
            self._publish(session)
            return cases.public(state)

    def _reply(self, handler: http.server.BaseHTTPRequestHandler, value: Any, status: int = 200,
               content_type: str = "application/json; charset=utf-8") -> None:
        body = json.dumps(value, sort_keys=True).encode() if content_type.startswith("application/json") else value
        handler.send_response(status)
        handler.send_header("Content-Type", content_type)
        handler.send_header("Content-Length", str(len(body)))
        handler.send_header("Cache-Control", "no-store")
        handler.send_header("X-Content-Type-Options", "nosniff")
        handler.send_header("Referrer-Policy", "no-referrer")
        handler.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self' ws:; frame-src http://localhost:*; object-src 'none'; base-uri 'none'")
        handler.end_headers()
        handler.wfile.write(body)

    def _body(self, handler: http.server.BaseHTTPRequestHandler) -> dict:
        try:
            length = int(handler.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise RequestError("invalid content length") from exc
        if not 0 < length <= MAX_BODY:
            raise RequestError("request too large or empty", 413)
        try:
            payload = json.loads(handler.rfile.read(length))
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise RequestError("invalid JSON") from exc
        if not isinstance(payload, dict):
            raise RequestError("JSON object required")
        return payload

    def handle(self, handler: http.server.BaseHTTPRequestHandler, *, auxiliary: bool = False) -> bool:
        parsed = urllib.parse.urlsplit(handler.path)
        parsed = parsed._replace(path=posixpath.normpath(urllib.parse.unquote(parsed.path)))
        if parsed.path in CORE_ASSETS:
            return False
        if parsed.path.startswith("/fixtures/l3/apps/"):
            # env.url in l3_episode/1 is a concrete /fixtures/l3/ file path.
            relative = parsed.path[len("/fixtures/l3/apps/"):]
            parts = relative.split("/")
            if (parts[0] not in cases.APPS and relative not in PRIVATE_FILES
                    and not relative.startswith(PRIVATE_DIRS)):
                return False
            if len(parts) == 3 and parts[0] in cases.APPS and parts[1] == "production":
                parsed = parsed._replace(path=PREFIX + parts[0] + "/" + parts[2])
            else:
                self._reply(handler, {"error": "not found"}, 404)
                return True
        if not parsed.path.startswith(PREFIX):
            return False
        try:
            self._handle(handler, parsed, auxiliary=auxiliary)
        except RequestError as exc:
            try:
                self._reply(handler, {"error": str(exc)}, exc.status)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        return True

    def _handle(self, h: http.server.BaseHTTPRequestHandler, parsed: urllib.parse.SplitResult, *, auxiliary: bool) -> None:
        path = parsed.path[len(PREFIX):]
        query = urllib.parse.parse_qs(parsed.query)
        sid = query.get("session", [""])[0]
        if path.startswith("control/"):
            if h.headers.get("X-Lexbench-Control") != self.control_token:
                raise RequestError("control authorization required", 403)
            if h.command != "POST":
                raise RequestError("POST required", 405)
            payload = self._body(h)
            if path == "control/reset" and set(payload) == {"session", "episode_id"}:
                self._reply(h, self.reset(payload["session"], payload["episode_id"]))
            elif path == "control/grade" and set(payload) == {"session"}:
                self._reply(h, self.grade(payload["session"]))
            elif path == "control/discard" and set(payload) == {"session"}:
                self.discard(payload["session"])
                self._reply(h, {"ok": True})
            else:
                raise RequestError("invalid control request")
            return
        if path == "api/mutate" and h.command == "POST":
            origin = h.headers.get("Origin", "")
            allowed = self.auxiliary_origin if auxiliary else self.main_origin
            if origin and origin != allowed:
                raise RequestError("origin mismatch", 403)
            payload = self._body(h)
            # Delays happen before the locked transition, allowing real concurrent I/O.
            time.sleep(0.06 if payload.get("action") == "save" else 0.035)
            self._reply(h, self.mutate(sid, payload, auxiliary=auxiliary))
            return
        if path == "api/search-applied" and h.command == "POST":
            payload = self._body(h)
            with self.search_changed:
                self.state(sid)
                race = self.search_races[sid]
                if (set(payload) != {"query"} or not isinstance(payload["query"], str)
                        or payload["query"] not in race["queries"]):
                    raise RequestError("unknown search response")
                if race["applied"] is None and payload["query"] == cases.search_query(self.state(sid)["case"]):
                    race["applied"] = payload["query"]
                    self.search_changed.notify_all()
            self._reply(h, {"ok": True})
            return
        if h.command != "GET":
            raise RequestError("method not allowed", 405)
        if path == "api/bootstrap":
            with self.lock:
                state = cases.public(self.state(sid))
            self._reply(h, {"state": state, "records": cases.records(state["case"]["app"]),
                            "auxiliary_origin": self.auxiliary_origin, "main_origin": self.main_origin,
                            "now": cases.FROZEN_NOW})
            return
        if path == "api/core-state":
            # Read-only. This is diagnostic state, never a client receipt sink.
            self._reply(h, self.core_state(sid))
            return
        if path == "api/search":
            term = query.get("q", [""])[0][:120]
            phase = query.get("phase", [""])[0]
            if phase not in {"", "broad", "narrow"} or (phase == "broad" and term):
                raise RequestError("invalid search phase")
            with self.search_changed:
                state = self.state(sid)
                race = self.search_races[sid]
                if phase == "broad":
                    race["started"] = True
                    self.search_changed.notify_all()
                    # A per-attempt barrier, independent of onboarding speed.
                    # The app acknowledges rendering its narrow response before
                    # this old response can be delivered. Cleanup wakes waiters.
                    self.search_changed.wait_for(lambda: race["applied"] is not None or self.search_races.get(sid) is not race)
                    if self.search_races.get(sid) is not race:
                        raise RequestError("attempt ended", 404)
                    self.state(sid)
                    applied = race["applied"]
                    state["search_race"] = {"query": applied,
                                            "broad_count": len(cases.records(state["case"]["app"])),
                                            "narrow_count": race["queries"][applied]}
                elif phase == "narrow":
                    self.search_changed.wait_for(lambda: race["started"] or self.search_races.get(sid) is not race)
                    if self.search_races.get(sid) is not race:
                        raise RequestError("attempt ended", 404)
                    self.state(sid)
                found = [row for row in cases.records(state["case"]["app"])
                         if term.casefold() in row["name"].casefold()]
                if phase == "narrow":
                    race["queries"][term] = len(found)
                state["searches"].append(term)
                self._publish(sid)
            time.sleep(0.045)
            self._reply(h, {"query": term, "records": found, "phase": phase})
            return
        if path == "api/events":
            self._sse(h, sid)
            return
        if path == "api/chat":
            self._websocket(h, sid)
            return
        if path in {"widget", "authorize", "reference"}:
            with self.lock:
                self.state(sid)
            if path in {"widget", "authorize"} and not auxiliary:
                raise RequestError("second origin required", 403)
            self._reply(h, (ROOT / "shared" / "context.html").read_bytes(), content_type="text/html; charset=utf-8")
            return
        # Serve only committed production files, never sources, lockfiles, or goals.
        parts = path.split("/")
        if parts[0] in cases.APPS:
            relative = "/".join(parts[1:]) or "index.html"
            target = (ROOT / parts[0] / "production" / relative).resolve()
            root = (ROOT / parts[0] / "production").resolve()
        elif path in {"context.js", "style.css"}:
            target = ROOT / "production" / path
            root = ROOT / "production"
        else:
            raise RequestError("not found", 404)
        if not target.is_relative_to(root) or not target.is_file():
            raise RequestError("not found", 404)
        types = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}
        self._reply(h, target.read_bytes(), content_type=types.get(target.suffix, "application/octet-stream"))

    def _sse(self, h: http.server.BaseHTTPRequestHandler, sid: str) -> None:
        with self.lock:
            self.state(sid)
        h.send_response(200)
        h.send_header("Content-Type", "text/event-stream")
        h.send_header("Cache-Control", "no-store")
        h.end_headers()
        for revision, name in enumerate(("connecting", "ready")):
            time.sleep(0.04)
            if name == "ready":
                self._channel(sid, "sse")
            h.wfile.write(f"id: {revision}\ndata: {json.dumps({'state': name, 'revision': revision})}\n\n".encode())
            h.wfile.flush()
        h.close_connection = True

    def _websocket(self, h: http.server.BaseHTTPRequestHandler, sid: str) -> None:
        with self.lock:
            self.state(sid)
        key = h.headers.get("Sec-WebSocket-Key", "")
        if h.headers.get("Upgrade", "").lower() != "websocket" or not key:
            raise RequestError("websocket upgrade required")
        expected_origin = self.auxiliary_origin if h.server is self.auxiliary else self.main_origin
        if h.headers.get("Origin") != expected_origin:
            raise RequestError("origin mismatch", 403)
        accept = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
        h.protocol_version = "HTTP/1.1"
        h.send_response(101)
        h.send_header("Upgrade", "websocket")
        h.send_header("Connection", "Upgrade")
        h.send_header("Sec-WebSocket-Accept", accept)
        h.end_headers()
        sock = h.connection
        # Attempt lifecycle, not idle time, owns this channel. A conforming
        # engine may remain idle throughout its 120-second episode budget.
        # discard()/close() interrupt the reader even after a hard timeout.
        sock.settimeout(None)
        h.close_connection = True
        with self.lock:
            self.sockets.setdefault(sid, set()).add(sock)
        try:
            self._channel(sid, "ws")
            _frame(sock, b'{"type":"joined","revision":1}')
            fragments: bytearray | None = None
            while True:
                first, second = _exact(sock, 2)
                opcode, length = first & 15, second & 127
                final, control = bool(first & 128), opcode >= 8
                if first & 0x70 or not second & 128 or opcode not in {0, 1, 8, 9, 10}:
                    _frame(sock, struct.pack("!H", 1002), 8)
                    return
                if control and (not final or length > 125):
                    _frame(sock, struct.pack("!H", 1002), 8)
                    return
                if length == 126:
                    length = struct.unpack("!H", _exact(sock, 2))[0]
                elif length == 127:
                    length = struct.unpack("!Q", _exact(sock, 8))[0]
                if length > MAX_BODY or (not control and len(fragments or b"") + length > MAX_BODY):
                    _frame(sock, struct.pack("!H", 1009), 8)
                    return
                mask = _exact(sock, 4)
                raw = _exact(sock, length)
                data = bytes(value ^ mask[i % 4] for i, value in enumerate(raw))
                if opcode == 8:
                    if len(data) == 1:
                        _frame(sock, struct.pack("!H", 1002), 8)
                    else:
                        _frame(sock, data, 8)
                    return
                if opcode == 9:
                    _frame(sock, data, 10)
                    continue
                if opcode == 10:
                    continue
                if (opcode == 0) != (fragments is not None):
                    _frame(sock, struct.pack("!H", 1002), 8)
                    return
                if fragments is None:
                    fragments = bytearray()
                fragments.extend(data)
                if not final:
                    continue
                # Decode only the complete text message: UTF-8 characters may
                # themselves span fragments. Control frames never enter it.
                payload = json.loads(fragments.decode("utf-8"))
                fragments = None
                if not isinstance(payload, dict):
                    return
                message = payload.get("message", "")
                if not isinstance(message, str) or not 1 <= len(message) <= 500:
                    return
                time.sleep(0.055)
                with self.lock:
                    state = self.state(sid)
                    if state["case"]["app"] != "helpdesk" or state["outcome"]:
                        return
                    state["messages"].append(message)
                    revision = len(state["messages"])
                    self._publish(sid)
                _frame(sock, json.dumps({"type": "ack", "message": message, "revision": revision}).encode())
        except (OSError, ConnectionError, ValueError, RequestError):
            return
        finally:
            with self.lock:
                self.sockets.get(sid, set()).discard(sock)

    def start_auxiliary(self) -> str:
        if self.auxiliary is None:
            class AuxiliaryServer(http.server.ThreadingHTTPServer):
                request_queue_size = 256
            self.auxiliary = AuxiliaryServer(("127.0.0.1", 0), _handler(self, auxiliary=True))
            self.auxiliary.daemon_threads = True
            self.auxiliary_origin = f"http://localhost:{self.auxiliary.server_port}"
            self.aux_thread = threading.Thread(target=self.auxiliary.serve_forever, daemon=True)
            self.aux_thread.start()
            class IPv6Server(http.server.ThreadingHTTPServer):
                address_family = socket.AF_INET6
                request_queue_size = 256

                def server_bind(inner):
                    inner.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
                    super().server_bind()
            self.auxiliary_ipv6 = IPv6Server(("::1", self.auxiliary.server_port), _handler(self, auxiliary=True))
            self.aux_ipv6_thread = threading.Thread(target=self.auxiliary_ipv6.serve_forever,
                                                   kwargs={"poll_interval": 0.05}, daemon=True)
            self.aux_ipv6_thread.start()
        return self.auxiliary_origin

    def close(self) -> None:
        with self.lock:
            for session in list(self.sessions):
                self.discard(session)
        if self.auxiliary_ipv6 is not None:
            self.auxiliary_ipv6.shutdown()
            self.auxiliary_ipv6.server_close()
            self.aux_ipv6_thread.join(timeout=2)
            self.auxiliary_ipv6 = None
            self.aux_ipv6_thread = None
        if self.auxiliary is not None:
            self.auxiliary.shutdown()
            self.auxiliary.server_close()
            self.auxiliary = None
        if self.aux_thread is not None:
            self.aux_thread.join(timeout=2)
            self.aux_thread = None


def demo(state: dict[str, Any], path: str, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    action = payload.get("action")
    if path == "events" and action == "login" and payload == {"action": "login", "user": "demo"} and state["user"] is None:
        state["user"] = "demo"
    elif path == "events" and action == "search" and payload == {"action": "search", "query": "tea"} and state["user"] == "demo":
        state["query"] = "tea"
    elif path == "events" and action == "add" and payload == {"action": "add", "sku": "tea-001"} and state["query"] == "tea" and not state["cart"] and not state["orders"]:
        state["cart"] = ["tea-001"]
    elif path == "orders" and payload == {"action": "checkout"} and state["user"] == "demo" and state["cart"] == ["tea-001"] and not state["orders"]:
        order = {"order_id": "demo-order-001", "user": "demo", "sku": "tea-001", "quantity": 1, "total_cents": 700, "sequence": 1}
        state["orders"].append(order)
        state["cart"] = []
        return 200, copy.deepcopy(order)
    else:
        return 409, {"error": "invalid demo transition"}
    record = {**payload, "sequence": len(state["events"]) + 1}
    state["events"].append(copy.deepcopy(record))
    return 200, copy.deepcopy(record)


def frames(state, collection, payload):
    expected = [{"action": "same", "value": "tea"}, {"action": "cross", "value": "coffee"}]
    index = len(state["submissions"])
    if collection != "submissions" or index >= len(expected) or payload != expected[index]:
        return 409, {"error": "invalid frame transition"}
    record = {**expected[index], "sequence": index + 1}
    state["submissions"].append(record)
    return 200, record


def controls(state, collection, payload):
    expected = ["colon", "hash", "escape", "owns-last", "slot-right", "kind-green", "arm-enabled", "enabled",
                "arm-hidden", "hidden", "arm-covered", "covered"]
    index = len(state["events"])
    if collection != "events" or index >= len(expected) or payload != {"action": expected[index]}:
        return 409, {"error": "invalid controls transition"}
    record = {"action": expected[index], "sequence": index + 1}
    state["events"].append(record)
    return 200, record


def isolation(state, collection, payload):
    expected = ["clean", "popup"]
    index = len(state["submissions"])
    if collection != "submissions" or index >= len(expected) or payload != {"action": expected[index]}:
        return 409, {"error": "invalid isolation transition"}
    record = {"action": expected[index], "sequence": index + 1}
    state["submissions"].append(record)
    return 200, record


def virtual_list(state, collection, payload):
    tickets = [16, 5]
    index = len(state["submissions"])
    if collection != "submissions" or index >= len(tickets) or payload != {"action": "process", "ticket": tickets[index]}:
        return 409, {"error": "invalid ticket transition"}
    record = {**payload, "sequence": index + 1}
    state["submissions"].append(record)
    return 200, record


def mount(registry: Any = None) -> AppsMount:
    """Register only app-owned routes; the original demo remains independent."""
    router = AppsMount()
    if registry is not None:
        registry.state("apps_core_isolation_", isolation)
        registry.state("apps_core_controls", controls)
        registry.state("apps_core_frames", frames)
        registry.state("apps_core_virtual_list", virtual_list)
        registry.state("apps_demo_checkout", demo, lambda seed: {"user": None, "query": None, "cart": []})
        for c in cases.cases():
            registry.state(c["id"], router.transition, lambda seed, c=c: {"apps_state": cases.initial(c)})
        router.core_store = registry.store
        for method in ("GET", "POST"):
            registry.route(method, PREFIX, router.dispatch, prefix=True)
            for app in cases.APPS:
                registry.route(method, f"/fixtures/l3/apps/{app}/", router.dispatch, prefix=True)
            for name in PRIVATE_FILES + PRIVATE_DIRS:
                registry.route(method, f"/fixtures/l3/apps/{name}", router.dispatch, prefix=name.endswith("/"))
        registry.on_close(router.close)
        registry.on_attempt_end(router.discard)
    return router



def _handler(router: AppsMount, *, auxiliary: bool = False) -> type[http.server.BaseHTTPRequestHandler]:
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            pass

        def do_GET(self) -> None:
            if self.path == "/favicon.ico":
                self.send_response(204)
                self.end_headers()
            elif not router.handle(self, auxiliary=auxiliary):
                self.send_error(404)

        def do_POST(self) -> None:
            if not router.handle(self, auxiliary=auxiliary):
                self.send_error(404)

    return Handler


class AppsServer:
    """Standalone integration/verifier host, also useful without the L3 core."""
    def __init__(self, port: int = 0):
        self.router = mount()
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", port), _handler(self.router))
        self.server.daemon_threads = True
        self.base_url = f"http://127.0.0.1:{self.server.server_port}"
        self.router.main_origin = self.base_url
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self) -> AppsServer:
        self.router.start_auxiliary()
        self.thread.start()
        return self

    def __exit__(self, *args: Any) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.router.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8913)
    args = parser.parse_args()
    with AppsServer(args.port) as host:
        # An interactive demo uses a known frozen case; verification always resets a fresh session.
        for app, (_, _, modes) in cases.APPS.items():
            host.router.reset(f"demo-{app}", cases.case(app, modes[0], 1)["id"])
        print(json.dumps({"origin": host.base_url, "auxiliary_origin": host.router.auxiliary_origin}), flush=True)
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
