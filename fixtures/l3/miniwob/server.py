"""MiniWoB mount: core owns attempt scopes; this subset owns outcome checks."""
from __future__ import annotations

import json
import urllib.parse

from runner.l3 import reject_json_constant
from tools.l3_miniwob_server import MiniwobStore


def mount(registry):
    grader = MiniwobStore()

    def transition(state, path, payload):
        # Generic append endpoints must never accept caller-authored receipts.
        if path != "miniwob/outcome":
            return 404, {"error": "MiniWoB requires its outcome endpoint"}
        return grader.record_outcome(state, payload)

    for episode_id, spec in grader.specs.items():
        def initial(seed, frozen=spec["env"]["seed"]):
            if seed != frozen:
                raise ValueError("MiniWoB seed does not match the frozen episode")
            return {}
        registry.state(episode_id, transition, initial)

    def outcome(http, parsed):
        session = urllib.parse.parse_qs(parsed.query).get("session", [""])[0]
        raw = b""
        try:
            length = int(http.headers.get("Content-Length", "0"))
            if not 0 < length <= 65536:
                raise ValueError("invalid request size")
            raw = http.rfile.read(length)
            payload = json.loads(raw, parse_constant=reject_json_constant)
            if not isinstance(payload, dict):
                raise ValueError("expected JSON object")
            if payload.get("session") != session:
                status, result = 409, {"error": "session identity mismatch"}
            else:
                status, result = registry.store.request("POST", "miniwob/outcome", session, payload)
        except (ValueError, UnicodeDecodeError):
            status, result = 400, {"error": "invalid MiniWoB JSON request"}
        http._traffic_begin(http.path, raw)
        http._json(result, status=status, extra_headers={"Cache-Control": "no-store"})

    def state(http, parsed):
        session = urllib.parse.parse_qs(parsed.query).get("session", [""])[0]
        value = registry.store.state(session)
        valid = value is not None and value["episode_id"] in grader.specs
        http._json(value if valid else {"error": "unknown MiniWoB session"},
                   status=200 if valid else 404, extra_headers={"Cache-Control": "no-store"})

    registry.route("POST", "/__l3__/miniwob/outcome", outcome)
    registry.route("GET", "/__l3__/miniwob/state", state)
