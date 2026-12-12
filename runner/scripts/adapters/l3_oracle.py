"""L3 interpreter on cdp-use, with a browser-use-style indexed DOM/AX view.

The serializer exposes accessible roles/names and backend DOM identities.
Actions resolve only those identities, then send real CDP input. There is no
selector, JS click, synthetic form submission, or native-value setter path.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
import time
from typing import Any

if __package__:
    from .l3_frames import CdpFrames, StaleFrameObservation
else:
    from l3_frames import CdpFrames, StaleFrameObservation


class StaleObservation(RuntimeError):
    """A navigation invalidated an observed node before any input was sent."""


def flat_name(value: str) -> str:
    return re.sub(r"\s+", " ", value.replace("\u200b", "").replace("\u00ad", "")).strip()


def resolve_target(nodes: list[dict[str, Any]], target: dict[str, Any]) -> dict[str, Any] | None:
    matches = [n for n in nodes if n["role"] == target["role"] and flat_name(n["name"]) == flat_name(target["name"])
               and ("text" not in target or target["text"] in n.get("text", ""))]
    if not matches:
        return None
    if "nth" not in target and len(matches) != 1:
        raise RuntimeError("ambiguous observed target; specify nth")
    index = target.get("nth", 0)
    return matches[index] if 0 <= index < len(matches) else None


class CdpOracle:
    def __init__(self, adapter):
        self.adapter = adapter
        self.sessions: dict[str, str] = {}
        self.frames = CdpFrames(adapter)
        self.action_session = None

    async def send(self, method, params=None, *, session_id=None, use_session=True):
        return await self.adapter.send(method, params, use_session=use_session,
                                       session_id=session_id or self.action_session or self.adapter.session_id)

    async def observe(self) -> dict[str, Any]:
        async def materialize(scopes):
            nodes = []
            for scope in scopes:
                missing = []
                current = self.serialize(scope, missing)
                if missing:
                    # Hydration may replace controls between DOM and AX reads.
                    # Refresh the native DOM once against the newer AX IDs;
                    # identities still absent remain excluded, not invented.
                    document = await self.frames.send(scope["session_id"], "DOM.getDocument", {"depth": -1, "pierce": True})
                    current = self.serialize({**scope, "dom": document})
                    if hasattr(self.adapter, "trace"):
                        self.adapter.trace({"direction": "l3_dom_ax_refresh", "sessionId": scope["session_id"],
                            "frameId": scope["frame_id"], "missing_backend_ids": missing})
                nodes.extend(current)
            for index, node in enumerate(nodes):
                node["index"] = index
            return {"nodes": nodes, "raw": nodes}
        return await self.frames.observations(materialize)

    def serialize(self, scope, missing=None):
        tree, dom = scope["tree"], scope["dom"]
        if not isinstance(dom.get("root"), dict):
            raise RuntimeError("DOM serializer received no document root")
        by_backend = {}
        pending = [dom["root"]]
        while pending:
            element = pending.pop()
            by_backend[element.get("backendNodeId")] = element
            pending.extend(element.get("children", []))
            pending.extend(element.get("shadowRoots", []))
            pending.extend(element.get("pseudoElements", []))
            if element.get("contentDocument"):
                pending.append(element["contentDocument"])
        by_id = {n["nodeId"]: n for n in tree}

        text_cache = {}

        def text(node, seen):
            # Bound malformed/cyclic engine trees; never hang the interpreter.
            identity = node.get("nodeId")
            if identity in seen:
                return ""
            if identity in text_cache:
                return text_cache[identity]
            seen = seen | {identity}
            value = " ".join([self.adapter.ax_value(node.get("name")),
                              *[text(by_id[c], seen) for c in node.get("childIds", []) if c in by_id]])
            text_cache[identity] = value
            return value

        nodes = []
        interactive_roles = {"button", "textbox", "searchbox", "combobox", "link", "checkbox", "radio", "slider", "spinbutton", "tab"}
        ordered, seen = [], set()

        def walk(node):
            if node["nodeId"] in seen:
                return
            seen.add(node["nodeId"])
            ordered.append(node)
            for child in node.get("childIds", []):
                if child in by_id:
                    walk(by_id[child])

        for n in tree:
            if n.get("parentId") not in by_id:
                walk(n)
        for n in tree:
            walk(n)
        namespace = scope["session_id"] + ":" + scope["frame_id"] + ":"

        def children(ids, visited):
            result = []
            for identity in ids:
                child = by_id.get(identity)
                if child is None or identity in visited:
                    continue
                if child.get("ignored") or not child.get("backendDOMNodeId"):
                    result.extend(children(child.get("childIds", []), visited | {identity}))
                else:
                    result.append(namespace + identity)
            return result

        for n in ordered:
            if n.get("ignored") or not n.get("backendDOMNodeId"):
                continue
            role, name = (self.adapter.ax_value(n.get(k)) for k in ("role", "name"))
            name = flat_name(name)
            # Native select popups are AX-only; their options are used for
            # keyboard selection, never as backend DOM input targets.
            if n["backendDOMNodeId"] not in by_backend and role not in {"option", "MenuListPopup"}:
                if missing is not None and role in interactive_roles | {"heading", "status", "alert"}:
                    missing.append(n["backendDOMNodeId"])
                continue
            element = by_backend.get(n["backendDOMNodeId"], {})
            attributes = element.get("attributes", [])
            properties = {p["name"]: self.adapter.ax_value(p.get("value")) for p in n.get("properties", [])}
            nodes.append({"index": len(nodes), "role": role, "name": name,
                          "value": self.adapter.ax_value(n.get("value")),
                          "text": text(n, set()), "backendDOMNodeId": n["backendDOMNodeId"],
                          "interactive": role in interactive_roles, "properties": properties,
                          "tag": element.get("localName", element.get("nodeName", "")),
                          "attributes": dict(zip(attributes[::2], attributes[1::2])),
                          "session_id": scope["session_id"], "frame_id": scope["frame_id"], "target_id": scope["target_id"],
                          "ax_id": namespace + n["nodeId"], "child_ids": children(n.get("childIds", []), {n["nodeId"]})})
        return nodes

    async def object_id(self, node):
        result = await self.send("DOM.resolveNode", {"backendNodeId": node["backendDOMNodeId"]}, session_id=node["session_id"])
        return result["object"]["objectId"]

    async def point(self, node):
        await self.send("DOM.scrollIntoViewIfNeeded", {"backendNodeId": node["backendDOMNodeId"]}, session_id=node["session_id"])
        object_id = await self.object_id(node)
        result = await self.send("Runtime.callFunctionOn", {
            "objectId": object_id, "returnByValue": True,
            "functionDeclaration": """function() {
                const r = this.getBoundingClientRect();
                const x = r.x + r.width / 2, y = r.y + r.height / 2;
                const root = this.getRootNode();
                let hit = root.elementFromPoint ? root.elementFromPoint(x, y) : document.elementFromPoint(x, y);
                for (let p=hit; p; p=p.assignedSlot || p.parentElement || p.getRootNode().host)
                    if (p === this) { hit = this; break; }
                let disabled = !!this.disabled;
                for (let p = this; p; p = p.assignedSlot || p.parentElement || p.getRootNode().host)
                    disabled ||= p.getAttribute('aria-disabled') === 'true';
                const style = getComputedStyle(this);
                return {x, y, ready: this.ownerDocument.readyState, box: [r.x, r.y, r.width, r.height], enabled: !disabled, readonly: !!this.readOnly,
                        visible: r.width > 0 && r.height > 0 && style.visibility !== 'hidden' && style.display !== 'none' && style.opacity !== '0',
                        hit: hit === this || this.contains(hit)};
            }"""}, session_id=node["session_id"])
        point = result.get("result", {}).get("value", {})
        quads = await self.send("DOM.getContentQuads", {"backendNodeId": node["backendDOMNodeId"]}, session_id=node["session_id"])
        if not quads.get("quads"):
            return {**point, "visible": False}
        quad = quads["quads"][0]
        point.update(x=sum(quad[::2]) / 4, y=sum(quad[1::2]) / 4)
        node["actionability"] = point
        # Native coordinates include same-process frame offsets. The local
        # DOM read above also checks disabled/hidden state and shadow hits.
        viewport = (await self.send("Page.getLayoutMetrics", session_id=node["session_id"]))["cssLayoutViewport"]
        # getNodeForLocation uses document coordinates; quads and Input use
        # viewport coordinates. Preserve this distinction after scrolling.
        hit = await self.send("DOM.getNodeForLocation", {"x": round(point["x"] + viewport["pageX"]), "y": round(point["y"] + viewport["pageY"]),
                              "includeUserAgentShadowDOM": True}, session_id=node["session_id"])
        point["hit_backend_id"] = hit.get("backendNodeId")
        if hit.get("backendNodeId") != node["backendDOMNodeId"]:
            hit_object = await self.object_id({**node, "backendDOMNodeId": hit["backendNodeId"]})
            contains = await self.send("Runtime.callFunctionOn", {"objectId": object_id, "returnByValue": True,
                                      "functionDeclaration": "function(hit) { for (let p=hit; p; p=p.assignedSlot || p.parentElement || p.getRootNode().host) if(p===this)return true; return false; }",
                                      "arguments": [{"objectId": hit_object}]}, session_id=node["session_id"])
            point["hit"] = point.get("hit") and contains.get("result", {}).get("value") is True
        point["hit"] = point.get("hit") and await self.frames.ancestor_hit(node["session_id"], point)
        return point

    async def actionable(self, node, step):
        if "id" in node:  # Observed tab, rather than an element.
            return True
        if str(node.get("properties", {}).get("disabled", "false")).lower() == "true":
            return False

        def pointer_ready(point):
            return (point.get("ready") == "complete" and point.get("enabled") and point.get("visible")
                    and point.get("hit") and point.get("box")
                    and not (step["op"] == "fill" and point.get("readonly")))

        try:
            if step["op"] == "press":
                # Keyboard focus uses the freshly observed native identity. It
                # does not need a stationary, pointer-hit-testable coordinate.
                object_id = await self.object_id(node)
                document = await self.send("Runtime.callFunctionOn", {"objectId": object_id,
                    "returnByValue": True, "functionDeclaration": "function() { return this.ownerDocument.readyState; }"},
                    session_id=node["session_id"])
                ready = document.get("result", {}).get("value")
                node["actionability"] = {"enabled": True, "document_ready": ready,
                    "input_modality": "keyboard", "pointer_hit_required": False}
                if ready != "complete":
                    return False
                return True
            previous = await self.point(node)
            if not pointer_ready(previous):
                return False
            # Stable geometry is measured twice on the current native target;
            # rebuilding a large DOM/AX snapshot is not a geometry observation.
            await asyncio.sleep(0.04)
            point = await self.point(node)
        except StaleFrameObservation:
            return False
        except RuntimeError as exc:
            node["actionability_error"] = str(exc)
            if re.search(r"detached|no node|could not find|cannot find.*(?:context|object)|not.*document|no.*layout object", str(exc), re.I):
                return False  # Explicit stale identity, before input dispatch.
            raise
        node["actionability"] = point
        box = point.get("box")
        if (not pointer_ready(point) or len(previous["box"]) != len(box)
                or any(abs(a - b) >= 0.5 for a, b in zip(box, previous["box"]))):
            return False
        point["stability_boxes"] = [previous["box"], box]
        node["action_point"] = point
        return True

    async def focus(self, node):
        try:
            await self.send("DOM.focus", {"backendNodeId": node["backendDOMNodeId"]}, session_id=node["session_id"])
        except RuntimeError as exc:
            if re.search(r"detached|not focusable|no node|could not find|cannot find.*(?:context|object)", str(exc), re.I):
                raise StaleObservation(str(exc)) from exc
            raise

    async def key(self, key):
        keys = {
            "Enter": (13, "Enter", "\r"), "Tab": (9, "Tab", None), "Escape": (27, "Escape", None),
            "Backspace": (8, "Backspace", None), "Space": (32, "Space", " "),
            "ArrowLeft": (37, "ArrowLeft", None), "ArrowUp": (38, "ArrowUp", None),
            "ArrowRight": (39, "ArrowRight", None), "ArrowDown": (40, "ArrowDown", None),
            "Home": (36, "Home", None), "End": (35, "End", None),
            "PageDown": (34, "PageDown", None), "PageUp": (33, "PageUp", None),
        }
        keycode, code, text = keys[key]
        params = {"key": " " if key == "Space" else key, "code": code, "windowsVirtualKeyCode": keycode}
        await self.send("Input.dispatchKeyEvent", {"type": "keyDown", **params, **({"text": text} if text else {})})
        await self.send("Input.dispatchKeyEvent", {"type": "keyUp", **params})

    async def tabs(self):
        result = await self.send("Target.getTargets", use_session=False)
        nodes = [{"id": n["targetId"], "name": n.get("title", "")}
                 for n in result.get("targetInfos", []) if n.get("type") == "page"]
        return {"nodes": nodes, "raw": nodes}

    async def act(self, step, node, observed, next_step=None):
        if step["op"] == "switch_tab":
            target_id = node["id"]
            if target_id not in self.sessions:
                attached = await self.send("Target.attachToTarget", {"targetId": target_id, "flatten": True}, use_session=False)
                self.sessions[target_id] = attached["sessionId"]
            self.adapter.session_id = self.sessions[target_id]
            await self.frames.select(self.adapter.session_id, target_id)
            await self.send("Target.activateTarget", {"targetId": target_id}, use_session=False)
            return
        self.action_session = node["session_id"]
        try:
            return await self.act_element(step, node, observed, expected_close=bool(
                step.get("allow_context_close") and next_step and next_step["op"] == "switch_tab"))
        finally:
            self.action_session = None

    async def act_element(self, step, node, observed, *, expected_close=False):
        op = step["op"]
        if op == "click":
            point = node["action_point"]
            params = {"x": point["x"], "y": point["y"], "button": "left", "clickCount": 1, "pointerType": "mouse"}
            owner = self.frames.targets.get(self.adapter.session_id, {}).get("id")
            closing_page = (expected_close and node["session_id"] == self.adapter.session_id
                            and node["target_id"] == owner)
            await self.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": point["x"], "y": point["y"]})
            await self.send("Input.dispatchMouseEvent", {"type": "mousePressed", "buttons": 1, **params})
            release = None
            closed = None
            try:
                if closing_page:
                    async def observe_close():
                        while True:
                            tabs = await self.tabs()
                            ids = {tab["id"] for tab in tabs["nodes"]}
                            if owner not in ids:
                                if not ids:
                                    raise RuntimeError("expected close left no surviving page")
                                return True
                            await asyncio.sleep(0.04)
                    # Input is issued once. Native target observations can
                    # confirm closure even when its final acknowledgement is
                    # lost with the closing session. The outer step deadline
                    # bounds both awaited operations.
                    release = asyncio.create_task(self.send("Input.dispatchMouseEvent",
                        {"type": "mouseReleased", "buttons": 0, **params}))
                    closed = asyncio.create_task(observe_close())
                    await asyncio.wait((release, closed), return_when=asyncio.FIRST_COMPLETED)
                    if release.done():
                        await release
                    elif closed.done() and await closed:
                        return {"context_closed_after_click": True}
                else:
                    await self.send("Input.dispatchMouseEvent", {"type": "mouseReleased", "buttons": 0, **params})
            except Exception as exc:
                # Only this declared final release can recover a native page
                # closure. Errors before input or in OOPIF sessions still fail.
                if closing_page and re.search(r"(?:target|session).*?(?:closed|not found)|no session", str(exc), re.I):
                    tabs = await self.tabs()
                    ids = {tab["id"] for tab in tabs["nodes"]}
                    if ids and owner not in ids:
                        return {"context_closed_after_click": True}
                raise
            finally:
                for operation in (release, closed):
                    if operation is not None and not operation.done():
                        operation.cancel()
                await asyncio.gather(*(operation for operation in (release, closed) if operation is not None), return_exceptions=True)
        elif op == "fill":
            await self.focus(node)
            params = {"modifiers": 2, "key": "a", "code": "KeyA", "windowsVirtualKeyCode": 65}
            await self.send("Input.dispatchKeyEvent", {"type": "keyDown", **params})
            await self.send("Input.dispatchKeyEvent", {"type": "keyUp", **params})
            # Inserting empty text does not clear a selection on every engine.
            await self.key("Backspace")
            if step["value"]:
                await self.send("Input.insertText", {"text": step["value"]})
        elif op == "press":
            await self.focus(node)
            await self.key(step["key"])
        elif op == "select":
            by_id = {n["ax_id"]: n for n in observed["nodes"]}
            options = []
            pending = list(node["child_ids"])
            seen = set()
            while pending:
                identity = pending.pop(0)
                if identity in seen or identity not in by_id:
                    continue
                seen.add(identity)
                child = by_id[identity]
                if child["role"] == "option" and str(child["properties"].get("disabled", "false")).lower() != "true":
                    options.append(child)
                pending.extend(child["child_ids"])
            matches = [i for i, option in enumerate(options) if option["name"] == step["value"]]
            if len(matches) != 1:
                raise RuntimeError("select option absent or ambiguous in observation")
            await self.focus(node)
            # Traverse the native popup before committing once. Navigating a
            # closed controlled select can fire onchange at every intermediate
            # option, rerendering the control before traversal completes.
            await self.key("Space")
            await self.key("Home")
            for _ in range(matches[0]):
                await self.key("ArrowDown")
            await self.key("Enter")
            while True:
                after = await self.observe()
                selected = next((n for n in after["nodes"] if (n["session_id"], n["backendDOMNodeId"]) == (node["session_id"], node["backendDOMNodeId"])), None)
                if selected is None:
                    selected = resolve_target(after["nodes"], step["target"])
                if selected is not None and selected["value"] == step["value"]:
                    break
                # A framework can render its prior value while its server
                # write settles. Observe within the same deadline; no input
                # is retried after the final Enter.
                await asyncio.sleep(0.04)
        elif op == "scroll":
            point = node["action_point"]
            dx = step["amount"] * (-1 if step["direction"] == "left" else 1) if step["direction"] in ("left", "right") else 0
            dy = step["amount"] * (-1 if step["direction"] == "up" else 1) if step["direction"] in ("up", "down") else 0
            await self.send("Input.dispatchMouseEvent", {"type": "mouseWheel", "x": point["x"], "y": point["y"], "deltaX": dx, "deltaY": dy})
        else:
            raise RuntimeError(f"unsupported oracle op {op}")


def observation_digest(raw, count):
    encoded = json.dumps(raw, sort_keys=True, ensure_ascii=False).encode()
    return {"sha256": hashlib.sha256(encoded).hexdigest(), "bytes": len(encoded), "count": count}


async def run_cdp_oracle(adapter):
    config = adapter.payload["oracle"]
    if config["protocol"] != "l3_oracle/1":
        raise ValueError("unsupported oracle protocol")
    oracle = CdpOracle(adapter)
    started_episode = time.monotonic()
    first_break = None
    waiting_documents = False
    try:
        async with asyncio.timeout(min(config["step_timeout_ms"] / 1000, adapter.budget_deadline - time.monotonic())):
            await adapter.ensure_session()
            await oracle.frames.start()
            await adapter.navigate_and_settle(adapter.fixture_url, config["step_timeout_ms"])
            if config.get("documents"):
                waiting_documents = True
                while True:
                    observed = await oracle.observe()
                    if all(resolve_target(observed["nodes"], target) for target in config["documents"]):
                        break
                    await asyncio.sleep(0.04)
                waiting_documents = False
    except Exception as exc:
        first_break = {"index": -1, "op": "navigate", "detail": str(exc) or type(exc).__name__}
        if waiting_documents and isinstance(exc, TimeoutError):
            first_break.update(failure_class="infra", detail="fixture child document bootstrap incomplete: TimeoutError")
    results = []
    for index, step in enumerate(adapter.payload["steps"]):
        started = time.monotonic()
        row = {"index": index, "op": step["op"], "ok": False}
        if first_break:
            row["skipped"] = True
        else:
            timeout = min(step.get("timeout_ms", config["step_timeout_ms"]) / 1000, adapter.budget_deadline - time.monotonic())
            try:
                async with asyncio.timeout(timeout):
                    while True:
                        observed = await (oracle.tabs() if step["op"] == "switch_tab" else oracle.observe())
                        row["observation"] = observation_digest(observed["raw"], row.get("observation", {}).get("count", 0) + 1)
                        node = None
                        if step["op"] == "switch_tab":
                            matches = [n for n in observed["nodes"] if n["name"] == step["title"]]
                            if len(matches) > 1 and "nth" not in step:
                                raise RuntimeError("ambiguous observed tab title; specify nth")
                            nth = step.get("nth", 0)
                            node = matches[nth] if 0 <= nth < len(matches) else None
                        elif "target" in step:
                            node = resolve_target(observed["nodes"], step["target"])
                        if step["op"] == "observe" or node:
                            row["resolved"] = node
                            if step["op"] not in ("observe", "wait_for", "assert_observed"):
                                if not await oracle.actionable(node, step):
                                    row["waiting_for_actionability"] = True
                                    await asyncio.sleep(0.04)
                                    continue
                                try:
                                    next_step = adapter.payload["steps"][index + 1:index + 2]
                                    outcome = await oracle.act(step, node, observed, next_step[0] if next_step else None)
                                    if outcome and outcome.get("context_closed_after_click"):
                                        row["context_closed_after_click"] = True
                                except StaleObservation:
                                    await asyncio.sleep(0.04)
                                    continue
                                if "ack" in step:
                                    while True:
                                        acknowledged = await oracle.observe()
                                        row["ack_observation"] = observation_digest(acknowledged["raw"], row.get("ack_observation", {}).get("count", 0) + 1)
                                        if resolve_target(acknowledged["nodes"], step["ack"]):
                                            break
                                        await asyncio.sleep(0.04)
                            break
                        if step["op"] == "assert_observed":
                            raise RuntimeError("target absent from observation")
                        await asyncio.sleep(0.04)
                row["ok"] = True
            except Exception as exc:
                row["error"] = (str(exc) or type(exc).__name__)[:1000]
                first_break = {"index": index, "op": step["op"], "detail": row["error"]}
        if config["perf"]["step_latency"] and not row.get("skipped"):
            row["latency_ms"] = round((time.monotonic() - started) * 1000, 3)
        if row.get("resolved"):
            row["resolved"] = {k: v for k, v in row["resolved"].items() if k not in {"text", "attributes", "child_ids"}}
        results.append(row)
        with (adapter.artifact_dir / "oracle.jsonl").open("a") as fh:
            fh.write(json.dumps(row) + "\n")
    reward, diagnostic_error = None, None
    prop = config["diagnostics"]["in_page_reward"]
    if prop:
        if not re.fullmatch(r"[A-Za-z_$][\w$]*(\.[A-Za-z_$][\w$]*)*", prop):
            raise ValueError("invalid diagnostic reward property")
        expression = f"(() => {{ let v = window; for (const k of {json.dumps(prop.split('.'))}) {{ if (v == null) return null; v = v[k]; }} return typeof v === 'number' || typeof v === 'boolean' ? v : null; }})()"
        try:
            async with asyncio.timeout(min(1, adapter.budget_deadline - time.monotonic())):
                reward = await adapter.eval_expr(expression)
        except Exception as exc:
            diagnostic_error = str(exc) or type(exc).__name__
    final_url, url_error = None, None
    if config.get("final_url"):
        try:
            async with asyncio.timeout(min(3, adapter.budget_deadline - time.monotonic())):
                final_url = await adapter.eval_expr("location.href")
        except Exception as exc:
            url_error = str(exc) or type(exc).__name__
    return {"step_results": results, "oracle_break": first_break, "in_page_reward": reward,
            **({"final_url": final_url, "final_url_error": url_error} if config.get("final_url") else {}),
            "diagnostic_error": diagnostic_error, "observation_surface": "cdp_use.browser_use_dom_ax",
            **({"wall_time_ms": (time.monotonic() - started_episode) * 1000} if config["perf"]["wall_time"] else {})}
