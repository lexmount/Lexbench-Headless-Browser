"""Content-owned MiniWoB goal grading and a development fixture server."""
from __future__ import annotations

import copy
import http.server
import json
import pathlib
import subprocess
import threading
import urllib.parse
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[1]
CONTENT = ROOT / "fixtures/l3/miniwob"
EPISODES = ROOT / "tasks/L3/miniwob"


def load_specs(directory: pathlib.Path = EPISODES) -> list[dict[str, Any]]:
    return [json.loads(p.read_text()) for p in sorted(directory.glob("*.episode.json"))]


def reference_goals(specs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    requests = [{"env": pathlib.PurePosixPath(s["env"]["url"]).stem,
                 "seed": s["env"]["seed"]} for s in specs]
    proc = subprocess.run(["node", str(CONTENT / "harness/reference.cjs")],
                          input=json.dumps(requests), text=True, capture_output=True,
                          check=True, timeout=120)
    return json.loads(proc.stdout)


def grade_submission(goal: dict[str, Any], submission: dict[str, Any]) -> dict[str, Any]:
    """Recompute the domain predicate from seed facts and submitted application state.

    Neither MiniWoB reward nor a caller's claimed success is consulted. Extra
    harmless interactions are allowed; this does not compare the oracle trace.
    """
    fields = submission.get("fields", {})
    clicked = submission.get("clicked") or {}
    checks: dict[str, bool] = {}
    kind = goal["kind"]
    if kind == "email":
        email = submission.get("email", {})
        checks["email_action"] = clicked.get("kind") == "email" and clicked.get("action") == goal["action"]
        checks["email_sender"] = (clicked.get("sender") or email.get("sender")) == goal["sender"]
        checks["email_body"] = email.get("body") == goal["body"]
        if goal["action"] == "reply":
            checks["reply_text"] = fields.get("reply-text") == goal["reply"]
        if goal["action"] == "forward":
            checks["forward_recipient"] = fields.get("forward-sender") == goal["to"]
            checks["forward_body"] = fields.get("forward-text") == goal["body"]
    elif kind == "social":
        selected = submission.get("social", []) if goal["toggle"] else [clicked]
        checks["social_count"] = len(selected) == goal["amount"]
        indices = []
        for item in selected:
            index = item.get("index")
            valid = type(index) is int and 0 <= index < len(goal["posts"])
            indices.append(index)
            if not (valid and item.get("kind") == "social" and item.get("action") == goal["action"]
                    and item.get("user") == goal["user"] == goal["posts"][index]["username"]):
                checks["social_targets"] = False
        checks.setdefault("social_targets", bool(selected))
        checks["distinct_posts"] = len(set(indices)) == len(indices)
    elif kind == "flight":
        index = clicked.get("index")
        valid = type(index) is int and 0 <= index < len(goal["flights"])
        checks["flight_route"] = fields.get("flight-from") == goal["origin"] and fields.get("flight-to") == goal["destination"]
        checks["flight_date"] = fields.get("datepicker") == goal["date"]
        checks["flight_choice"] = clicked.get("kind") == "flight" and valid
        if valid:
            flight = goal["flights"][index]
            checks["flight_facts"] = clicked.get("price") == flight["price"] and clicked.get("duration") == flight["duration"]
            key = "price" if goal["criterion"] == "cheapest" else "duration"
            checks["flight_optimum"] = flight[key] == min(f[key] for f in goal["flights"])
    elif kind == "search":
        checks["search_query"] = fields.get("search-text", "").lower() == goal["query"].lower()
        checks["search_position"] = clicked.get("kind") == "search" and clicked.get("index") == goal["index"]
    elif kind == "tabs":
        checks["tab_choice"] = (clicked.get("kind") == "tab" and clicked.get("name") == "Tab #2") if goal["absent"] else (
            clicked.get("kind") == "tab-link" and clicked.get("text") == goal["text"])
    elif kind == "date":
        value = fields.get("datepicker", fields.get("tt", ""))
        if "tt" in fields:
            parts = value.split("-")
            value = "/".join([parts[1], parts[2], parts[0]]) if len(parts) == 3 else ""
        checks["date_value"] = value == goal["date"]
        checks["submitted"] = clicked.get("name") == "Submit"
    elif kind == "autocomplete":
        value = fields.get("tags", "")
        checks["autocomplete_prefix"] = value.startswith(goal["prefix"])
        checks["autocomplete_suffix"] = not goal["matchEnd"] or value.endswith(goal["suffix"])
        checks["submitted"] = clicked.get("name") == "Submit"
    elif kind == "terminal":
        files = submission.get("files", [])
        deleted = set(goal["files"]) - set(files)
        checks["one_deletion"] = len(deleted) == 1 and set(files) <= set(goal["files"])
        checks["extension"] = bool(deleted) and all(
            f.endswith("." + goal["extension"]) if goal["extension"] else "." not in f for f in deleted)
    elif kind == "form-slider":
        checks["slider_value"] = submission.get("slider") == goal["value"]
        checks["checkbox"] = submission.get("checked") == [f"checkbox-{goal['checkbox']}"]
        checks["submitted"] = clicked.get("name") == "Submit"
    elif kind == "form-radio":
        # Upstream mistakenly accepts any selected radio. The server enforces the instruction.
        checks["radio"] = submission.get("checked") == [f"radio-{goal['radio']}"]
        checks["textboxes"] = all(fields.get(f"input-{i}") == (str(goal["value"]) if i == goal["textbox"] else "") for i in range(1, 4))
        checks["submitted"] = clicked.get("name") == "Submit"
    elif kind == "form-dropdown":
        checks["dropdown"] = fields.get("dropdown") == goal["choice"]
        checks["button"] = clicked.get("name") == goal["button"]
    elif kind == "login":
        checks["credentials"] = fields.get("username") == goal["username"] and fields.get("password") == goal["password"]
        checks["submitted"] = clicked.get("name") in {"Login", "OK"}
    elif kind == "food":
        food = submission.get("food", {})
        chosen = {int(i): q for i, q in food.items() if q != 0}
        checks["quantities"] = bool(chosen) and all(type(q) is int and q > 0 for q in chosen.values())
        if goal["mode"] == "names":
            checks["food_names"] = chosen == {i["id"]: 1 for i in goal["items"]}
        else:
            checks["food_type"] = all(0 <= i < len(goal["menu"]) and goal["type"] in goal["menu"][i]["types"] for i in chosen)
            checks["food_count"] = sum(chosen.values()) == goal["amount"]
        checks["submitted"] = clicked.get("name") == "Order!"
    else:
        raise ValueError(f"Unknown goal {kind}")
    return {"server_success": bool(checks) and all(checks.values()), "checks": checks}


class MiniwobStore:
    """Fresh sessions are created by the harness, never by page requests."""

    def __init__(self, specs: list[dict[str, Any]] | None = None) -> None:
        specs = load_specs() if specs is None else specs
        self.specs = {s["episode_id"]: s for s in specs}
        self.goals = dict(zip(self.specs, reference_goals(specs)))
        self._states: dict[str, dict[str, Any]] = {}
        self._lock = threading.RLock()

    def begin(self, session: str, episode_id: str, seed: str) -> None:
        with self._lock:
            if not session or session in self._states:
                raise ValueError("MiniWoB session must be fresh")
            spec = self.specs[episode_id]
            if seed != spec["env"]["seed"]:
                raise ValueError("MiniWoB seed does not match the frozen episode")
            self._states[session] = {"episode_id": episode_id, "seed": seed,
                                     "events": [], "orders": [], "submissions": []}

    def state(self, session: str) -> dict[str, Any] | None:
        with self._lock:
            return copy.deepcopy(self._states.get(session))

    def owns(self, session: str) -> bool:
        with self._lock:
            return session in self._states

    def request(self, method: str, path: str, session: str, payload: Any = None) -> tuple[int, dict[str, Any]]:
        """Compatible with the core's /__l3__/ dispatcher signature."""
        if not self.owns(session):
            return 404, {"error": "unknown MiniWoB session"}
        if method == "GET" and path in {"state", "miniwob/state"}:
            return 200, self.state(session) or {}
        if method == "POST" and path == "miniwob/outcome" and isinstance(payload, dict):
            if payload.get("session") != session:
                return 409, {"error": "session identity mismatch"}
            return self.outcome(payload)
        return 404, {"error": "unknown MiniWoB endpoint"}

    def outcome(self, payload: Any) -> tuple[int, dict[str, Any]]:
        with self._lock:
            if not isinstance(payload, dict):
                return 400, {"error": "expected JSON object"}
            if not isinstance(payload.get("session"), str):
                return 400, {"error": "missing session"}
            state = self._states.get(payload.get("session"))
            if state is None:
                return 404, {"error": "unknown MiniWoB session"}
            return self.record_outcome(state, payload)

    def record_outcome(self, state: dict[str, Any], payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """Grade and append under the owning store's lock, including core mounts."""
        episode_id = state["episode_id"]
        spec = self.specs.get(episode_id)
        if spec is None:
            return 404, {"error": "unknown MiniWoB episode"}
        env = pathlib.PurePosixPath(spec["env"]["url"]).stem
        if (state["seed"] != spec["env"]["seed"] or payload.get("seed") != state["seed"]
                or payload.get("env") != env or payload.get("task_id") not in (None, episode_id)):
            return 409, {"error": "episode identity mismatch"}
        if state["submissions"]:
            return 409, {"error": "MiniWoB outcome already recorded"}
        if not isinstance(payload.get("submission"), dict):
            return 400, {"error": "missing submission"}
        try:
            result = grade_submission(self.goals[episode_id], payload["submission"])
        except (ValueError, TypeError, KeyError, AttributeError):
            return 400, {"error": "malformed submission"}
        reward = payload.get("miniwob_reward", {})
        if not isinstance(reward, dict):
            return 400, {"error": "invalid reward diagnostic"}
        record = {"kind": "miniwob_outcome", "env": env, "seed": state["seed"],
                  **result, "submission": copy.deepcopy(payload["submission"]),
                  "miniwob_reward": copy.deepcopy(reward),
                  "grader_divergence": (reward.get("raw") == 1) != result["server_success"],
                  "sequence": 1}
        state["submissions"].append(record)
        return 200, copy.deepcopy(record)


class MiniwobServer:
    """Static files use the runner's actual route resolver and MIME conventions."""

    def __init__(self, store: MiniwobStore) -> None:
        # Lazy import keeps the seed reference and grader standalone.
        from runner.run import FixtureServer
        self.fixtures = FixtureServer()
        self.store = store
        self.server: http.server.ThreadingHTTPServer | None = None
        self.thread: threading.Thread | None = None

    def start(self) -> str:
        owner = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_args: Any) -> None:
                pass

            def respond(self, code: int, body: bytes, content_type: str) -> None:
                self.send_response(code)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:
                parsed = urllib.parse.urlsplit(self.path)
                if parsed.path == "/__l3__/miniwob/state":
                    session = urllib.parse.parse_qs(parsed.query).get("session", [""])[0]
                    state = owner.store.state(session)
                    self.respond(200 if state else 404, json.dumps(state).encode(), "application/json")
                    return
                found = owner.fixtures.read_fixture_file(parsed.path)
                if found is None:
                    self.respond(404, b"", "text/plain")
                else:
                    body, headers = found
                    self.respond(200, body, headers["Content-Type"])

            def do_POST(self) -> None:
                if urllib.parse.urlsplit(self.path).path != "/__l3__/miniwob/outcome":
                    self.respond(404, b"{}", "application/json")
                    return
                try:
                    size = int(self.headers.get("Content-Length", "0"))
                    if not 0 < size <= 65536:
                        raise ValueError("invalid request size")
                    payload = json.loads(self.rfile.read(size), parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
                    session = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("session", [""])[0]
                    code, result = owner.store.request("POST", "miniwob/outcome", session, payload)
                except (ValueError, json.JSONDecodeError):
                    code, result = 400, {"error": "invalid JSON request"}
                self.respond(code, json.dumps(result).encode(), "application/json")

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return f"http://127.0.0.1:{self.server.server_port}"

    def stop(self) -> None:
        if self.server:
            self.server.shutdown()
            self.server.server_close()
        if self.thread:
            self.thread.join(timeout=5)
