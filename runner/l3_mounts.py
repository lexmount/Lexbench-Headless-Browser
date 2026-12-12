"""Discover trusted subset modules without putting subset logic in the runner."""
from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import itertools
import pathlib
import posixpath
import sys
import urllib.parse
from typing import Any, Callable


_MODULE_IDS = itertools.count()


class MountRegistry:
    def __init__(self, fixtures_dir: pathlib.Path, store: Any) -> None:
        self.store = store
        self._backends: dict[str, Any] = {}
        self._states: dict[tuple[str, str], tuple[Callable, Callable | None]] = {}
        self._routes: list[tuple[str, str, bool, Callable]] = []
        self._close: list[Callable] = []
        self._attempt_end: list[Callable] = []
        for path in sorted((fixtures_dir / "l3").glob("*/server.py")):
            if not path.resolve().is_relative_to(fixtures_dir.resolve()):
                raise ValueError(f"L3 mount escapes fixture root: {path}")
            name = "l3_fixture_" + hashlib.sha256(str(path).encode()).hexdigest()[:16] + "_" + str(next(_MODULE_IDS))
            spec = importlib.util.spec_from_file_location(name, path)
            module = importlib.util.module_from_spec(spec)
            # Normal import semantics are needed by dataclasses and forward
            # annotations. Each server gets its own module globals.
            sys.modules[name] = module
            try:
                spec.loader.exec_module(module)
            except BaseException:
                sys.modules.pop(name, None)
                raise
            if not callable(getattr(module, "mount", None)):
                raise ValueError(f"{path}: expected mount(registry)")
            module.mount(SubsetMount(self, path.parent.name))

    def backend(self, subset: str | None) -> Any:
        return self._backends.get(subset.removeprefix("l3.")) if subset else None

    def state_handler(self, episode_id: str, subset: str | None = None) -> tuple[Callable, Callable | None] | None:
        subset_name = subset.removeprefix("l3.") if subset is not None else None
        matches = [key for key in self._states if (subset_name is None or key[0] == subset_name)
                   and episode_id.startswith(key[1])]
        if not matches:
            return None
        longest = max(len(prefix) for _, prefix in matches)
        matches = [key for key in matches if len(key[1]) == longest]
        if len(matches) != 1:
            raise ValueError("L3 state handler is ambiguous; provide the episode subset")
        return self._states[matches[0]]

    def dispatch(self, http: Any, parsed: Any) -> bool:
        # Ownership and handling use the same canonical path, including aliases
        # such as other/../cases.py that would otherwise reach static serving.
        decoded = urllib.parse.unquote(parsed.path)
        canonical = posixpath.normpath(decoded)
        # Directory redirects use the registered prefix's trailing slash.
        # Normalize aliases without turning that directory into an unowned path.
        if decoded.endswith("/") and canonical != "/":
            canonical += "/"
        parsed = parsed._replace(path=canonical)
        for method, path, prefix, callback in self._routes:
            if http.command == method and (parsed.path.startswith(path) if prefix else parsed.path == path):
                session = urllib.parse.parse_qs(parsed.query).get("session", [""])[0]
                guard = self.store.writing(session) if method == "POST" else contextlib.nullcontext()
                with guard:
                    callback(http, parsed)
                return True
        return False

    def close(self) -> None:
        callbacks, self._close = self._close, []
        for callback in reversed(callbacks):
            callback()

    def end_attempt(self, session: str) -> None:
        for callback in self._attempt_end:
            callback(session)


class SubsetMount:
    """The interface passed to fixtures/l3/<subset>/server.py:mount."""
    def __init__(self, registry: MountRegistry, subset: str) -> None:
        self._registry = registry
        self.subset = subset
        self.store = registry.store

    def on_close(self, callback: Callable) -> None:
        """Release subset listeners, streams and per-attempt state on shutdown."""
        self._registry._close.append(callback)

    def on_attempt_end(self, callback: Callable) -> None:
        """Release attempt transports after its final state has been archived."""
        self._registry._attempt_end.append(callback)

    def state(self, episode_prefix: str, transition: Callable, initial: Callable | None = None) -> None:
        key = (self.subset, episode_prefix)
        if (not isinstance(episode_prefix, str) or key in self._registry._states
                or not callable(transition) or initial is not None and not callable(initial)):
            raise ValueError(f"invalid or duplicate L3 state prefix: {episode_prefix}")
        self._registry._states[key] = (transition, initial)

    def sessions(self, backend: Any) -> None:
        """Register a subset-owned state machine behind the core scope lifecycle."""
        if self.subset in self._registry._backends or not all(
                callable(getattr(backend, name, None)) for name in ("begin", "state", "request", "discard")):
            raise ValueError(f"invalid or duplicate L3 session backend: {self.subset}")
        self._registry._backends[self.subset] = backend

    def route(self, method: str, path: str, handler: Callable, *, prefix: bool = False) -> None:
        roots = (f"/fixtures/l3/{self.subset}/", f"/__l3__/{self.subset}/")
        if method not in {"GET", "POST"} or not path.startswith(roots) or ".." in urllib.parse.unquote(path).split("/"):
            raise ValueError(f"L3 mount route outside subset: {method} {path}")
        if any(m == method and (p == path or prefix and p.startswith(path) or is_prefix and path.startswith(p))
               for m, p, is_prefix, _ in self._registry._routes):
            raise ValueError(f"duplicate or overlapping L3 route: {method} {path}")
        self._registry._routes.append((method, path, prefix, handler))
