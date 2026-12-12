"use strict";

// Native driver hooks used inside the existing, identity-verified adapters.
const { snapshotNodes, rewardExpression } = require("./l3_oracle");

// Read-only readiness check on a native observed element, never a selector.
function readiness(el) {
  const r = el.getBoundingClientRect(), style = getComputedStyle(el);
  let disabled = !!el.disabled;
  for (let p = el; p; p = p.assignedSlot || p.parentElement || p.getRootNode().host)
    disabled ||= p.getAttribute('aria-disabled') === 'true';
  const root = el.getRootNode();
  let hit = (root.elementFromPoint ? root : el.ownerDocument).elementFromPoint(r.x+r.width/2,r.y+r.height/2);
  while (hit && hit.shadowRoot) {
    const inner = hit.shadowRoot.elementFromPoint(r.x+r.width/2,r.y+r.height/2);
    if (!inner || inner === hit) break;
    hit = inner;
  }
  for (let p = hit; p; p = p.assignedSlot || p.parentElement || p.getRootNode().host) {
    if (p === el) { hit = el; break; }
  }
  return {ready:el.ownerDocument.readyState,enabled:!disabled,visible:r.width>0&&r.height>0&&style.visibility!=='hidden'&&style.display!=='none'&&style.opacity!=='0',
    hit:hit===el,inViewport:r.x+r.width>0&&r.y+r.height>0&&r.x<innerWidth&&r.y<innerHeight,box:[r.x,r.y,r.width,r.height]};
}

function stableReadiness(requireHit = true) {
  let lastIdentity, lastBox;
  return (identity, state) => {
    const previous = identity === lastIdentity ? lastBox : undefined;
    lastIdentity = identity;
    lastBox = state.box;
    return state.enabled && state.visible && (!requireHit || state.hit === true) && previous &&
      previous.every((v, i) => Math.abs(v - state.box[i]) < 0.5);
  };
}

async function scrollPlaywrightIntoView(handle, budget) {
  const ancestors = [];
  for (let frame = await handle.ownerFrame(); frame && frame.parentFrame(); frame = frame.parentFrame()) {
    budget.remaining();
    ancestors.unshift(frame);
  }
  // Offscreen child frames can stop animation callbacks, while the native
  // scroll operation waits for two stable frames before scrolling. Reveal
  // their native frame elements from the outside in before waiting on the
  // observed control. No selector or synthetic scroll is used.
  for (const frame of ancestors) {
    budget.remaining();
    const element = await frame.frameElement();
    try { await element.scrollIntoViewIfNeeded({timeout: budget.remaining()}); }
    finally { await element.dispose(); }
  }
  await handle.scrollIntoViewIfNeeded({timeout: budget.remaining()});
}

function playwrightHooks(browser, ensurePage, fixtureUrl) {
  let page;
  let observedPages = [];
  const handles = new Map();
  const ready = stableReadiness();
  return {
    surface: "playwright.ariaSnapshot/aria-ref",
    start: async budget => { page = await ensurePage(); await page.goto(fixtureUrl, { waitUntil: "domcontentloaded", timeout: budget.remaining() }); },
    observe: async budget => {
      // AI mode supplies native refs and recursively observes child frames,
      // including OOPIFs. The pinned aria-ref engine carries frame identity.
      await Promise.all([...handles.values()].map(handle => handle.dispose()));
      handles.clear();
      const raw = await page.ariaSnapshot({ mode: "ai", timeout: budget.remaining() });
      return { raw, nodes: snapshotNodes(raw, "playwright") };
    },
    tabs: async () => {
      observedPages = browser.contexts().flatMap(context => context.pages());
      const nodes = await Promise.all(observedPages.map(async (p, id) => ({ id, name: await p.title() })));
      return { raw: nodes, nodes };
    },
    actionable: async (node, budget, step) => {
      if (step.op === "switch_tab") return true;
      if (!node.ref) {
        node.actionability_error = "native observation has no actionable aria-ref yet";
        return false;
      }
      let handle;
      try {
        handle = await page.locator(`aria-ref=${node.ref}`).elementHandle({ timeout: Math.min(120, budget.remaining()) });
        if (!handle) return false;
        if (!await handle.isEnabled()) { await handle.dispose(); return false; }
        if (step.op === "fill" && !await handle.isEditable()) { await handle.dispose(); return false; }
        if (step.op === "press") {
          if (await handle.evaluate(el => el.ownerDocument.readyState) !== "complete") { await handle.dispose(); return false; }
          node.actionability = {enabled: true, document_ready: "complete", input_modality: "keyboard", pointer_hit_required: false};
          handles.set(node.ref, handle);
          return true;
        }
        // Trial clicks dispatch mouse input behind an event interceptor. A
        // timeout can remove it while input is pending, activating the page.
        // Readiness must never click, including on a DOM-changing control.
        await scrollPlaywrightIntoView(handle, budget);
        let state = await handle.evaluate(readiness);
        if (state.ready !== "complete") { await handle.dispose(); return false; }
        if (state.enabled && state.visible && !state.hit) {
          // Hover uses native retry scrolling without dispatching a click.
          // Fixed headers may require several scroll alignments to clear.
          await handle.hover({ timeout: Math.min(1000, budget.remaining()) });
          state = await handle.evaluate(readiness);
        }
        node.actionability = state;
        if (!ready(node.ref, state)) { await handle.dispose(); return false; }
        handles.set(node.ref, handle);
        return true;
      } catch (err) {
        if (handle) await handle.dispose();
        if (/timeout|not attached/i.test(String(err.message))) {
          node.actionability_error = String(err.message).slice(0, 1800);
          return false;
        }
        throw err;
      }
    },
    act: async (step, node, budget, context = {}) => {
      budget.remaining();
      if (step.op === "switch_tab") { page = observedPages[node.id]; await page.bringToFront(); return; }
      if (!node.ref) throw new Error("observed target has no Playwright aria-ref");
      const locator = handles.get(node.ref);
      if (!locator) throw new Error("observed Playwright handle was not checked for actionability");
      if (step.op === "click") {
        try { await locator.click({ timeout: budget.remaining() }); }
        catch (error) {
          // Input can close its own page before Playwright acknowledges it.
          // Accept only the DSL's explicit switch-away lifecycle, never retry.
          if (step.allow_context_close === true && context.nextStep?.op === "switch_tab" &&
              /has been closed|Target closed/i.test(error.message) && /performing click action/i.test(error.message) &&
              page.isClosed() && browser.isConnected() &&
              browser.contexts().some(c => c.pages().some(p => p !== page && !p.isClosed()))) {
            return { context_closed_after_click: true };
          }
          throw error;
        }
      }
      else if (step.op === "fill") await locator.fill(step.value, { timeout: budget.remaining() });
      else if (step.op === "select") await locator.selectOption({ label: step.value }, { timeout: budget.remaining() });
      else if (step.op === "press") await locator.press(step.key, { timeout: budget.remaining() });
      else if (step.op === "scroll") {
        await scrollPlaywrightIntoView(locator, budget);
        await locator.hover({ timeout: budget.remaining() });
        const { x, y } = scrollDelta(step);
        budget.remaining();
        await page.mouse.wheel(x, y);
      } else throw new Error(`unsupported oracle op ${step.op}`);
    },
    reward: async property => page.evaluate(rewardExpression(property)),
    url: async () => page.url(),
    abort: async () => { if (page) await page.close(); },
  };
}

function scrollDelta(step) {
  return { x: step.direction === "left" ? -step.amount : step.direction === "right" ? step.amount : 0,
    y: step.direction === "up" ? -step.amount : step.direction === "down" ? step.amount : 0 };
}

async function scrollMcp(step, node, budget, callTool, evalFn) {
  // The pinned MCP has keyboard input but no wheel tool. Use genuine arrow
  // input on a focusable observed container; JS only focuses and reads it.
  const state = () => evalFn("el => ({x:el.scrollLeft,y:el.scrollTop,maxX:el.scrollWidth-el.clientWidth,maxY:el.scrollHeight-el.clientHeight})", [node.uid], budget.remaining());
  const before = await state();
  const horizontal = step.direction === "left" || step.direction === "right";
  const axis = horizontal ? "x" : "y";
  const sign = step.direction === "up" || step.direction === "left" ? -1 : 1;
  const maximum = before[horizontal ? "maxX" : "maxY"];
  const destination = Math.max(0, Math.min(maximum, before[axis] + sign * step.amount));
  if (destination === before[axis]) return;
  const focused = await evalFn("el => { el.focus(); return document.activeElement === el || el === document.body || el === document.documentElement; }", [node.uid], budget.remaining());
  if (!focused) throw new Error("MCP keyboard scroll requires a focusable observed container");
  const key = { up: "ArrowUp", down: "ArrowDown", left: "ArrowLeft", right: "ArrowRight" }[step.direction];
  let current = before[axis];
  while (sign * (destination - current) > 0) {
    await callTool("press_key", { key }, budget.remaining());
    let next = current;
    for (let poll = 0; poll < 15 && sign * (next - current) <= 0; poll++) {
      next = (await state())[axis];
      if (sign * (next - current) <= 0) await new Promise(resolve => setTimeout(resolve, 20));
    }
    if (sign * (next - current) <= 0) throw new Error("native MCP keyboard scroll made no progress");
    current = next;
  }
}

function agentBrowserHooks(command, evalExpr, fixtureUrl, abort) {
  return {
    surface: "agent_browser.snapshot/refs",
    start: async budget => { await command(["tab", "new", fixtureUrl], budget.remaining()); },
    observe: async budget => {
      try {
        // The native CLI can expose enabled links before deferred page scripts
        // initialize their navigation handlers. Observe a loaded document first;
        // do not replace the page's resulting URL or retry a dispatched click.
        const document = await command(["eval", "document.readyState"], budget.remaining());
        if (!document.data || document.data.result !== "complete")
          return {raw: {document_ready: document.data && document.data.result}, nodes: []};
        const result = await command(["snapshot"], budget.remaining());
        const raw = result.data && result.data.snapshot;
        if (typeof raw !== "string") throw new Error("agent-browser snapshot missing");
        return { raw, nodes: snapshotNodes(raw, "agent_browser") };
      } catch (err) {
        const detail = String(err && err.message || err);
        if (/cannot find (?:default )?execution context|execution context was destroyed|cannot find context with (?:specified )?id/i.test(detail))
          return {raw: {observation_pending: detail}, nodes: []};
        throw err;
      }
    },
    tabs: async budget => {
      const result = await command(["tab", "list"], budget.remaining());
      const tabs = result.data && result.data.tabs;
      if (!Array.isArray(tabs)) throw new Error("agent-browser tab observation missing");
      const active = tabs.find(t => t.active);
      const nodes = [];
      try {
        for (const [index, tab] of tabs.entries()) {
          const id = tab.tabId === undefined ? index : tab.tabId;
          await command(["tab", String(id)], budget.remaining());
          const title = await command(["get", "title"], budget.remaining());
          nodes.push({ id, name: title.data && title.data.title });
        }
      } finally {
        if (active) {
          let remaining = 0;
          try { remaining = budget.remaining(); } catch { /* cancelled; no more input */ }
          if (remaining) await command(["tab", String(active.tabId === undefined ? tabs.indexOf(active) : active.tabId)], remaining);
        }
      }
      return { raw: { tabs, titles: nodes }, nodes };
    },
    actionable: async (node, budget, step) => {
      if (step.op === "switch_tab") return true;
      if (!node.ref) throw new Error("observed target has no agent-browser ref");
      for (const state of ["visible", "enabled"]) {
        const result = await command(["is", state, node.ref], budget.remaining());
        if (!result.data || result.data[state] !== true) return false;
      }
      if (step.op === "press") {
        node.actionability = {enabled: true, visible: true, hit: null, input_modality: "keyboard", pointer_hit_required: false};
        return true;
      }
      await command(["scrollintoview", node.ref], budget.remaining());
      // Snapshot refs can be renumbered when unrelated DOM content changes.
      // Measure consecutive native boxes against this snapshot's current ref,
      // without reusing geometry from another snapshot or another target.
      const ready = stableReadiness(false), boxes = [];
      let box, stable = false;
      for (let sample = 0; sample < 2; sample++) {
        if (sample) await new Promise(resolve => setTimeout(resolve, Math.min(40, budget.remaining())));
        const result = await command(["get", "box", node.ref], budget.remaining());
        box = result.data;
        if (!box || ![box.x, box.y, box.width, box.height].every(Number.isFinite)) {
          throw new Error("agent-browser native box observation missing");
        }
        boxes.push([box.x, box.y, box.width, box.height]);
        stable = Boolean(ready(node.ref, {enabled: true, visible: box.width > 0 && box.height > 0,
          hit: null, box: boxes[sample]}));
      }
      node.actionability = { enabled: true, visible: box.width > 0 && box.height > 0, hit: null,
        hit_observation: "unavailable in pinned CLI; occlusion-dependent episodes require a driver skip",
        box: { x:box.x, y:box.y, width:box.width, height:box.height }, stability_boxes: boxes };
      return stable;
    },
    act: async (step, node, budget) => {
      if (step.op === "switch_tab") { await command(["tab", String(node.id)], budget.remaining()); return; }
      if (!node.ref) throw new Error("observed target has no agent-browser ref");
      if (step.op === "click") {
        try { await command(["click", node.ref], budget.remaining()); }
        catch (err) {
          // Pinned 0.31.1 explicitly refuses covered clicks before dispatch.
          if (/covered by </i.test(String(err.message))) return { input_blocked: true };
          throw err;
        }
      }
      else if (step.op === "fill") await command(["fill", node.ref, step.value], budget.remaining());
      else if (step.op === "select") {
        const option = (node.options || []).filter(n => n.name === step.value);
        if (option.length !== 1 || !option[0].ref) throw new Error("select option absent or ambiguous in snapshot");
        const result = await command(["get", "attr", option[0].ref, "value"], budget.remaining());
        let value = result.data && result.data.value;
        if (value === null || value === undefined) {
          const text = await command(["get", "text", option[0].ref], budget.remaining());
          if (!text.data || typeof text.data.text !== "string") throw new Error("option value observation missing");
          value = text.data.text.replace(/[\t\n\f\r ]+/g, " ").replace(/^ | $/g, "");
        }
        if (typeof value !== "string") throw new Error("option value observation missing");
        await command(["select", node.ref, value], budget.remaining());
      }
      else if (step.op === "press") {
        await command(["focus", node.ref], budget.remaining());
        await command(["press", step.key], budget.remaining());
      } else if (step.op === "scroll") {
        await command(["scroll", step.direction, String(step.amount), "--selector", node.ref], budget.remaining());
      } else throw new Error(`unsupported oracle op ${step.op}`);
    },
    reward: async property => evalExpr(rewardExpression(property)),
    url: async (budget = {remaining: () => 3000}) => {
      const result = await command(["get", "url"], budget.remaining());
      return result.data && result.data.url;
    },
    abort,
  };
}

function mcpHooks(callTool, evalFn, fixtureUrl, abort) {
  const ready = stableReadiness();
  return {
    surface: "chrome_devtools_mcp.take_snapshot/uids",
    start: async budget => { await callTool("new_page", { url: fixtureUrl, timeout: budget.remaining() }, budget.remaining()); },
    observe: async budget => {
      const raw = await callTool("take_snapshot", {}, budget.remaining());
      return { raw, nodes: snapshotNodes(raw.snapshot, "mcp") };
    },
    tabs: async budget => {
      const raw = await callTool("list_pages", {}, budget.remaining());
      const pages = [...raw.matchAll(/^(\d+):\s+(.+)$/gm)];
      const selected = pages.find(p => p[2].includes("[selected]"));
      const nodes = [];
      try {
        for (const p of pages) {
          const id = Number(p[1]);
          await callTool("select_page", { pageId: id }, budget.remaining());
          const snapshot = await callTool("take_snapshot", {}, budget.remaining());
          const root = snapshotNodes(snapshot.snapshot, "mcp").find(n => n.role === "RootWebArea");
          if (root) nodes.push({ id, name: root.name });
        }
      } finally {
        let remaining = 0;
        try { remaining = budget.remaining(); } catch { /* cancelled; no more input */ }
        if (selected && remaining) await callTool("select_page", { pageId: Number(selected[1]) }, remaining);
      }
      return { raw: { pages: raw, titles: nodes }, nodes };
    },
    actionable: async (node, budget, step) => {
      if (step.op === "switch_tab") return true;
      if (!node.uid) throw new Error("observed target has no MCP uid");
      if (step.op === "press") {
        const state = await evalFn("el => el.ownerDocument.readyState", [node.uid], budget.remaining());
        node.actionability = {enabled: !node.disabled, document_ready: state, input_modality: "keyboard", pointer_hit_required: false};
        return !node.disabled && state === "complete";
      }
      const state = await evalFn(readiness.toString(), [node.uid], budget.remaining());
      node.actionability = state;
      if (state.ready !== "complete") return false;
      if (state.enabled && state.visible && (!state.inViewport || !state.hit)) {
        await callTool("hover", { uid: node.uid }, budget.remaining());
        // Native hover also scrolls clipped ancestors within the viewport.
        // Reobserve and repeat hit testing; an overlay still blocks input.
        return false;
      }
      return ready(node.uid, state);
    },
    act: async (step, node, budget) => {
      if (step.op === "switch_tab") { await callTool("select_page", { pageId: node.id }, budget.remaining()); return; }
      if (step.op === "click") await callTool("click", { uid: node.uid }, budget.remaining());
      else if (step.op === "fill") await callTool("fill", { uid: node.uid, value: step.value }, budget.remaining());
      else if (step.op === "select") {
        const options = (node.options || []).filter(n => n.name === step.value);
        if (options.length !== 1) throw new Error("select option absent or ambiguous in snapshot");
        await callTool("click", { uid: options[0].uid }, budget.remaining());
      }
      else if (step.op === "press") {
        await evalFn("el => el.focus()", [node.uid], budget.remaining());
        await callTool("press_key", { key: step.key }, budget.remaining());
      } else if (step.op === "scroll") {
        await scrollMcp(step, node, budget, callTool, evalFn);
      } else throw new Error(`unsupported oracle op ${step.op}`);
    },
    reward: async property => evalFn(`() => ${rewardExpression(property)}`),
    url: async (budget = {remaining: () => 3000}) => {
      const result = await callTool("list_pages", {}, budget.remaining(), true);
      const selected = (result && Array.isArray(result.pages) ? result.pages : []).filter(p => p.selected === true);
      if (selected.length !== 1 || typeof selected[0].url !== "string") throw new Error("MCP selected page URL absent or ambiguous");
      return selected[0].url;
    },
    abort,
  };
}

module.exports = { playwrightHooks, agentBrowserHooks, mcpHooks };
