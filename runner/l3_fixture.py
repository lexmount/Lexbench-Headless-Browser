"""Thread-safe, episode-scoped fixture state. All receipts are deterministic.

The harness creates a fresh scope for every attempt, before browser navigation.
Pages can append events, orders and submissions; they cannot reset a scope.
The demo uses a server-owned cart, prices and login state instead of accepting
a client's claim that checkout succeeded.
"""
from __future__ import annotations

import contextlib
import copy
import pathlib
import time
import threading
from typing import Any

from runner.l3_mounts import MountRegistry


class EpisodeStore:
    def __init__(self, fixtures_dir: pathlib.Path | None = None) -> None:
        self._states: dict[str, dict[str, Any]] = {}
        self._subsets: dict[str, str | None] = {}
        self._replays: dict[str, Any] = {}
        self._lock = threading.RLock()
        self._pending = threading.Condition()
        self._writes: dict[str, int] = {}
        self.mounts = MountRegistry(fixtures_dir or pathlib.Path(__file__).resolve().parents[1] / "fixtures", self)

    def bind_replay(self, session: str, proxy: Any) -> None:
        with self._lock:
            self._replays[session] = proxy

    def has_replay(self, session: str) -> bool:
        with self._lock:
            return session in self._replays

    def begin(self, session: str, episode_id: str, seed: str, subset: str | None = None) -> None:
        with self._lock:
            if session in self._states:
                raise ValueError("L3 session already exists")
            state = {"episode_id": episode_id, "seed": seed, "events": [], "orders": [], "submissions": []}
            handler = self.mounts.state_handler(episode_id, subset)
            extra = handler[1](seed) if handler and handler[1] else {}
            if not isinstance(extra, dict) or state.keys() & extra.keys():
                raise ValueError("L3 initial state must not replace receipt identity or collections")
            backend = self.mounts.backend(subset)
            if backend is not None:
                backend.begin(session, episode_id, seed)
            self._states[session] = {**state, **copy.deepcopy(extra)}
            self._subsets[session] = subset

    def has_state_handler(self, episode_id: str, subset: str) -> bool:
        return bool(self.mounts.backend(subset) or self.mounts.state_handler(episode_id, subset))

    def discard(self, session: str) -> None:
        """Release the scope after the exact grading snapshot has been persisted."""
        self.mounts.end_attempt(session)
        with self._lock:
            backend = self.mounts.backend(self._subsets.get(session))
            if backend is not None:
                backend.discard(session)
            self._states.pop(session, None)
            self._subsets.pop(session, None)
            self._replays.pop(session, None)

    def state(self, session: str) -> dict[str, Any] | None:
        with self._lock:
            backend = self.mounts.backend(self._subsets.get(session))
            state = copy.deepcopy(backend.state(session) if backend else self._states.get(session))
            if state is not None and session in self._replays:
                documents = self._replays[session].receipt()["documents"]
                gold = self._replays[session].archive.data["gold"]
                if "receipt_url" in gold:
                    documents = [r for r in documents if r["url"] == gold["receipt_url"]
                                 and r["method"] == gold["receipt_method"]
                                 and r["body_sha256"] == gold["receipt_body_sha256"]]
                # Only the recipe's expected document request enters grading.
                # SPA routes can use their entry document; the native final
                # URL and goal are checked independently by the harness.
                if documents:
                    state["events"] = [{"action": "replay_document", **{k: documents[-1][k] for k in ("url", "method", "body_sha256")}}]
            return state

    def request(self, method: str, path: str, session: str, payload: Any = None) -> tuple[int, dict[str, Any]]:
        with self._lock:
            state = self._states.get(session)
            if state is None:
                return 404, {"error": "unknown L3 session"}
            backend = self.mounts.backend(self._subsets[session])
            if backend is not None:
                return backend.request(method, path, session, payload)
            if method == "GET" and path == "state":
                return 200, self.state(session)
            if session in self._replays:
                return 403, {"error": "replay receipts are harness-owned"}
            handler = self.mounts.state_handler(state["episode_id"], self._subsets[session])
            if method != "POST" or (handler is None and path not in {"events", "orders", "submissions"}):
                return 404, {"error": "unknown L3 endpoint"}
            if not isinstance(payload, dict) or not payload:
                return 400, {"error": "expected a nonempty JSON object"}
            if handler:
                status, receipt = handler[0](state, path, copy.deepcopy(payload))
                return status, copy.deepcopy(receipt)
            # Other subsets supply their own server-side checks over append-only
            # records. Values are copied so callers cannot mutate prior receipts.
            record = {**copy.deepcopy(payload), "sequence": len(state[path]) + 1}
            state[path].append(record)
            return 200, copy.deepcopy(record)

    @contextlib.contextmanager
    def writing(self, session: str):
        """Track received writes, including body reads and mounted handlers."""
        with self._pending:
            self._writes[session] = self._writes.get(session, 0) + 1
        try:
            yield
        finally:
            with self._pending:
                self._writes[session] -= 1
                if not self._writes[session]:
                    del self._writes[session]
                self._pending.notify_all()

    def wait_for_writes(self, session: str, grace_s: float = 1.5) -> bool:
        deadline = time.monotonic() + grace_s
        with self._pending:
            while self._writes.get(session, 0):
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                self._pending.wait(remaining)
        return True
