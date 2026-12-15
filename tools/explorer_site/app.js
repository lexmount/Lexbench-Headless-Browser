/* All evidence is embedded by build_explorer_site.py. No network access is needed. */
"use strict";

const Explorer = (() => {
  const engines = ["chrome", "moli", "lightpanda", "obscura"];
  const names = {chrome: "Chrome", moli: "Moli", lightpanda: "Lightpanda", obscura: "Obscura", kitesurf: "Kitesurf"};
  const archTags = {
    chrome: "Chromium · Reference",
    moli: "Rust · Realtime Layout",
    lightpanda: "Zig / V8 · Native",
    obscura: "Custom · Local",
    kitesurf: "Cloudflare · Remote"
  };
  const escape = value => String(value ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const percent = (passed, total) => total ? (100 * passed / total).toFixed(2) + "%" : "—";
  const number = (value, digits = 2) => Number(value).toLocaleString("en-US", {maximumFractionDigits: digits});
  const shellQuote = value => "'" + String(value).replace(/'/g, "'\\''") + "'";
  const safeArg = value => /^[a-zA-Z0-9_.:,-]+$/.test(value) ? value : shellQuote(value);

  function taskPath(data, task) {
    const subset = data.subsets.find(s => s.subset_id === task.subset);
    return subset.task_glob.replace("*.json", task.task_id + ".json");
  }

  function verdict(result) {
    if (!result || !result.total) return "unscored";
    if (result.pass === result.total) return "pass";
    return result.pass ? "partial" : "fail";
  }

  function searchTasks(tasks, filters) {
    const words = (filters.query || "").trim().toLowerCase().split(/\s+/).filter(Boolean);
    return tasks.filter(task => (!filters.layer || task.layer === filters.layer)
      && (!filters.subset || task.subset === filters.subset)
      && (!filters.driver || task.driver === filters.driver)
      && words.every(word => (task.search_text || [task.task_id, task.summary, task.subset, task.layer,
        task.driver, ...task.tags, ...task.steps, ...task.checks].join(" ").toLowerCase()).includes(word)));
  }

  function command(data, selection) {
    const args = ["python3", "-m", "runner.run", "run"];
    if (selection.scope === "smoke") args.push("--subset", "l1.raw_cdp", "--tag", "purpose.smoke");
    if (selection.scope === "task") {
      if (!selection.task) return "Select a task below to build its command.";
      args.push("--task", safeArg(selection.task.task_id));
    }
    if (selection.scope === "subset") {
      const subset = selection.subset || selection.task?.subset;
      if (!subset) return "Select a subset below to build its command.";
      args.push("--subset", safeArg(subset));
    }
    const selectedEngines = selection.engine === "all" ? engines.join(",") : selection.engine;
    args.push("--engines", safeArg(selectedEngines));
    if (selectedEngines.split(",").includes("moli")) args.push("--moli-layout", safeArg(selection.layout));
    args.push("--score-mode", "independent", "--chrome-baseline", "best_effort", "--k",
      String(data.bench.default_k_runs), "--seed", selection.scope === "smoke" ? "smoke" : safeArg(data.run_seed));
    return args.join(" ");
  }

  function init(data) {
    const $ = id => document.getElementById(id);
    const repo = path => data.repository_url + "/blob/main/" + path;
    const svgIcon = (name, cls = "sm") => `<svg class="icon ${cls}" aria-hidden="true"><use href="#icon-${name}"/></svg>`;
    const engineLabel = (engine, size = "sm") =>
      `<span class="engine-label engine-${engine}"><span class="engine-avatar ${size}"><img src="assets/${engine}.png" alt="" width="20" height="20"></span><span>${names[engine]}</span></span>`;
    const engineFullCell = entry =>
      `<div class="engine-cell engine-${entry.engine}"><span class="engine-avatar"><img src="assets/${entry.engine}.png" alt="" width="24" height="24"></span><div class="engine-meta"><div class="engine-title-row"><span class="engine-label">${names[entry.engine]}</span><span class="engine-arch">${escape(archTags[entry.engine] || "")}</span></div><span class="version">${escape(entry.version)}</span></div></div>`;
    const link = (path, label) => `<a href="${escape(repo(path))}" target="_blank" rel="noopener">${escape(label)} ↗</a>`;
    const table = (headers, rows, caption = "") => `<div class="table-wrap"><table>${caption ? `<caption class="sr-only">${escape(caption)}</caption>` : ""}<thead><tr>${headers.map(h => typeof h === "object" ? `<th scope="col" class="${h.cls || ""}">${h.html}</th>` : `<th scope="col">${h}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
    const cell = (text, cls = "") => `<td${cls ? ` class="${cls}"` : ""}>${text}</td>`;
    const row = cells => `<tr>${cells.join("")}</tr>`;
    const selectOptions = (id, values) => {
      $(id).insertAdjacentHTML("beforeend", values.map(v => `<option value="${escape(v)}">${escape(v)}</option>`).join(""));
    };

    const tasks = data.tasks;
    const taskMap = new Map(tasks.map(t => [t.task_id, t]));
    tasks.forEach(task => {
      const contract = data.contracts[task.contract];
      task.search_text = [task.task_id, task.summary, task.subset, task.layer, task.driver,
        ...task.tags, ...task.steps, ...task.checks, JSON.stringify(contract)].join(" ").toLowerCase();
    });

    let view = "full";
    let selectedTask = null;
    let taskTrigger = null;
    let page = 0;
    const pageSize = 40;
    let filtered = tasks;
    let toastTimer;

    document.querySelectorAll("[data-repo]").forEach(a => {
      a.href = repo(a.dataset.repo);
      a.target = "_blank";
      a.rel = "noopener";
    });

    let savedTheme = "auto";
    try { savedTheme = localStorage.getItem("lexbench-theme") || "auto"; } catch (_) { /* storage is optional */ }
    if (!["auto", "light", "dark"].includes(savedTheme)) savedTheme = "auto";
    const applyTheme = theme => {
      document.documentElement.dataset.theme = theme;
      $("theme").value = theme;
      const pretty = theme[0].toUpperCase() + theme.slice(1);
      if ($("mobile-theme-label")) $("mobile-theme-label").textContent = pretty;
      if ($("mobile-theme-cycle")) $("mobile-theme-cycle").setAttribute("aria-label", "Color theme: " + pretty + " (activate to cycle)");
      document.querySelectorAll("[data-theme-btn]").forEach(btn => {
        const active = btn.dataset.themeBtn === theme;
        btn.classList.toggle("active", active);
        btn.setAttribute("aria-pressed", String(active));
      });
      try { localStorage.setItem("lexbench-theme", theme); } catch (_) { /* file:// or restricted storage */ }
    };
    applyTheme(savedTheme);
    $("theme").addEventListener("change", event => applyTheme(event.target.value));
    document.querySelectorAll("[data-theme-btn]").forEach(btn => {
      btn.addEventListener("click", () => applyTheme(btn.dataset.themeBtn));
    });
    if ($("mobile-theme-cycle")) {
      const order = ["auto", "light", "dark"];
      $("mobile-theme-cycle").addEventListener("click", () => {
        const next = order[(order.indexOf(document.documentElement.dataset.theme || "auto") + 1) % order.length];
        applyTheme(next);
      });
    }

    function setHash(hash) {
      try { history.replaceState(null, "", "#" + hash); } catch (_) { /* sandboxed local preview */ }
    }
    function showTab(name, update = true) {
      if (!["overview", "capabilities", "corpus", "resources"].includes(name)) name = "overview";
      document.querySelectorAll("[data-tab]").forEach(button => {
        const active = button.dataset.tab === name;
        button.setAttribute("aria-selected", String(active));
        button.tabIndex = active ? 0 : -1;
        $("panel-" + button.dataset.tab).hidden = !active;
      });
      document.querySelectorAll("[data-mobile-tab]").forEach(button => {
        button.setAttribute("aria-pressed", String(button.dataset.mobileTab === name));
      });
      if (update) setHash(name);
    }
    document.querySelectorAll("[data-tab]").forEach(button => {
      button.addEventListener("click", () => showTab(button.dataset.tab));
      button.addEventListener("keydown", event => {
        const tabs = [...document.querySelectorAll("[data-tab]")];
        let index = tabs.indexOf(button);
        if (["ArrowRight", "ArrowDown"].includes(event.key)) index = (index + 1) % tabs.length;
        else if (["ArrowLeft", "ArrowUp"].includes(event.key)) index = (index + tabs.length - 1) % tabs.length;
        else if (event.key === "Home") index = 0;
        else if (event.key === "End") index = tabs.length - 1;
        else return;
        event.preventDefault();
        showTab(tabs[index].dataset.tab);
        tabs[index].focus();
      });
    });
    document.querySelectorAll("[data-mobile-tab]").forEach(button => {
      button.addEventListener("click", () => {
        showTab(button.dataset.mobileTab);
        const reduced = typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        window.scrollTo({top: 0, behavior: reduced ? "auto" : "smooth"});
      });
    });
    document.querySelectorAll("[data-jump-tab]").forEach(anchor => {
      anchor.addEventListener("click", event => {
        event.preventDefault();
        showTab(anchor.dataset.jumpTab);
      });
    });

    $("dataset-note").textContent = `Dataset ${data.bench.bench_version} · ${number(tasks.length)} tasks · Aug → Nov 2026`;
    $("bench-pill").textContent = "Dataset v" + data.bench.bench_version;
    $("summary-stats").innerHTML = [
      ["Task corpus", number(tasks.length), "L1 protocol & driver · L2 semantics", "file-check"],
      ["Subsets", data.subsets.length, "Manifest-defined task selections", "grid"],
      ["Pinned drivers", data.drivers.length, new Set(data.drivers.map(d => d.ecosystem)).size + " language ecosystems", "plug"],
      ["L2 capabilities", Object.keys(data.semantic.capabilities).length, data.semantic.semantic_capabilities + " carry scored semantic probes", "cpu"]
    ].map(([label, value, note, icon]) =>
      `<div class="stat"><div class="stat-top"><span class="stat-kicker">${label}</span><span class="stat-icon">${svgIcon(icon, "sm")}</span></div><strong>${value}</strong><span class="stat-note">${note}</span></div>`
    ).join("");

    function currentEngines() {
      return data.results.october_snapshot.engines.map(engine => engine.name === "Moli"
        ? {...engine, ...data.results.moli_refresh, engine: "moli", period: "Nov 2026"}
        : {...engine, engine: engine.name.toLowerCase(), period: "Oct 2026"});
    }

    function renderLeaderboard() {
      $("leaderboard").dataset.scope = view;
      document.querySelectorAll("[data-view]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.view === view)));
      if (view === "progress") {
        $("leaderboard-scope-banner").textContent = "Historical snapshots across v0.4.1 (August) and v0.4.2 (October / November). Dataset versions and engine pins changed between periods; November reran Moli only.";
        $("leaderboard").innerHTML = table(
          ["Engine", {html: "Aug 2026 · v0.4.1", cls: "numeric"}, {html: "Oct 2026 · v0.4.2", cls: "numeric"}, {html: "Nov 2026 · v0.4.2", cls: "numeric"}, {html: "Latest vs. Aug", cls: "numeric"}],
          engines.map(engine => {
            const august = data.august.engines.find(e => e.engine === engine);
            const october = data.results.october_snapshot.engines.find(e => e.name.toLowerCase() === engine);
            const latestPassed = engine === "moli" ? data.results.moli_refresh.passed : october.passed;
            const augPct = 100 * august.passed / august.tasks;
            const latestPct = 100 * latestPassed / data.results.tasks;
            const delta = latestPct - augPct;
            const sign = delta > 0.005 ? "+" : "";
            const deltaCls = delta > 0.05 ? "pos" : delta < -0.05 ? "neg" : "";
            const value = (passed, total) => `<span class="progress-rate">${percent(passed, total)}</span><span class="period-source">${number(passed)} / ${number(total)}</span>`;
            return row([
              cell(engineLabel(engine)),
              cell(value(august.passed, august.tasks), "numeric"),
              cell(value(october.passed, data.results.tasks), "numeric"),
              cell(engine === "moli" ? value(data.results.moli_refresh.passed, data.results.tasks) : "<span class=\"muted\">No rerun</span>", engine === "moli" ? "numeric best-value" : "numeric"),
              cell(`<span class="delta-pill ${deltaCls}">${sign}${delta.toFixed(2)} pp</span>`, "numeric")
            ]);
          }),
          "Historical compatibility progress across August, October, and November snapshots"
        );
        $("leaderboard-note").innerHTML = `Dataset versions and engine pins changed; these are historical snapshots. November reran Moli only. August Chrome includes a documented harness routing error. ${link("docs/reports/four-engine-report-20260812.md", "August report")} · ${link("docs/reports/benchmark-results-20261127.md", "November record")}`;
        return;
      }

      const comparable = view === "comparable";
      $("leaderboard-scope-banner").textContent = comparable
        ? "Latest available results on the 1,308-task 5-engine subset. Moli was rerun independently in Nov 2026 (score_eligible: false); other local engines retain Oct 2026 results; Kitesurf uses the Aug 2026 remote run."
        : "Latest available results across 1,928 checked-in L1+L2 tasks. Moli 1.1.28 was rerun independently in Nov 2026 (score_eligible: false); Chrome, Lightpanda, and Obscura retain Oct 2026 results.";
      const total = comparable ? data.results.comparable_subset.tasks : data.results.tasks;
      const entries = currentEngines();
      if (comparable) entries.push({...data.results.kitesurf, engine: "kitesurf", period: "Aug 2026 · remote"});
      const sorted = [...entries].sort((a, b) => (comparable ? b.comparable_passed - a.comparable_passed : b.passed - a.passed));
      const maxPassed = Math.max(...sorted.map(e => comparable ? e.comparable_passed : e.passed));
      let lastScore = -1, currentRank = 0;

      $("leaderboard").innerHTML = table(
        [{html: "#", cls: "rank-col"}, "Engine / runtime", {html: "Compatibility distribution", cls: "bar-cell"}, {html: "Passed / tasks", cls: "numeric"}, {html: "Pass^3 rate", cls: "numeric"}, "Snapshot"],
        sorted.map((entry, idx) => {
          const passed = comparable ? entry.comparable_passed : entry.passed;
          if (passed !== lastScore) {
            currentRank = idx + 1;
            lastScore = passed;
          }
          const isWinner = passed === maxPassed;
          return row([
            cell(`<span class="rank-badge${isWinner ? " top" : ""}">${currentRank}</span>`, "rank-col"),
            cell(engineFullCell(entry)),
            cell(`<div class="bar-track engine-${entry.engine}"><div class="bar" style="width:${100 * passed / total}%"></div></div>`, "bar-cell"),
            cell(`${number(passed)} / ${number(total)}`, "numeric"),
            cell(percent(passed, total), isWinner ? "numeric rate best-value" : "numeric rate"),
            cell(escape(entry.period), "muted")
          ]);
        }),
        "Cross-engine compatibility leaderboard"
      );
      const exclusions = comparable ? ` The ${number(total)}-task population excludes ${data.results.comparable_subset.excluded_subsets.map(escape).join(", ")}. Kitesurf has no local resource measurements.` : "";
      $("leaderboard-note").innerHTML = `Moli ${escape(data.results.moli_refresh.version)} uses realtime layout. Other local engines retain October results. Local task verdicts require k=${data.results.local_attempts_per_task}; the single-engine Moli run has score_eligible: false.${exclusions} ${link("docs/reports/benchmark-results-20261127.md", "Run record")}`;
    }
    document.querySelectorAll("[data-view]").forEach(b => b.addEventListener("click", () => { view = b.dataset.view; renderLeaderboard(); }));

    function renderScatter() {
      const august = $("scatter-period").value === "august";
      const points = august
        ? data.august.engines.map(entry => ({
            engine: entry.engine,
            rate: 100 * entry.passed / entry.tasks,
            memory: data.resources.by_engine[entry.engine].metrics.pss_peak_bytes.median / 1048576,
            eligible: true,
            source: `Aug 2026 · ${number(data.resources.intersection_attempts)} all-pass intersection attempts; resource_comparison_eligible: true.`
          }))
        : currentEngines().map(entry => ({
            engine: entry.engine,
            rate: 100 * entry.passed / data.results.tasks,
            memory: entry.engine === "moli" ? data.results.moli_resources.metrics.pss_peak_mib.median : entry.peak_pss_mib,
            hollow: entry.engine === "moli",
            eligible: false,
            source: entry.engine === "moli"
              ? `Nov 2026 · ${number(data.results.moli_resources.passing_attempts)} Moli-only passing attempts; resource_comparison_eligible: false.`
              : `Oct 2026 · ${number(data.results.october_snapshot.shared_resource_attempts)} shared passing attempts; resource_comparison_eligible: false.`
          }));

      $("scatter-scope-banner").className = "scope-banner" + (august ? "" : " indicative");
      $("scatter-scope-banner").textContent = august
        ? "A/B-eligible August comparison: median peak PSS comes from 1,045 shared all-pass intersection attempts (resource_comparison_eligible: true)."
        : "Indicative view only: October (shared attempts) and November (Moli-only single-engine run) use different populations and recorded host swap. Cross-engine efficiency ratios are unsupported.";

      const containerW = $("scatter").clientWidth ? $("scatter").clientWidth - 28 : window.innerWidth;
      const compact = containerW <= 540;
      const width = compact ? 420 : 880;
      const height = compact ? 300 : 336, left = compact ? 52 : 66, right = compact ? 28 : 42, top = 46, bottom = 50;
      const maxMemory = Math.ceil(Math.max(...points.map(p => p.memory)) / 100) * 100 + 40;
      const x = memory => left + memory / maxMemory * (width - left - right);
      const y = rate => height - bottom - rate / 100 * (height - top - bottom);

      let defs = "<defs>";
      points.forEach((point, idx) => {
        defs += `<clipPath id="scatter-clip-${idx}"><circle cx="${x(point.memory)}" cy="${y(point.rate)}" r="10"/></clipPath>`;
      });
      defs += "</defs>";

      let svg = `<svg viewBox="0 0 ${width} ${height}" role="group" aria-labelledby="scatter-title scatter-desc">${defs}<title id="scatter-title">Compatibility vs. peak memory</title><desc id="scatter-desc">${points.map(p => `${names[p.engine]}: ${p.rate.toFixed(2)} percent, ${p.memory.toFixed(2)} MiB.`).join(" ")} Focus or select an engine node for its source.</desc>`;
      for (let rate = 0; rate <= 100; rate += 25) {
        svg += `<line class="chart-grid" x1="${left}" y1="${y(rate)}" x2="${width - right}" y2="${y(rate)}"/><text class="chart-label" x="${left - 10}" y="${y(rate) + 4}" text-anchor="end">${rate}%</text>`;
      }
      const step = Math.round(maxMemory / 4);
      for (let memory = 0; memory <= maxMemory; memory += step) {
        svg += `<line class="chart-grid" x1="${x(memory)}" y1="${top}" x2="${x(memory)}" y2="${height - bottom}"/><text class="chart-label" x="${x(memory)}" y="${height - bottom + 21}" text-anchor="middle">${compact ? memory : memory + " MiB"}</text>`;
      }
      svg += `<line class="chart-axis" x1="${left}" y1="${height - bottom}" x2="${width - right}" y2="${height - bottom}"/>`;
      svg += `<line class="chart-axis" x1="${left}" y1="${top - 14}" x2="${left}" y2="${height - bottom}"/>`;
      svg += `<text class="chart-label" x="${left}" y="20">↑ Compatibility (Pass^3 %)</text><text class="chart-label" x="${width - right}" y="${height - 7}" text-anchor="end">${compact ? "Median peak PSS (MiB) →" : "Median peak process-tree PSS (MiB, lower is leaner) →"}</text>`;

      points.forEach((point, index) => {
        const cx = x(point.memory), cy = y(point.rate);
        const nearRight = point.memory > maxMemory * 0.7;
        const anchor = nearRight ? "end" : "start";
        const dx = nearRight ? -17 : 17;
        const dy = -2;
        svg += `<g class="scatter-node engine-${point.engine}" tabindex="0" role="button" data-point="${index}" aria-label="${names[point.engine]}, ${point.rate.toFixed(2)} percent compatibility, ${point.memory.toFixed(2)} MiB">
          <title>${names[point.engine]} · ${point.memory.toFixed(2)} MiB · ${point.rate.toFixed(2)}%</title>
          <circle class="scatter-halo" cx="${cx}" cy="${cy}" r="17"/>
          <circle class="scatter-ring${point.hollow ? " hollow" : ""}" cx="${cx}" cy="${cy}" r="12"/>
          <image href="assets/${point.engine}.png" x="${cx - 9}" y="${cy - 9}" width="18" height="18" clip-path="url(#scatter-clip-${index})"/>
          <text class="chart-engine" x="${cx + dx}" y="${cy + dy}" text-anchor="${anchor}">${names[point.engine]}</text>
          ${compact ? "" : `<text class="chart-sub" x="${cx + dx}" y="${cy + dy + 13}" text-anchor="${anchor}">${point.rate.toFixed(1)}% · ${number(point.memory, 1)} MiB</text>`}
        </g>`;
      });

      $("scatter").innerHTML = svg + "</svg>" + `<div class="chart-legend">${points.map(p => engineLabel(p.engine, "sm")).join("")}</div>`;

      const showPointDetail = p => {
        $("scatter-detail").innerHTML = `<span class="engine-avatar lg"><img src="assets/${p.engine}.png" alt="" width="28" height="28"></span>
          <div class="chart-detail-body">
            <div class="chart-detail-title">
              <span>${names[p.engine]}</span>
              <span class="pill accent">${percent(p.rate, 100)} compatibility</span>
              <span class="pill">${number(p.memory)} MiB peak PSS</span>
              <span class="pill ${p.eligible ? "eligible" : "indicative"}">${p.eligible ? "A/B eligible" : "Indicative"}</span>
            </div>
            <span class="muted">${escape(p.source)}</span>
          </div>`;
      };
      const defaultPoint = points.find(p => p.engine === "moli") || points[0];
      if (defaultPoint) showPointDetail(defaultPoint);

      $("scatter").querySelectorAll("[data-point]").forEach(node => {
        const describe = () => showPointDetail(points[Number(node.dataset.point)]);
        node.addEventListener("click", describe);
        node.addEventListener("focus", describe);
        node.addEventListener("keydown", event => {
          if (["Enter", " "].includes(event.key)) { event.preventDefault(); describe(); }
        });
      });

      $("scatter-note").innerHTML = august
        ? `Memory uses the strict August A/B-eligible intersection, while compatibility uses the full August suite. ${link("docs/reports/resource-card-20260812.md", "Resource card")}`
        : `The dashed-ring Moli badge uses November single-engine sampling; solid-ring badges use October shared attempts. Populations differ and host swap was recorded. These points are indicative; no cross-engine efficiency ratio is implied. Kitesurf has no memory data. ${link("docs/reports/benchmark-results-20261127.md", "Validity boundaries")}`;
    }
    $("scatter-period").addEventListener("change", renderScatter);
    window.addEventListener("resize", renderScatter);

    function heatClass(passed, total) {
      if (!total || !passed) return "heat-zero";
      const ratio = passed / total;
      if (ratio >= 0.95) return "heat-high";
      if (ratio >= 0.6) return "heat-mid";
      return "heat-low";
    }

    function renderMatrix() {
      const unit = $("matrix-unit").value;
      const entries = data.subsets.filter(s => !$("matrix-layer").value || s.layer === $("matrix-layer").value);
      const headers = [
        "Subset",
        "Layer",
        {html: "Tasks", cls: "numeric"},
        ...(unit === "attempts"
          ? [{html: "Pooled attempt pass / total", cls: "numeric"}]
          : engines.map(e => ({html: engineLabel(e, "sm"), cls: "numeric"})))
      ];
      $("subset-matrix").innerHTML = table(headers, entries.map(subset => {
        const scores = data.august.subsets[subset.subset_id];
        const attempt = data.august.attempt_subsets[subset.subset_id];
        return row([
          cell(`<button type="button" class="link-button subset-label" data-subset="${escape(subset.subset_id)}">${escape(subset.subset_id)}</button>`),
          cell(`<span class="layer-badge layer-${escape(subset.layer)}">${escape(subset.layer)}</span>`),
          cell(number(scores.tasks), "numeric"),
          ...(unit === "attempts"
            ? [cell(`<span class="heat-pill ${heatClass(attempt.pass, attempt.total)}">${number(attempt.pass)} / ${number(attempt.total)} · ${percent(attempt.pass, attempt.total)}</span>`, "numeric")]
            : engines.map(engine => {
                const p = scores.by_engine[engine];
                const label = unit === "rates" ? percent(p, scores.tasks) : `${p} / ${scores.tasks}`;
                return cell(`<span class="heat-pill ${heatClass(p, scores.tasks)}">${label}</span>`, "numeric");
              }))
        ]);
      }), "Per-subset task matrix across four local engines");
    }
    ["matrix-layer", "matrix-unit"].forEach(id => $(id).addEventListener("change", renderMatrix));

    selectOptions("ecosystem", [...new Set(data.drivers.map(d => d.ecosystem))].sort());
    function renderDrivers() {
      const drivers = data.drivers.filter(d => !$("ecosystem").value || d.ecosystem === $("ecosystem").value);
      $("driver-note").textContent = `${data.drivers.length} pinned drivers across ${new Set(data.drivers.map(d => d.ecosystem)).size} language ecosystems. Click any driver to inspect its tasks.`;
      $("driver-table").innerHTML = table(["Driver package", "Pinned version", "Ecosystem", "Protocol control path"], drivers.map(driver => {
        const subsets = data.subsets.filter(s => driverForSubset(s.subset_id)?.driver_id === driver.driver_id);
        const hopChain = `<div class="hop-chain">${driver.hops.map(hop => `<span class="hop-chip">${escape(hop.protocol)}</span>`).join('<span class="hop-arrow">→</span>')}</div>`;
        return row([
          cell(`<button type="button" class="link-button" data-driver-subsets="${escape(subsets.map(s => s.subset_id).join(","))}">${escape(driver.name)}</button>`),
          cell(`<code>${escape(driver.version)}</code>`),
          cell(`<span class="eco-badge eco-${escape(driver.ecosystem)}">${escape(driver.ecosystem)}</span>`),
          cell(`${hopChain}<details><summary>Recorded adapter path</summary><code>${escape(driver.control_path)}</code></details>`)
        ]);
      }), "Pinned automation driver bindings");
    }
    $("ecosystem").addEventListener("change", renderDrivers);
    function driverForSubset(subset) {
      const id = subset.split(".")[1].replace(/^agent_browser_(tool|scenarios)$/, "agent_browser");
      return data.drivers.find(d => d.driver_id === id);
    }

    const capabilityEntries = Object.entries(data.semantic.capabilities);
    selectOptions("category", [...new Set(capabilityEntries.map(([, c]) => c.category))].sort());
    selectOptions("capability-engine", engines);
    $("capability-engine").value = "moli";
    $("semantic-note").textContent = `${capabilityEntries.length} capabilities; ${data.semantic.semantic_capabilities} have scored probes. ${data.semantic.aggregation}`;
    const verdictName = {pass: "✓ All pass", partial: "◐ Partial", fail: "✕ No pass", unscored: "— Unscored"};

    function renderCapabilities() {
      const query = $("capability-search").value.trim().toLowerCase();
      const entries = capabilityEntries.filter(([id, cap]) => (!$("category").value || cap.category === $("category").value)
        && (!$("verdict").value || verdict(cap.by_engine[$("capability-engine").value]) === $("verdict").value)
        && [id, cap.title, cap.category, cap.observable, ...cap.semantic_probe_task_ids,
          ...cap.diagnostic_task_ids, ...cap.driver_cross_check_task_ids].join(" ").toLowerCase().includes(query));
      $("capability-count").textContent = `${entries.length} / ${capabilityEntries.length} capabilities`;
      const probes = (title, ids) => ids.length ? `<div class="probe-group">${title}<div class="probe-links">${ids.map(id => `<a href="#task=${encodeURIComponent(id)}" data-task="${escape(id)}">${escape(id)}</a>`).join("")}</div></div>` : "";
      $("capability-list").innerHTML = entries.map(([id, cap]) => `<article class="capability">
        <div class="capability-head">
          <p class="eyebrow">${escape(cap.category)} · ${escape(cap.observable)}</p>
        </div>
        <h3>${escape(cap.title)}</h3>
        <code>${escape(id)}</code>
        <div class="table-scroll">${table(["Engine", {html: "Pass / total", cls: "numeric"}, {html: "Verdict", cls: "numeric"}], engines.map(engine => {
          const result = cap.by_engine[engine], status = verdict(result);
          return row([
            cell(engineLabel(engine, "sm")),
            cell(result ? `${result.pass} / ${result.total}` : "—", "numeric"),
            cell(`<span class="verdict ${status}">${verdictName[status]}</span>`, "numeric")
          ]);
        }))}</div>
        ${probes("Scored semantic probes", cap.semantic_probe_task_ids)}
        ${probes("Driver cross-checks · excluded from denominator", cap.driver_cross_check_task_ids)}
        ${probes("Diagnostics · excluded from denominator", cap.diagnostic_task_ids)}
      </article>`).join("") || "<p class=\"empty-state\">No capabilities match these filters.</p>";
    }
    ["category", "capability-engine", "verdict"].forEach(id => $(id).addEventListener("change", renderCapabilities));
    $("capability-search").addEventListener("input", renderCapabilities);
    $("failure-tables").innerHTML = [
      ["Failure classes", data.august.failure_classes],
      ["Failure origins", data.august.failure_origins]
    ].map(([title, counts]) => `<div><h3>${title}</h3><div class="table-scroll">${table(["Attribution", {html: "Rows", cls: "numeric"}], Object.entries(counts).map(([key, count]) => row([cell(`<code>${escape(key)}</code>`), cell(number(count), "numeric")])))}</div></div>`).join("");

    selectOptions("task-subset", data.subsets.map(s => s.subset_id));
    selectOptions("task-driver", [...new Set(tasks.map(t => t.driver))].sort());
    function renderTasks(reset = false) {
      if (reset) page = 0;
      filtered = searchTasks(tasks, {
        query: $("task-search").value,
        layer: $("task-layer").value,
        subset: $("task-subset").value,
        driver: $("task-driver").value
      });
      const pages = Math.max(1, Math.ceil(filtered.length / pageSize));
      page = Math.min(page, pages - 1);
      $("task-count").textContent = `${number(filtered.length)} / ${number(tasks.length)} tasks`;
      $("task-table").innerHTML = filtered.length ? table(["Task / summary", "Layer", "Subset / driver"], filtered.slice(page * pageSize, (page + 1) * pageSize).map(task => {
        const tagPreview = task.tags.slice(0, 3).map(t => `<span>${escape(t)}</span>`).join("");
        return row([
          cell(`<button type="button" class="link-button task-id" data-task="${escape(task.task_id)}">${escape(task.task_id)}</button><p class="task-summary">${escape(task.summary)}</p>${tagPreview ? `<div class="row-tags">${tagPreview}</div>` : ""}`),
          cell(`<span class="layer-badge layer-${escape(task.layer)}">${escape(task.layer)}</span>`),
          cell(`<button type="button" class="link-button subset-label" data-subset="${escape(task.subset)}">${escape(task.subset)}</button><p class="task-summary">${escape(task.driver)}</p>`)
        ]);
      }), "Filtered benchmark task corpus") : "<p class=\"empty-state\">No tasks match these filters. Reset the filters to browse the corpus.</p>";
      $("page-label").textContent = `Page ${page + 1} of ${pages}`;
      $("previous-page").disabled = page === 0;
      $("next-page").disabled = page >= pages - 1;
      renderCommand();
    }
    ["task-layer", "task-subset", "task-driver"].forEach(id => $(id).addEventListener("change", () => renderTasks(true)));
    $("task-search").addEventListener("input", () => renderTasks(true));
    function clearFilters() { ["task-search", "task-layer", "task-subset", "task-driver"].forEach(id => { $(id).value = ""; }); }
    $("clear-filters").addEventListener("click", () => { clearFilters(); renderTasks(true); });
    $("previous-page").addEventListener("click", () => { page--; renderTasks(); });
    $("next-page").addEventListener("click", () => { page++; renderTasks(); });

    function selection(scope = $("command-scope").value) {
      return {
        scope,
        engine: $("command-engine").value,
        layout: $("command-layout").value,
        task: selectedTask,
        subset: $("task-subset").value
      };
    }
    function renderCommand() {
      $("run-command").textContent = command(data, selection());
      $("command-layout").disabled = !["moli", "all"].includes($("command-engine").value);
      $("command-note").textContent = `Local engines only. Single-engine runs verify the environment and have score_eligible: false. Commands use the manifest default k=${data.bench.default_k_runs}; published functional counts use k=${data.results.local_attempts_per_task}. Moli layout changes the measurement; published November results use realtime.`;
      if (selectedTask) $("detail-command").textContent = command(data, selection("task"));
    }
    ["command-scope", "command-engine", "command-layout"].forEach(id => $(id).addEventListener("change", renderCommand));

    function openTask(id, update = true, trigger = null) {
      const task = taskMap.get(id);
      if (!task) { $("copy-status").textContent = "Task not found: " + id; return; }
      selectedTask = task;
      taskTrigger = trigger;
      const inCorpus = !$("panel-corpus").hidden;
      showTab("corpus", false);
      if (!inCorpus && !trigger) {
        clearFilters();
        $("task-search").value = id;
        renderTasks(true);
      }
      $("command-scope").value = "task";
      const contract = data.contracts[task.contract];
      const driver = driverForSubset(task.subset);
      $("detail-subset").textContent = task.layer + " · " + task.subset;
      $("detail-title").textContent = task.task_id;
      $("detail-summary").textContent = task.summary;
      $("detail-tags").innerHTML = task.tags.map(tag => `<span>${escape(tag)}</span>`).join("");
      $("detail-source").href = repo(taskPath(data, task));
      $("detail-source").target = "_blank";
      $("detail-source").rel = "noopener";
      $("detail-contract").textContent = JSON.stringify({driver: task.driver, protocol: driver?.protocol || "cdp", ...contract}, null, 2);
      $("detail-preview").innerHTML = `<p>Steps: ${task.steps.length} previewed / ${task.preview_counts[0]} recorded entries</p><ol>${task.steps.map(step => `<li>${escape(step)}</li>`).join("") || "<li>See the linked driver script in the full task contract.</li>"}</ol><p>Checks: ${task.checks.length} previewed / ${task.preview_counts[1]} declared</p><ul>${task.checks.map(check => `<li>${escape(check)}</li>`).join("")}</ul><p>Descriptions and previews are compact; full source defines every assertion and timeout.</p>`;
      $("detail-verify").textContent = `sha256sum -c <<'EOF'\n${task.sha256}  ${taskPath(data, task)}\nEOF`;
      renderCommand();
      if (!$("task-detail").open) $("task-detail").showModal();
      $("close-detail").focus();
      if (update) setHash("task=" + encodeURIComponent(id));
    }
    $("close-detail").addEventListener("click", () => $("task-detail").close());
    $("task-detail").addEventListener("close", () => {
      setHash("corpus");
      if (taskTrigger && document.contains(taskTrigger)) taskTrigger.focus();
      taskTrigger = null;
    });
    $("task-detail").addEventListener("click", event => {
      if (event.target === $("task-detail") && event.clientX < $("task-detail").getBoundingClientRect().left) $("task-detail").close();
    });

    document.addEventListener("click", event => {
      const taskLink = event.target.closest("[data-task]");
      if (taskLink) { event.preventDefault(); openTask(taskLink.dataset.task, true, taskLink); return; }
      const subset = event.target.closest("[data-subset]");
      if (subset) {
        clearFilters();
        $("task-subset").value = subset.dataset.subset;
        $("command-scope").value = "subset";
        showTab("corpus");
        renderTasks(true);
        $("task-search").focus();
        return;
      }
      const driverLink = event.target.closest("[data-driver-subsets]");
      if (driverLink) {
        const subsets = driverLink.dataset.driverSubsets.split(",");
        const kinds = [...new Set(tasks.filter(task => subsets.includes(task.subset)).map(task => task.driver))];
        clearFilters();
        if (kinds.length === 1) $("task-driver").value = kinds[0];
        else $("task-search").value = "agent_browser";
        showTab("corpus");
        renderTasks(true);
        $("task-search").focus();
      }
    });

    function resourceTable(entries) {
      const maxPss = Math.max(...entries.map(e => e.pss || 1));
      const maxCpu = Math.max(...entries.map(e => e.cpu || 1));
      return `<div class="table-scroll">${table(
        ["Engine", {html: "Peak PSS median / P95 · MiB", cls: "numeric"}, {html: "CPU median / P95 · ms", cls: "numeric"}, {html: "Attempts", cls: "numeric"}],
        entries.map(e => row([
          cell(engineLabel(e.engine)),
          cell(`<div class="metric-bar-wrap engine-${e.engine}"><span><strong>${number(e.pss)}</strong>${e.pss95 == null ? " <span class=\"muted\">/ —</span>" : ` <span class="muted">/ ${number(e.pss95)}</span>`}</span><div class="metric-mini-track"><div class="metric-mini-fill" style="width:${Math.max(4, 100 * e.pss / maxPss)}%"></div></div></div>`, "numeric"),
          cell(`<div class="metric-bar-wrap engine-${e.engine}"><span><strong>${number(e.cpu)}</strong>${e.cpu95 == null ? " <span class=\"muted\">/ —</span>" : ` <span class="muted">/ ${number(e.cpu95)}</span>`}</span><div class="metric-mini-track"><div class="metric-mini-fill" style="width:${Math.max(4, 100 * e.cpu / maxCpu)}%"></div></div></div>`, "numeric"),
          cell(number(e.attempts), "numeric")
        ]))
      )}</div>`;
    }

    function renderResources() {
      const resources = data.resources, november = data.results.moli_resources, october = data.results.october_snapshot;
      const calibrated = engines.map(engine => {
        const m = resources.by_engine[engine].metrics;
        return {
          engine,
          pss: m.pss_peak_bytes.median / 1048576,
          pss95: m.pss_peak_bytes.p95 / 1048576,
          cpu: m.cpu_total_ms.median,
          cpu95: m.cpu_total_ms.p95,
          attempts: resources.intersection_attempts
        };
      });
      const coldRows = engines.map(engine => {
        const cold = resources.cold_start[engine];
        return row([
          cell(engineLabel(engine, "sm")),
          cell(number(cold.samples), "numeric"),
          cell(number(cold.metrics.ready_ms.median), "numeric"),
          cell(number(cold.metrics.launch_cpu_ms.median), "numeric"),
          cell(number(cold.metrics.launch_peak_pss_bytes.median / 1048576), "numeric")
        ]);
      });
      const observer = resources.observer_effect;
      const observerText = `${number(observer.matched_attempts)} paired attempts; ${observer.status_mismatches} status mismatches. Median task-duration change ${number(observer.median_duration_delta_pct)}%; collection-wall change ${number(observer.median_collection_wall_delta_pct)}%; threshold ${observer.max_observer_effect_pct}%. Host polluted: ${resources.host_quality.polluted}.`;
      const badge = eligible => `<span class="pill ${eligible ? "eligible" : "indicative"}">${svgIcon(eligible ? "shield" : "alert", "xs")}<span>resource_comparison_eligible: ${eligible}</span></span>`;

      $("resource-cards").innerHTML = `<article class="card">
        <div class="card-heading"><div><p class="eyebrow">A/B Observer-Calibrated Intersection</p><h2>August · Strict Four-Engine Intersection</h2><p>${escape(resources.run_id)} · warm engine scope · v0.4.1</p></div>${badge(resources.resource_comparison_eligible)}</div>
        ${resourceTable(calibrated)}
        <p class="footnote">Same task_id + attempt, passing on every selected engine. ${number(resources.intersection_attempts)} intersection attempts; A/B profiler calibration passed. ${escape(observerText)}</p>
        <details><summary>Cold starts · separate diagnostics</summary><div class="table-scroll">${table(["Engine", {html: "Samples", cls: "numeric"}, {html: "Ready median · ms", cls: "numeric"}, {html: "CPU median · ms", cls: "numeric"}, {html: "Peak PSS median · MiB", cls: "numeric"}], coldRows)}</div><p class="footnote">Unequal sample counts; excluded from warm aggregation.</p></details>
        <details><summary>Observer effect and measurement quality</summary><pre class="contract">${escape(JSON.stringify({observer_effect: observer, host_quality: resources.host_quality, quality_flags_by_engine: resources.quality_flags_by_engine}, null, 2))}</pre></details>
        <p class="footnote">${link("docs/reports/resource-card-20260812.md", "Resource card")} · ${link("docs/resource-cost.md", "A/B comparison contract")}</p>
      </article>
      <article class="card">
        <div class="card-heading"><div><p class="eyebrow">Shared Passing Attempts</p><h2>October · Four-Engine Snapshot</h2><p>v${escape(data.results.dataset_version)} · ${number(october.resource_tasks)} tasks · shared passing attempts</p></div>${badge(october.resource_comparison_eligible)}</div>
        ${resourceTable(october.engines.map(e => ({engine: e.name.toLowerCase(), pss: e.peak_pss_mib, cpu: e.cpu_ms, attempts: october.shared_resource_attempts})))}
        <p class="notice">${svgIcon("alert", "sm")}<span>Indicative measurements. Host swap was recorded; Obscura Fetch outcomes changed between calibration rounds. The checked-in snapshot contains medians only, so P95 is shown as unavailable. ${link("docs/reports/benchmark-results-20261127.md#october-resource-snapshot", "October record")}</span></p>
      </article>
      <article class="card">
        <div class="card-heading"><div><p class="eyebrow">Single-Engine Realtime Telemetry</p><h2>November · Moli ${escape(data.results.moli_refresh.version)} Realtime</h2><p>${number(november.tasks)} tasks · k=${november.attempts_per_task} · ${november.sample_interval_ms} ms sampling</p></div>${badge(november.resource_comparison_eligible)}</div>
        ${resourceTable([{engine: "moli", pss: november.metrics.pss_peak_mib.median, pss95: november.metrics.pss_peak_mib.p95, cpu: november.metrics.cpu_total_ms.median, cpu95: november.metrics.cpu_total_ms.p95, attempts: november.passing_attempts}])}
        <p class="notice">${svgIcon("alert", "sm")}<span>${november.ineligibility_reasons.map(escape).join("; ")}. A passing observer-effect check alone does not make a resource comparison eligible.</span></p>
        <p class="footnote">${number(november.observer_effect.matched_attempts)} paired attempts; ${november.observer_effect.status_mismatches} status mismatches; duration delta ${number(november.observer_effect.median_duration_delta_pct)}%; collection-wall delta ${number(november.observer_effect.median_collection_wall_delta_pct)}% (threshold ${november.observer_effect.max_observer_effect_pct}%). Host flags: ${escape(november.host_flags.engine.join(", "))}. ${number(november.baseline_end_only_attempts)} attempts have PSS samples only at start and end.</p>
        <details><summary>Cold start &amp; other recorded metrics</summary><p class="footnote">${november.cold_start.samples} cold starts · median ready ${november.cold_start.median_ready_ms} ms · launch CPU ${november.cold_start.median_launch_cpu_ms} ms · launch peak PSS ${november.cold_start.median_launch_peak_pss_mib} MiB.</p><pre class="contract">${escape(JSON.stringify({metrics: november.metrics, measurement_backends: november.measurement_backends, baseline_status_counts: november.baseline_status_counts, profiled_status_counts: november.profiled_status_counts}, null, 2))}</pre></details>
        <p class="footnote">Moli-only passing attempts differ from the October intersection. ${link("docs/reports/benchmark-results-20261127.md#moli-resource-sample", "Sampling and reproduction record")}</p>
      </article>`;

      $("source-table").innerHTML = table(["Repository input", "SHA-256"], data.sources.map(source => row([cell(link(source.path, source.path)), cell(escape(source.sha256), "hash")])));
      $("verify-sources").textContent = "sha256sum -c <<'EOF'\n" + data.sources.map(source => `${source.sha256}  ${source.path}`).join("\n") + "\nEOF";
      const hashes = [
        ...Object.entries(data.results.moli_refresh).filter(([key]) => key.endsWith("sha256")).map(([key, hash]) => ["functional / " + key, hash]),
        ...Object.entries(november).filter(([key]) => key.endsWith("sha256")).map(([key, hash]) => ["resource / " + key, hash])
      ];
      $("november-hashes").innerHTML = `<div class="table-scroll">${table(["Recorded artifact", "SHA-256"], hashes.map(([key, hash]) => row([cell(`<code>${escape(key)}</code>`), cell(escape(hash), "hash")])))}</div><p class="footnote">These are recorded source fingerprints. November raw runs are not included in this site or in the August archives. ${link("docs/reports/benchmark-results-20261127.md", "Run record")}</p>`;
      $("release-table").innerHTML = table(["Release asset", "SHA-256"], Object.entries(data.release_assets).map(([name, hash]) => row([
        cell(`<a href="${escape(data.repository_url)}/releases/download/evidence-20260812/${escape(name)}">${escape(name)} ↗</a>`),
        cell(hash, "hash")
      ])));
      $("verify-releases").textContent = "sha256sum -c <<'EOF'\n" + Object.entries(data.release_assets).map(([name, hash]) => `${hash}  ${name}`).join("\n") + "\nEOF";
      $("corpus-digest").textContent = "Corpus SHA-256: " + data.corpus_sha256 + ". " + data.corpus_digest_recipe + " Task drawers include individual file checksums. Site outputs can be checked with sha256sum -c SHA256SUMS inside the output directory.";
    }

    document.addEventListener("click", async event => {
      const button = event.target.closest("[data-copy]");
      if (!button) return;
      const content = $(button.dataset.copy).textContent;
      let copied = false;
      try {
        if (navigator.clipboard?.writeText) { await navigator.clipboard.writeText(content); copied = true; }
      } catch (_) { /* use the offline fallback */ }
      if (!copied) {
        const input = document.createElement("textarea");
        input.value = content;
        input.style.position = "fixed";
        input.style.opacity = "0";
        ($("task-detail").open ? $("task-detail") : document.body).appendChild(input);
        input.select();
        try { copied = document.execCommand("copy"); } catch (_) { /* manual selection remains available */ }
        input.remove();
        button.focus();
      }
      if (copied) {
        const original = button.innerHTML;
        button.innerHTML = `${svgIcon("check", "xs")}<span>Copied!</span>`;
        setTimeout(() => { button.innerHTML = original; }, 1800);
      }
      $("copy-status").textContent = copied ? "Copied to clipboard." : "Clipboard unavailable. Select and copy the command text.";
      clearTimeout(toastTimer);
      toastTimer = setTimeout(() => { $("copy-status").textContent = ""; }, 3200);
    });

    function readHash() {
      const hash = location.hash.slice(1);
      if (hash === "main") return;
      if (hash.startsWith("task=")) {
        try { openTask(decodeURIComponent(hash.slice(5)), false); } catch (_) { showTab("corpus", false); }
      } else {
        if ($("task-detail").open) $("task-detail").close();
        showTab(hash, false);
      }
    }
    window.addEventListener("hashchange", readHash);
    renderLeaderboard();
    renderScatter();
    renderMatrix();
    renderDrivers();
    renderCapabilities();
    renderTasks();
    renderResources();
    readHash();
  }

  return {init, searchTasks, command, taskPath, verdict, percent, escape};
})();

if (typeof module !== "undefined" && module.exports) module.exports = Explorer;
if (typeof document !== "undefined") {
  try { Explorer.init(JSON.parse(document.getElementById("explorer-data").textContent)); }
  catch (error) {
    const message = document.getElementById("load-error");
    message.hidden = false;
    message.textContent = "Unable to load the explorer: " + error.message;
    console.error(error);
  }
}
