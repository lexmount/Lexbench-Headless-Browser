"""L3 target attachment and per-frame native AX/DOM observations over cdp-use."""
from __future__ import annotations

import asyncio
import re


class StaleFrameObservation(RuntimeError):
    """A native frame/session disappeared while building a read-only snapshot."""


class CdpFrames:
    def __init__(self, adapter):
        self.adapter = adapter
        self.targets = {}
        self.configured = set()
        self.changed = asyncio.Event()
        self.session_removed = {}

    def invalidate(self):
        changed, self.changed = self.changed, asyncio.Event()
        changed.set()

    def prune(self, session):
        stale = {session}
        while True:
            expanded = stale | {sid for sid, info in self.targets.items() if info["parent"] in stale}
            if expanded == stale:
                break
            stale = expanded
        for sid in stale:
            self.targets.pop(sid, None)
            self.configured.discard(sid)
            removed = self.session_removed.pop(sid, None)
            if removed:
                removed.set()

    async def current_read(self, session, method, params):
        # A renderer/session can disappear without answering its in-flight
        # snapshot request. Refresh only after a native lifecycle event proves
        # that observation stale; an unresponsive live engine keeps its full
        # enclosing deadline. No input operation runs through this race.
        snapshot = method in {"Page.getFrameTree", "DOM.getDocument", "Accessibility.getFullAXTree"}
        setup = method in {"Target.setAutoAttach", "Page.enable", "Accessibility.enable"}
        if not snapshot and not setup:
            return await self.adapter.send(method, params or {}, session_id=session)
        if session not in self.targets:
            raise StaleFrameObservation("native session detached before observation setup")
        # Domain setup is idempotent across document navigations. Cancel it
        # only when this session (or its parent) actually detaches, not on a
        # navigation event that enabling the domain itself might produce.
        changed = self.changed if snapshot else self.session_removed.setdefault(session, asyncio.Event())
        request = asyncio.create_task(self.adapter.send(method, params or {}, session_id=session))
        invalidated = asyncio.create_task(changed.wait())
        try:
            await asyncio.wait((request, invalidated), return_when=asyncio.FIRST_COMPLETED)
            if changed.is_set():
                raise StaleFrameObservation("native frame/session changed during observation request")
            return await request
        finally:
            for task in (request, invalidated):
                if not task.done():
                    task.cancel()
            await asyncio.gather(request, invalidated, return_exceptions=True)

    async def send(self, session, method, params=None):
        try:
            return await self.current_read(session, method, params)
        except RuntimeError as exc:
            detail = str(exc)
            if re.search(r"frame.*(?:not found|cannot be found)|no frame with", detail, re.I):
                raise StaleFrameObservation(detail) from exc
            if session != self.adapter.session_id and re.search(r"session.*not found|no session", detail, re.I):
                # A detached child can race its native detach callback. Its
                # explicit missing-session response is sufficient to prune it.
                self.prune(session)
                raise StaleFrameObservation(detail) from exc
            raise

    async def start(self):
        # Callbacks must not await CDP replies: cdp-use delivers them on the
        # receive loop that also resolves those replies.
        def attached(event, parent):
            info = event["targetInfo"]
            if info["type"] == "iframe":
                self.targets[event["sessionId"]] = {"id": info["targetId"], "parent": parent}

        def detached(event, parent):
            session = event["sessionId"]
            selected = session in self.selected_sessions()
            self.prune(session)
            if selected:
                if hasattr(self.adapter, "trace"):
                    self.adapter.trace({"direction": "l3_frame", "event": "Target.detachedFromTarget", "sessionId": session})
                self.invalidate()

        def navigated(event, session):
            if session in self.selected_sessions():
                if hasattr(self.adapter, "trace"):
                    frame = event.get("frame", {})
                    self.adapter.trace({"direction": "l3_frame", "event": "Page.frameNavigated",
                                        "sessionId": session, "frameId": frame.get("id"), "url": frame.get("url")})
                self.invalidate()

        self.adapter.client.register.Target.attachedToTarget(attached)
        self.adapter.client.register.Target.detachedFromTarget(detached)
        self.adapter.client.register.Page.frameNavigated(navigated)
        await self.select(self.adapter.session_id, self.adapter.created_targets[-1])

    async def select(self, session, target):
        self.targets[session] = {"id": target, "parent": None}
        await self.configure(session)

    async def configure(self, session):
        if session in self.configured:
            return
        await self.send(session, "Target.setAutoAttach", {"autoAttach": True, "waitForDebuggerOnStart": False,
                        "flatten": True, "filter": [{"type": "iframe"}, {"exclude": True}]})
        await self.send(session, "Page.enable")
        await self.send(session, "Accessibility.enable")
        self.configured.add(session)

    def selected_sessions(self):
        root = self.adapter.session_id
        selected = {root}
        while True:
            expanded = selected | {sid for sid, info in self.targets.items() if info["parent"] in selected}
            if expanded == selected:
                return selected
            selected = expanded

    async def observations(self, materialize=None):
        # Only read-only snapshot work is repeated. The enclosing oracle step
        # or navigation budget bounds all retries, including persistent churn.
        while True:
            try:
                scopes = await self._observe_once()
                return await materialize(scopes) if materialize else scopes
            except StaleFrameObservation:
                await asyncio.sleep(0.04)

    async def _observe_once(self):
        # Auto-attach recurses by configuring each newly attached iframe target.
        while True:
            sessions = self.selected_sessions()
            for session in sorted(sessions):
                await self.configure(session)
            await asyncio.sleep(0)
            if sessions == self.selected_sessions():
                break
        trees = {}
        for session in sorted(sessions, key=lambda sid: sid != self.adapter.session_id):
            result = await self.send(session, "Page.getFrameTree")
            tree = result["frameTree"]
            trees[session] = tree

        # Follow the native frame tree, not random CDP session-id order.
        roots = {tree["frame"]["id"]: sid for sid, tree in trees.items()}
        documents = {sid: await self.send(sid, "DOM.getDocument", {"depth": -1, "pierce": True}) for sid in trees}
        scopes, seen = [], set()

        async def visit(frame_tree, session):
            frame_id = frame_tree["frame"]["id"]
            if frame_id in roots and roots[frame_id] != session:
                session = roots[frame_id]
                frame_tree = trees[session]
            if frame_id in seen:
                return
            seen.add(frame_id)
            ax = await self.send(session, "Accessibility.getFullAXTree", {"frameId": frame_id})
            if session not in self.targets:
                raise StaleFrameObservation("native frame detached during snapshot")
            scopes.append({"session_id": session, "frame_id": frame_id,
                           "target_id": self.targets[session]["id"], "tree": ax["nodes"], "dom": documents[session]})
            for child in frame_tree.get("childFrames", []):
                await visit(child, session)

        await visit(trees[self.adapter.session_id], self.adapter.session_id)
        for session, tree in trees.items():
            await visit(tree, session)
        if sessions != self.selected_sessions():
            raise StaleFrameObservation("native frame sessions changed during snapshot")
        return scopes

    async def ancestor_hit(self, session, point):
        # OOPIF input is local to its target. Project it through native frame
        # quads to reject overlays in every parent target before issuing input.
        while self.targets[session]["parent"]:
            info = self.targets[session]
            parent = info["parent"]
            owner = await self.send(parent, "DOM.getFrameOwner", {"frameId": info["id"]})
            await self.send(parent, "DOM.scrollIntoViewIfNeeded", {"backendNodeId": owner["backendNodeId"]})
            model = await self.send(parent, "DOM.getBoxModel", {"backendNodeId": owner["backendNodeId"]})
            quad = model["model"]["content"]
            viewport = (await self.send(session, "Page.getLayoutMetrics"))["cssLayoutViewport"]
            u, v = point["x"] / viewport["clientWidth"], point["y"] / viewport["clientHeight"]
            point = {"x": quad[0] + u * (quad[2] - quad[0]) + v * (quad[6] - quad[0]),
                     "y": quad[1] + u * (quad[3] - quad[1]) + v * (quad[7] - quad[1])}
            parent_viewport = (await self.send(parent, "Page.getLayoutMetrics"))["cssLayoutViewport"]
            hit = await self.send(parent, "DOM.getNodeForLocation", {"x": round(point["x"] + parent_viewport["pageX"]), "y": round(point["y"] + parent_viewport["pageY"]),
                                  "includeUserAgentShadowDOM": True})
            if hit.get("backendNodeId") != owner["backendNodeId"] and hit.get("frameId") != info["id"]:
                return False
            session = parent
        return True
