"use strict";

// One solver for the JS adapters. Hooks expose only native observations and
// actions; this module never queries a DOM or invents a selector/ref/uid.
const fs = require("fs");
const path = require("path");

function quotedName(token) {
  if (!token) return "";
  return JSON.parse(token);
}

function snapshotNodes(raw, surface) {
  const lines = String(raw).split("\n");
  const nodes = [];
  for (let i = 0; i < lines.length; i++) {
    // ariaSnapshot is YAML. A colon/hash in a name can quote the entire
    // role/name row as a single-quoted scalar, including doubled apostrophes.
    const scalar = /^(\s*-\s+)'((?:[^']|'')*)'(:?)$/.exec(lines[i]);
    const line = scalar ? scalar[1] + scalar[2].replace(/''/g, "'") + scalar[3] : lines[i];
    const pattern = surface === "mcp"
      ? /^(\s*)uid=(\S+)\s+(\S+)(?:\s+("(?:\\.|[^"\\])*"))?/
      : /^(\s*)-\s+([\w]+)(?:\s+("(?:\\.|[^"\\])*"))?/;
    const match = pattern.exec(line);
    if (!match) continue;
    const role = surface === "mcp" ? match[3] : match[2];
    const name = quotedName(surface === "mcp" ? match[4] : match[3]);
    const ref = surface === "agent_browser" ? /\[[^\]]*\bref=([A-Za-z0-9_-]+)/.exec(line.slice(match[0].length)) : null;
    let text = line.trim();
    for (let j = i + 1; j < lines.length && /^\s*/.exec(lines[j])[0].length > match[1].length; j++) {
      text += "\n" + lines[j].trim();
    }
    const options = role === "combobox" || role === "listbox"
      ? snapshotNodes(text.split("\n").slice(1).join("\n"), surface).filter(n => n.role === "option") : undefined;
    nodes.push({ role, name, text, ordinal: nodes.filter(n => n.role === role && n.name === name).length,
      ...(surface === "mcp" ? { uid: match[2] } : {}),
      ...(options ? { options } : {}),
      ...(ref ? { ref: "@" + ref[1] } : {}) });
  }
  return nodes;
}

function resolveTarget(nodes, target) {
  const matches = nodes.filter(n => n.role === target.role && n.name === target.name &&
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
      if (cancelled || Date.now() >= deadline) throw new Error("oracle step timeout");
      return deadline - Date.now();
    },
    cancel: () => { cancelled = true; },
  };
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
  const navigationBudget = operationBudget(Math.min(budgetDeadline, Date.now() + config.step_timeout_ms));
  try {
    await bounded(() => hooks.start(navigationBudget), navigationBudget.remaining());
  } catch (err) {
    navigationBudget.cancel();
    firstBreak = { index: -1, op: "navigate", detail: String(err.message || err) };
    await abortOnTimeout(err);
  }
  finally { navigationBudget.cancel(); }
  for (let index = 0; index < steps.length; index++) {
    const step = steps[index];
    const started = performance.now();
    const row = { index, op: step.op, ok: false };
    if (firstBreak) row.skipped = true;
    else {
      const deadline = Math.min(budgetDeadline, Date.now() + (step.timeout_ms || config.step_timeout_ms));
      const budget = operationBudget(deadline);
      try {
        await bounded(async () => {
          for (;;) {
            budget.remaining();
            const observed = step.op === "switch_tab" ? await hooks.tabs(budget) : await hooks.observe(budget);
            budget.remaining();
            row.observation = observed.raw;
            let target = null;
            if (step.op === "switch_tab") {
              const matches = observed.nodes.filter(n => n.name === step.title);
              if (step.nth === undefined && matches.length > 1) throw new Error("ambiguous observed tab title; specify nth");
              target = matches[step.nth || 0];
            } else if (step.target) target = resolveTarget(observed.nodes, step.target);
            if (step.op === "observe" || target) {
              row.resolved = target;
              if (!["observe", "wait_for", "assert_observed"].includes(step.op)) {
                await hooks.act(step, target, budget);
                budget.remaining();
              }
              break;
            }
            if (step.op === "assert_observed") throw new Error("target absent from observation");
            if (Date.now() >= deadline) throw new Error("target absent until step timeout");
            await new Promise(resolve => setTimeout(resolve, 40));
          }
        }, deadline - Date.now());
        row.ok = true;
      } catch (err) {
        budget.cancel();
        row.error = String(err.message || err).slice(0, 1000);
        firstBreak = { index, op: step.op, detail: row.error };
        await abortOnTimeout(err);
      } finally { budget.cancel(); }
    }
    if (config.perf.step_latency && !row.skipped) row.latency_ms = Math.round((performance.now() - started) * 1000) / 1000;
    results.push(row);
    fs.appendFileSync(tracePath, JSON.stringify(row) + "\n");
  }
  let reward = null;
  let diagnosticError = aborted ? "diagnostics unavailable after oracle timeout" : null;
  if (config.diagnostics.in_page_reward && !aborted) {
    try {
      reward = await bounded(() => hooks.reward(config.diagnostics.in_page_reward), Math.min(1000, budgetDeadline - Date.now()));
      if (reward === undefined) reward = null;
    } catch (err) { diagnosticError = String(err.message || err); }
  }
  let finalUrl = null, urlError = null;
  if (hooks.url && !aborted) {
    try { finalUrl = await bounded(() => hooks.url(), Math.min(3000, budgetDeadline - Date.now())); }
    catch (err) { urlError = String(err.message || err); }
  }
  return { step_results: results, oracle_break: firstBreak, in_page_reward: reward,
    final_url: finalUrl, final_url_error: urlError,
    diagnostic_error: diagnosticError, observation_surface: hooks.surface,
    ...(config.perf.wall_time ? { wall_time_ms: performance.now() - startedEpisode } : {}) };
}

// Only a dotted property read is allowed for diagnostic rewards. No eval from
// episode data; reward observations never enter the scoring predicate.
function rewardExpression(property) {
  if (!/^[A-Za-z_$][\w$]*(\.[A-Za-z_$][\w$]*)*$/.test(property)) throw new Error("invalid reward property");
  return `(() => { let v = window; for (const k of ${JSON.stringify(property.split("."))}) { if (v == null) return null; v = v[k]; } return typeof v === "number" || typeof v === "boolean" ? v : null; })()`;
}

module.exports = { snapshotNodes, resolveTarget, runOracle, rewardExpression };
