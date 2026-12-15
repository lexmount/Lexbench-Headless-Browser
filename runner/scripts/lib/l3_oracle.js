"use strict";

// One solver for the JS adapters. Hooks expose only native observations and
// actions; this module never queries a DOM or invents a selector/ref/uid.
const fs = require("fs");
const crypto = require("crypto");
const path = require("path");

function flatName(value) {
  return String(value).replace(/[\u200b\u00ad]/g, "").replace(/\s+/gu, " ").trim();
}

function quotedName(token) {
  if (!token) return "";
  return flatName(JSON.parse(token));
}

function mcpSnapshotNodes(root) {
  if (!root || typeof root !== "object" || typeof root.id !== "string") {
    throw new Error("MCP native structured snapshot missing uid");
  }
  const visit = node => {
    const subtrees = (node.children || []).map(visit);
    const children = subtrees.flat();
    const observed = { role: node.role || "ignored", name: flatName(node.name || ""), uid: node.id,
      disabled: node.disabled === true,
      // A child's text already contains its descendants. Repeating every
      // flattened descendant here grows exponentially through framework DOM.
      text: [node.name || "", node.value ?? "", ...subtrees.map(nodes => nodes[0].text)].join("\n"),
      ...(["combobox", "listbox"].includes(node.role) ? { options: children.filter(n => n.role === "option") } : {}) };
    return [observed, ...children];
  };
  return visit(root);
}

function snapshotNodes(raw, surface) {
  if (surface === "playwright") {
    // Use the YAML implementation bundled with the pinned serializer. In
    // particular a quoted scalar and a quoted map key have identical meaning.
    let yaml;
    try { ({ yaml } = require("playwright-core/lib/utilsBundle")); }
    catch (cause) {
      let version = "unavailable";
      try { version = require("playwright-core/package.json").version; } catch {}
      const error = new Error(`pinned Playwright ${version} YAML parser unavailable: ${cause.message}`);
      error.failure_class = "infra";
      throw error;
    }
    const document = yaml.parseDocument(String(raw), { schema: "failsafe", uniqueKeys: false });
    if (document.errors.length) throw new Error(`invalid aria snapshot YAML: ${document.errors[0].message}`);
    const nodes = [];
    const visit = items => {
      if (!Array.isArray(items)) return {nodes: [], texts: []};
      const descendants = [], texts = [];
      for (const item of items) {
        for (const [label, children] of typeof item === "string" ? [[item, null]] : Object.entries(item || {})) {
          const match = /^(\w+)(?:\s+("(?:\\.|[^"\\])*"))?/.exec(label);
          if (!match) continue;
          const nested = visit(children);
          const ref = /\[ref=([A-Za-z0-9_-]+)\]/.exec(label);
          const node = { role: match[1], name: quotedName(match[2]),
            text: [label, typeof children === "string" ? children : "", ...nested.texts].filter(Boolean).join("\n"),
            disabled: /\[disabled\]/.test(label), ...(ref ? { ref: ref[1] } : {}),
            ...(["combobox", "listbox"].includes(match[1]) ? { options: nested.nodes.filter(n => n.role === "option") } : {}) };
          descendants.push(node, ...nested.nodes);
          texts.push(node.text);
        }
      }
      return {nodes: descendants, texts};
    };
    nodes.push(...visit(document.toJS({ maxAliasCount: 0 })).nodes);
    return nodes;
  }
  if (surface === "mcp") return mcpSnapshotNodes(raw);
  const lines = String(raw).split("\n");
  const nodes = [];
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const pattern = /^(\s*)-\s+([\w]+)(?:\s+("(?:\\.|[^"\\])*"))?/;
    const match = pattern.exec(line);
    if (!match) continue;
    const role = match[2];
    const name = quotedName(match[3]);
    const ref = surface === "agent_browser" ? /\[[^\]]*\bref=([A-Za-z0-9_-]+)/.exec(line.slice(match[0].length)) : null;
    let text = line.trim();
    for (let j = i + 1; j < lines.length && /^\s*/.exec(lines[j])[0].length > match[1].length; j++) {
      text += "\n" + lines[j].trim();
    }
    const options = role === "combobox" || role === "listbox"
      ? snapshotNodes(text.split("\n").slice(1).join("\n"), surface).filter(n => n.role === "option") : undefined;
    nodes.push({ role, name, text, disabled: /(?:\[disabled\]|\bdisabled\b)/.test(line.slice(match[0].length)),
      ...(options ? { options } : {}),
      ...(ref ? { ref: "@" + ref[1] } : {}) });
  }
  return nodes;
}

function resolveTarget(nodes, target) {
  const matches = nodes.filter(n => n.role === target.role && n.name === flatName(target.name) &&
    (target.text === undefined || String(n.text || "").includes(target.text)));
  if (!matches.length) return null;
  if (target.nth === undefined && matches.length !== 1) {
    throw new Error(`ambiguous observed target ${JSON.stringify(target)}: ${matches.length} matches; specify nth`);
  }
  return matches[target.nth === undefined ? 0 : target.nth] || null;
}

async function bounded(fn, timeoutMs) {
  if (timeoutMs <= 0) throw new Error("episode budget exhausted");
  let timer;
  const deadline = new Promise((_, reject) => {
    timer = setTimeout(() => reject(new Error("oracle step timeout")), timeoutMs);
  });
  try {
    return await Promise.race([fn(), deadline]);
  } finally { clearTimeout(timer); }
}

function operationBudget(deadline) {
  let cancelled = false;
  return {
    remaining: () => {
      const remaining = Math.ceil(deadline - performance.now());
      if (cancelled || remaining <= 0) throw new Error("oracle step timeout");
      return remaining;
    },
    cancel: () => { cancelled = true; },
  };
}

function oracleDeadline(taskMs, started = performance.now()) {
  // Short episodes retain 90% of their budget; long episodes reserve 3s.
  return started + taskMs - Math.min(3000, taskMs / 10);
}

function observationDigest(raw, count) {
  const bytes = Buffer.from(JSON.stringify(raw) ?? "null");
  return { sha256: crypto.createHash("sha256").update(bytes).digest("hex"), bytes: bytes.length, count };
}

function resolvedIdentity(node) {
  if (!node) return null;
  const { text, options, attributes, ...identity } = node;
  return identity;
}

async function runOracle(config, steps, hooks, artifactDir, budgetDeadline) {
  if (config.protocol !== "l3_oracle/1") throw new Error("unsupported oracle protocol");
  const results = [];
  const startedEpisode = performance.now();
  let firstBreak = null;
  let aborted = false;
  const abortOnTimeout = async error => {
    if (aborted || !/timeout|budget exhausted/i.test(String(error.message || error))) return;
    aborted = true;
    if (hooks.abort) {
      try { await bounded(() => hooks.abort(), 1000); } catch { /* outer adapter cleanup remains mandatory */ }
    }
  };
  const tracePath = path.join(artifactDir, "oracle.jsonl");
  const navigationBudget = operationBudget(Math.min(budgetDeadline, performance.now() + config.step_timeout_ms));
  let waitingDocuments = false;
  try {
    await bounded(async () => {
      await hooks.start(navigationBudget);
      if (config.documents?.length) {
        waitingDocuments = true;
        for (;;) {
          const observed = await hooks.observe(navigationBudget);
          if (config.documents.every(target => resolveTarget(observed.nodes, target))) break;
          await new Promise(resolve => setTimeout(resolve, 40));
          navigationBudget.remaining();
        }
        waitingDocuments = false;
      }
    }, navigationBudget.remaining());
  } catch (err) {
    if (waitingDocuments && /timeout|budget exhausted/i.test(String(err.message || err))) {
      err.failure_class = "infra";
      err.message = "fixture child document bootstrap incomplete: " + err.message;
    }
    navigationBudget.cancel();
    firstBreak = { index: -1, op: "navigate", detail: String(err.message || err),
      ...(err.failure_class ? { failure_class: err.failure_class } : {}) };
    await abortOnTimeout(err);
  }
  finally { navigationBudget.cancel(); }
  for (let index = 0; index < steps.length; index++) {
    const step = steps[index];
    const started = performance.now();
    const row = { index, op: step.op, ok: false };
    if (firstBreak) row.skipped = true;
    else {
      const deadline = Math.min(budgetDeadline, performance.now() + (step.timeout_ms || config.step_timeout_ms));
      const budget = operationBudget(deadline);
      try {
        await bounded(async () => {
          for (;;) {
            budget.remaining();
            const observed = step.op === "switch_tab" ? await hooks.tabs(budget) : await hooks.observe(budget);
            budget.remaining();
            row.observation = observationDigest(observed.raw, (row.observation?.count || 0) + 1);
            let target = null;
            if (step.op === "switch_tab") {
              const matches = observed.nodes.filter(n => n.name === step.title);
              if (step.nth === undefined && matches.length > 1) throw new Error("ambiguous observed tab title; specify nth");
              target = matches[step.nth || 0];
            } else if (step.target) target = resolveTarget(observed.nodes, step.target);
            if (step.op === "observe" || target) {
              row.resolved = target;
              if (!["observe", "wait_for", "assert_observed"].includes(step.op)) {
                if (target.disabled || hooks.actionable && !await hooks.actionable(target, budget, step)) {
                  row.waiting_for_actionability = true;
                  await new Promise(resolve => setTimeout(resolve, 40));
                  continue; // Refresh the native observation before trying input.
                }
                const outcome = await hooks.act(step, target, budget, { nextStep: steps[index + 1] });
                budget.remaining();
                if (outcome && outcome.context_closed_after_click) row.context_closed_after_click = true;
                // Only a native, explicit pre-dispatch refusal may be retried.
                // Errors after input might mean a click already happened.
                if (outcome && outcome.input_blocked) {
                  row.waiting_for_actionability = true;
                  await new Promise(resolve => setTimeout(resolve, 40));
                  continue;
                }
                if (step.ack) {
                  for (;;) {
                    const acknowledged = await hooks.observe(budget);
                    budget.remaining();
                    row.ack_observation = observationDigest(acknowledged.raw, (row.ack_observation?.count || 0) + 1);
                    if (resolveTarget(acknowledged.nodes, step.ack)) break;
                    await new Promise(resolve => setTimeout(resolve, 40));
                  }
                }
              }
              break;
            }
            if (step.op === "assert_observed") throw new Error("target absent from observation");
            if (performance.now() >= deadline) throw new Error("target absent until step timeout");
            await new Promise(resolve => setTimeout(resolve, 40));
          }
        }, deadline - performance.now());
        row.ok = true;
      } catch (err) {
        budget.cancel();
        row.error = String(err.message || err).slice(0, 1000);
        firstBreak = { index, op: step.op, detail: row.error,
          ...(err.failure_class ? { failure_class: err.failure_class } : {}) };
        await abortOnTimeout(err);
      } finally { budget.cancel(); }
    }
    if (config.perf.step_latency && !row.skipped) row.latency_ms = Math.round((performance.now() - started) * 1000) / 1000;
    if (row.resolved) row.resolved = resolvedIdentity(row.resolved);
    results.push(row);
    fs.appendFileSync(tracePath, JSON.stringify(row) + "\n");
  }
  let reward = null;
  let diagnosticError = aborted ? "diagnostics unavailable after oracle timeout" : null;
  if (config.diagnostics.in_page_reward && !aborted) {
    try {
      reward = await bounded(() => hooks.reward(config.diagnostics.in_page_reward), Math.min(1000, budgetDeadline - performance.now()));
      if (reward === undefined) reward = null;
    } catch (err) { diagnosticError = String(err.message || err); }
  }
  let finalUrl = null, urlError = null;
  if (config.final_url && hooks.url && !aborted) {
    const budget = operationBudget(Math.min(budgetDeadline, performance.now() + 3000));
    try { finalUrl = await bounded(() => hooks.url(budget), budget.remaining()); }
    catch (err) { urlError = String(err.message || err); }
    finally { budget.cancel(); }
  }
  return { step_results: results, oracle_break: firstBreak, in_page_reward: reward,
    ...(config.final_url ? { final_url: finalUrl, final_url_error: urlError } : {}),
    diagnostic_error: diagnosticError, observation_surface: hooks.surface,
    ...(config.perf.wall_time ? { wall_time_ms: performance.now() - startedEpisode } : {}) };
}

// Only a dotted property read is allowed for diagnostic rewards. No eval from
// episode data; reward observations never enter the scoring predicate.
function rewardExpression(property) {
  if (!/^[A-Za-z_$][\w$]*(\.[A-Za-z_$][\w$]*)*$/.test(property)) throw new Error("invalid reward property");
  return `(() => { let v = window; for (const k of ${JSON.stringify(property.split("."))}) { if (v == null) return null; v = v[k]; } return typeof v === "number" || typeof v === "boolean" ? v : null; })()`;
}

module.exports = { flatName, oracleDeadline, snapshotNodes, resolveTarget, runOracle, rewardExpression };
