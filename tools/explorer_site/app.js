/* All benchmark evidence is embedded at build time by build_explorer_site.py.
   Zero external network requests, CDNs, or runtime fetches are used. */
"use strict";

const Explorer = (() => {
  const engines = ["chrome", "moli", "lightpanda", "obscura"];
  const names = {
    chrome: "Chrome",
    moli: "Moli",
    lightpanda: "Lightpanda",
    obscura: "Obscura",
    kitesurf: "Kitesurf"
  };
  const archTags = {
    chrome: "Chromium · Reference",
    moli: "Rust · Realtime Layout",
    lightpanda: "Zig / V8 · Native",
    obscura: "Custom · Local",
    kitesurf: "Cloudflare · Remote"
  };

  const escape = value => String(value ?? "").replace(/[&<>"']/g, c => (
    {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]
  ));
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
    const svgIcon = (name, cls = "xs") => `<svg class="icon ${cls}" aria-hidden="true"><use href="#icon-${name}"/></svg>`;
    const engineInline = engine =>
      `<span class="engine-inline engine-${engine}"><img src="assets/${engine}.png" alt="" width="16" height="16"><span>${names[engine]}</span></span>`;
    const runtimeHead = entry =>
      `<div class="runtime-row-head"><span class="engine-avatar"><img src="assets/${entry.engine}.png" alt="" width="22" height="22"></span><div class="runtime-meta"><strong>${names[entry.engine]}</strong><span class="runtime-sub">${escape(entry.version)} · ${escape(archTags[entry.engine] || "")}</span></div></div>`;
    const link = (path, label) => `<a class="text-link" href="${escape(repo(path))}" target="_blank" rel="noopener">${escape(label)} ↗</a>`;
    const reportTable = (headers, rows, caption = "") =>
      `<table class="report-table">${caption ? `<caption class="sr-only">${escape(caption)}</caption>` : ""}<thead><tr>${headers.map(h => typeof h === "object" ? `<th scope="col" class="${h.cls || ""}">${h.html}</th>` : `<th scope="col">${h}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table>`;
    const cell = (text, cls = "") => `<td${cls ? ` class="${cls}"` : ""}>${text}</td>`;
    const row = (cells, cls = "") => `<tr${cls ? ` class="${cls}"` : ""}>${cells.join("")}</tr>`;
    const selectOptions = (id, values, formatter = v => v) => {
      $(id).insertAdjacentHTML("beforeend", values.map(v => `<option value="${escape(v)}">${escape(formatter(v))}</option>`).join(""));
    };

    const tasks = data.tasks;
    const taskMap = new Map(tasks.map(t => [t.task_id, t]));
    tasks.forEach(task => {
      const contract = data.contracts[task.contract];
      task.search_text = [task.task_id, task.summary, task.subset, task.layer, task.driver,
        ...task.tags, ...task.steps, ...task.checks, JSON.stringify(contract)].join(" ").toLowerCase();
    });

    /* Interactive report state */
    let view = "full";
    let sortKey = "primary";
    let byRuntimeColor = false;
    const visibleBars = {primary: true, secondary: true, august: true};
    const visibleScatterEngines = new Set(engines);
    let showPareto = true;
    let selectedScatterEngine = "moli";
    let subsetMode = "heatmap";

    let selectedTask = null;
    let taskTrigger = null;
    let page = 0;
    const pageSize = 40;
    let filtered = tasks;
    let toastTimer;

    /* Bind repository links */
    document.querySelectorAll("[data-repo]").forEach(a => {
      a.href = repo(a.dataset.repo);
      a.target = "_blank";
      a.rel = "noopener";
    });

    /* Theme switcher */
    let savedTheme = "auto";
    try { savedTheme = localStorage.getItem("lexbench-theme") || "auto"; } catch (_) { /* optional */ }
    if (!["auto", "light", "dark"].includes(savedTheme)) savedTheme = "auto";
    const applyTheme = theme => {
      document.documentElement.dataset.theme = theme;
      $("theme").value = theme;
      document.querySelectorAll("[data-theme-btn]").forEach(btn => {
        const active = btn.dataset.themeBtn === theme;
        btn.classList.toggle("active", active);
        btn.setAttribute("aria-pressed", String(active));
      });
      try { localStorage.setItem("lexbench-theme", theme); } catch (_) { /* restricted */ }
    };
    applyTheme(savedTheme);
    $("theme").addEventListener("change", event => applyTheme(event.target.value));
    document.querySelectorAll("[data-theme-btn]").forEach(btn => {
      btn.addEventListener("click", () => applyTheme(btn.dataset.themeBtn));
    });

    /* Hero metadata & blueprint stage switcher */
    $("dataset-note").textContent = `DATASET V${data.bench.bench_version} · ${number(tasks.length)} TASKS · AUG–NOV 2026`;
    $("bench-pill").textContent = "Dataset v" + data.bench.bench_version + " · k = " + data.results.local_attempts_per_task + " (Pass^3)";
    $("prose-task-count").textContent = number(tasks.length);
    $("plate-meta").textContent = `${number(tasks.length)} L1+L2 · ${data.drivers.length} DRIVERS · ${Object.keys(data.semantic.capabilities).length} CAPS`;

    function currentEngines() {
      return data.results.october_snapshot.engines.map(engine => engine.name === "Moli"
        ? {...engine, ...data.results.moli_refresh, engine: "moli", period: "Nov 2026"}
        : {...engine, engine: engine.name.toLowerCase(), period: "Oct 2026"});
    }

    function renderPlateSnapshot() {
      const entries = currentEngines().sort((a, b) => b.passed - a.passed);
      const chromePss = data.resources.by_engine.chrome.metrics.pss_peak_bytes.median / 1048576;
      const moliPss = data.resources.by_engine.moli.metrics.pss_peak_bytes.median / 1048576;
      $("plate-snapshot-body").innerHTML = entries.map(entry => {
        const pct = 100 * entry.passed / data.results.tasks;
        return `<div class="bp-snap-row">
          <span class="bp-snap-name"><img src="assets/${entry.engine}.png" alt="" width="16" height="16">${names[entry.engine]}</span>
          <div class="bp-snap-track"><div class="bp-snap-fill" style="width:${pct.toFixed(2)}%"></div></div>
          <span style="text-align:right">${pct.toFixed(1)}%</span>
        </div>`;
      }).join("") + `<div class="bp-snap-meta">
        <span>Latest full-suite Pass^3 (${number(data.results.tasks)} tasks)</span>
        <span>Aug A/B PSS: Moli ${number(moliPss, 0)} MiB vs Chrome ${number(chromePss, 0)} MiB (${(chromePss / moliPss).toFixed(1)}×)</span>
      </div>`;
    }
    renderPlateSnapshot();

    document.querySelectorAll("[data-plate-btn]").forEach(btn => {
      btn.addEventListener("click", () => {
        const mode = btn.dataset.plateBtn;
        document.querySelectorAll("[data-plate-btn]").forEach(b => b.setAttribute("aria-pressed", String(b === btn)));
        $("plate-view-stack").hidden = mode !== "stack";
        $("plate-view-snapshot").hidden = mode !== "snapshot";
      });
    });

    /* 01 Overview specification strip */
    $("summary-stats").innerHTML = [
      ["Task corpus", number(tasks.length), "1,740 L1 protocol/driver · 188 L2 semantics"],
      ["Manifest subsets", String(data.subsets.length), "Pinned task globs & timeout budgets"],
      ["Driver stacks", String(data.drivers.length), new Set(data.drivers.map(d => d.ecosystem)).size + " language ecosystems (Node, Python, Go, Rust, Ruby)"],
      ["L2 capabilities", String(Object.keys(data.semantic.capabilities).length), data.semantic.semantic_capabilities + " carry server-scored semantic probes"]
    ].map(([kicker, val, note]) =>
      `<div class="spec-cell"><span class="spec-kicker">${escape(kicker)}</span><strong class="spec-value">${escape(val)}</strong><span class="spec-note">${escape(note)}</span></div>`
    ).join("");

    /* Sticky TOC scroll-spy & mobile collapsible menu */
    const tocList = $("contents-list");
    const tocToggle = $("contents-toggle");
    const tocLinks = [...tocList.querySelectorAll("a[data-toc]")];
    const tocTargets = tocLinks.map(a => $(a.dataset.toc)).filter(Boolean);

    function setActiveToc(id) {
      let activeLink = tocLinks.find(a => a.dataset.toc === id) || tocLinks[0];
      tocLinks.forEach(a => {
        if (a === activeLink) a.setAttribute("aria-current", "true");
        else a.removeAttribute("aria-current");
      });
      const sec = $(activeLink.dataset.toc);
      const label = sec?.dataset.sectionLabel || activeLink.textContent.trim();
      $("current-section-label").textContent = label;
      tocList.style.setProperty("--progress-top", activeLink.offsetTop + "px");
      tocList.style.setProperty("--progress", activeLink.offsetHeight + "px");
    }

    let spyTicking = false;
    function updateScrollSpy() {
      spyTicking = false;
      const threshold = 130;
      let currentId = tocTargets[0]?.id || "overview";
      for (const el of tocTargets) {
        if (el.getBoundingClientRect().top <= threshold) currentId = el.id;
      }
      setActiveToc(currentId);
    }
    window.addEventListener("scroll", () => {
      if (!spyTicking) {
        spyTicking = true;
        window.requestAnimationFrame(updateScrollSpy);
      }
    }, {passive: true});

    tocToggle.addEventListener("click", () => {
      const open = tocToggle.getAttribute("aria-expanded") === "true";
      tocToggle.setAttribute("aria-expanded", String(!open));
    });
    tocLinks.forEach(a => {
      a.addEventListener("click", () => {
        tocToggle.setAttribute("aria-expanded", "false");
        setActiveToc(a.dataset.toc);
      });
    });
    document.addEventListener("keydown", event => {
      if (event.key === "Escape" && tocToggle.getAttribute("aria-expanded") === "true") {
        tocToggle.setAttribute("aria-expanded", "false");
        tocToggle.focus();
      }
    });

    /* ======================================================================
       02A · PARETO MEMORY VS. COMPATIBILITY PLOT (#efficiency)
       ====================================================================== */
    function renderEffLegend() {
      $("eff-legend").innerHTML = engines.map(engine => {
        const on = visibleScatterEngines.has(engine);
        return `<button type="button" class="chip" data-eff-engine="${engine}" aria-pressed="${on}">
          <img src="assets/${engine}.png" alt="" width="15" height="15">
          <span>${names[engine]}</span>
        </button>`;
      }).join("");
      $("eff-legend").querySelectorAll("[data-eff-engine]").forEach(btn => {
        btn.addEventListener("click", () => {
          const eng = btn.dataset.effEngine;
          if (visibleScatterEngines.has(eng)) {
            if (visibleScatterEngines.size <= 1) return;
            visibleScatterEngines.delete(eng);
          } else {
            visibleScatterEngines.add(eng);
          }
          renderEffLegend();
          renderScatter();
        });
      });
    }
    renderEffLegend();

    $("eff-frontier-toggle").addEventListener("click", () => {
      showPareto = !showPareto;
      $("eff-frontier-toggle").setAttribute("aria-pressed", String(showPareto));
      renderScatter();
    });

    function setScatterPeriod(val) {
      $("scatter-period").value = val;
      document.querySelectorAll("[data-period-btn]").forEach(b => {
        b.setAttribute("aria-pressed", String(b.dataset.periodBtn === val));
      });
      renderScatter();
    }
    document.querySelectorAll("[data-period-btn]").forEach(btn => {
      btn.addEventListener("click", () => setScatterPeriod(btn.dataset.periodBtn));
    });
    $("scatter-period").addEventListener("change", event => setScatterPeriod(event.target.value));

    function computePareto(pts) {
      const sorted = [...pts].sort((a, b) => a.memory - b.memory || b.rate - a.rate);
      const frontier = [];
      let bestRate = -Infinity;
      for (const p of sorted) {
        if (p.rate > bestRate + 1e-6) {
          frontier.push(p);
          bestRate = p.rate;
        }
      }
      return frontier;
    }

    function renderScatter() {
      const august = $("scatter-period").value === "august";
      const allPoints = august
        ? data.august.engines.map(entry => ({
            engine: entry.engine,
            rate: 100 * entry.passed / entry.tasks,
            passed: entry.passed,
            total: entry.tasks,
            memory: data.resources.by_engine[entry.engine].metrics.pss_peak_bytes.median / 1048576,
            cpu: data.resources.by_engine[entry.engine].metrics.cpu_total_ms.median,
            hollow: false,
            eligible: true,
            source: `Aug 2026 · ${number(data.resources.intersection_attempts)} shared all-pass intersection attempts; resource_comparison_eligible: true.`
          }))
        : currentEngines().map(entry => ({
            engine: entry.engine,
            rate: 100 * entry.passed / data.results.tasks,
            passed: entry.passed,
            total: data.results.tasks,
            memory: entry.engine === "moli" ? data.results.moli_resources.metrics.pss_peak_mib.median : entry.peak_pss_mib,
            cpu: entry.engine === "moli" ? data.results.moli_resources.metrics.cpu_total_ms.median : entry.cpu_ms,
            hollow: entry.engine === "moli",
            eligible: false,
            source: entry.engine === "moli"
              ? `Nov 2026 · ${number(data.results.moli_resources.passing_attempts)} Moli-only passing attempts; resource_comparison_eligible: false.`
              : `Oct 2026 · ${number(data.results.october_snapshot.shared_resource_attempts)} shared passing attempts; resource_comparison_eligible: false.`
          }));

      const points = allPoints.filter(p => visibleScatterEngines.has(p.engine));
      if (!points.some(p => p.engine === selectedScatterEngine) && points.length) {
        selectedScatterEngine = points[0].engine;
      }

      $("scatter-scope-banner").className = "scope-banner" + (august ? "" : " indicative");
      $("scatter-scope-banner").textContent = august
        ? "A/B-eligible August comparison: median peak PSS comes from 1,045 shared all-pass intersection attempts (resource_comparison_eligible: true)."
        : "Indicative view only: October (shared attempts) and November (Moli-only single-engine run) use different attempt populations and recorded host swap. Cross-engine efficiency ratios are unsupported.";

      const containerW = $("scatter").clientWidth || window.innerWidth;
      const compact = containerW <= 540;
      const width = compact ? 440 : 820;
      const height = compact ? 290 : 340;
      const left = compact ? 46 : 56;
      const right = compact ? 24 : 36;
      const top = 30;
      const bottom = 48;
      const maxMemory = Math.max(200, Math.ceil(Math.max(...points.map(p => p.memory)) / 100) * 100 + 50);
      const x = memory => left + memory / maxMemory * (width - left - right);
      const y = rate => height - bottom - rate / 100 * (height - top - bottom);

      let defs = "<defs>";
      points.forEach((point, idx) => {
        defs += `<clipPath id="scatter-clip-${idx}"><circle cx="${x(point.memory)}" cy="${y(point.rate)}" r="9.5"/></clipPath>`;
      });
      defs += "</defs>";

      let svg = `<svg viewBox="0 0 ${width} ${height}" role="group" aria-labelledby="scatter-title scatter-desc">${defs}<title id="scatter-title">Compatibility vs. peak memory</title><desc id="scatter-desc">${points.map(p => `${names[p.engine]}: ${p.rate.toFixed(2)} percent, ${p.memory.toFixed(2)} MiB.`).join(" ")}</desc>`;

      for (let rate = 0; rate <= 100; rate += 25) {
        svg += `<line class="chart-grid" x1="${left}" y1="${y(rate)}" x2="${width - right}" y2="${y(rate)}"/>`;
        svg += `<text class="chart-label" x="${left - 9}" y="${y(rate) + 4}" text-anchor="end">${rate}%</text>`;
      }

      const step = Math.round(maxMemory / 4);
      for (let memory = 0; memory <= maxMemory; memory += step) {
        svg += `<text class="chart-label" x="${x(memory)}" y="${height - bottom + 19}" text-anchor="middle">${memory} MiB</text>`;
      }
      svg += `<line class="chart-axis" x1="${left}" y1="${height - bottom}" x2="${width - right}" y2="${height - bottom}"/>`;
      svg += `<text class="chart-axis-title" x="${(left + width - right) / 2}" y="${height - 6}" text-anchor="middle">Median per-attempt peak process-tree PSS (MiB, lower is leaner)</text>`;

      if (showPareto && points.length >= 2) {
        const frontier = computePareto(points);
        if (frontier.length >= 2) {
          const polyPts = frontier.map(p => `${x(p.memory).toFixed(1)},${y(p.rate).toFixed(1)}`).join(" ");
          svg += `<polyline class="eff-frontier" points="${polyPts}"/>`;
        }
      }

      svg += `<path id="eff-guide-path" class="eff-guide" d=""/>`;

      /* Smart label offsets to guarantee zero overlap (e.g. Moli & Chrome both at 100%) */
      points.forEach((point, index) => {
        const cx = x(point.memory), cy = y(point.rate);
        const nearRight = point.memory > maxMemory * 0.68;
        let anchor = nearRight ? "end" : "start";
        let dx = nearRight ? -16 : 16;
        let dy = -3;
        if (point.engine === "chrome") { dy = 25; dx = 0; anchor = "end"; }
        if (!august && point.engine === "moli") { dy = 26; dx = 0; anchor = "middle"; }
        if (!august && point.engine === "lightpanda") { dy = -4; dx = 16; anchor = "start"; }
        if (august && point.engine === "moli") { dy = -4; dx = 16; anchor = "start"; }
        if (august && point.engine === "lightpanda") { dy = -13; dx = 16; anchor = "start"; }
        if (august && point.engine === "obscura") { dy = 14; dx = 16; anchor = "start"; }

        const selectedCls = point.engine === selectedScatterEngine ? " is-selected" : "";
        svg += `<g class="scatter-node engine-${point.engine}${selectedCls}" tabindex="0" role="button" data-point="${index}" aria-label="${names[point.engine]}, ${point.rate.toFixed(2)} percent compatibility, ${point.memory.toFixed(2)} MiB peak PSS">
          <circle class="scatter-halo" cx="${cx}" cy="${cy}" r="18"/>
          <circle class="scatter-ring${point.hollow ? " hollow" : ""}" cx="${cx}" cy="${cy}" r="12"/>
          <image href="assets/${point.engine}.png" x="${cx - 9}" y="${cy - 9}" width="18" height="18" clip-path="url(#scatter-clip-${index})"/>
          <text class="chart-engine" x="${cx + dx}" y="${cy + dy}" text-anchor="${anchor}">${names[point.engine]}${point.hollow ? "*" : ""}</text>
          ${compact ? "" : `<text class="chart-sub" x="${cx + dx}" y="${cy + dy + 12}" text-anchor="${anchor}">${point.rate.toFixed(1)}% · ${number(point.memory, 0)} MiB</text>`}
        </g>`;
      });

      $("scatter").innerHTML = svg + "</svg>";
      const tooltip = $("eff-tooltip");
      const guide = $("eff-guide-path");

      const showPointDetail = (p, showFloating = false) => {
        selectedScatterEngine = p.engine;
        $("scatter").querySelectorAll(".scatter-node").forEach((n, idx) => {
          n.classList.toggle("is-selected", points[idx]?.engine === p.engine);
        });
        const cx = x(p.memory), cy = y(p.rate);
        if (guide) {
          guide.setAttribute("d", `M ${cx.toFixed(1)} ${cy.toFixed(1)} V ${height - bottom} M ${left} ${cy.toFixed(1)} H ${cx.toFixed(1)}`);
        }
        $("scatter-detail").innerHTML = `<span class="engine-avatar lg"><img src="assets/${p.engine}.png" alt="" width="24" height="24"></span>
          <div class="chart-detail-body">
            <div class="chart-detail-title">
              <span>${names[p.engine]}</span>
              <span class="mono-tag">${percent(p.passed, p.total)} (${number(p.passed)} / ${number(p.total)})</span>
              <span class="mono-tag">${number(p.memory, 1)} MiB peak PSS</span>
              <span class="mono-tag ${p.eligible ? "eligible" : "indicative"}">${p.eligible ? "A/B eligible" : "Indicative"}</span>
            </div>
            <span class="caption" style="margin:0">${escape(p.source)}</span>
          </div>`;

        if (showFloating && !compact) {
          tooltip.innerHTML = `<strong><img src="assets/${p.engine}.png" alt="" width="15" height="15">${names[p.engine]}</strong>
            <dl>
              <dt>Pass^3 compatibility</dt><dd>${p.rate.toFixed(2)}%</dd>
              <dt>Tasks passed</dt><dd>${number(p.passed)} / ${number(p.total)}</dd>
              <dt>Median peak PSS</dt><dd>${number(p.memory, 1)} MiB</dd>
              <dt>Median CPU time</dt><dd>${number(p.cpu, 1)} ms</dd>
            </dl>`;
          tooltip.hidden = false;
          const plotW = $("scatter").clientWidth || width;
          const px = cx / width * plotW;
          const py = cy / height * ($("scatter").clientHeight || height);
          const placeLeft = cx > width * 0.58;
          tooltip.style.left = placeLeft ? Math.max(8, px - 236) + "px" : Math.min(plotW - 224, px + 18) + "px";
          tooltip.style.top = Math.max(6, py - 26) + "px";
        } else {
          tooltip.hidden = true;
        }
      };

      const activePoint = points.find(p => p.engine === selectedScatterEngine) || points[0];
      if (activePoint) showPointDetail(activePoint, false);

      $("scatter").querySelectorAll("[data-point]").forEach(node => {
        const pt = points[Number(node.dataset.point)];
        node.addEventListener("mouseenter", () => showPointDetail(pt, true));
        node.addEventListener("mouseleave", () => { tooltip.hidden = true; });
        node.addEventListener("click", () => showPointDetail(pt, false));
        node.addEventListener("focus", () => showPointDetail(pt, true));
        node.addEventListener("blur", () => { tooltip.hidden = true; });
        node.addEventListener("keydown", event => {
          if (["Enter", " "].includes(event.key)) {
            event.preventDefault();
            showPointDetail(pt, true);
          }
        });
      });

      $("scatter-note").innerHTML = august
        ? `Fig. 1 · Strict August A/B-eligible memory frontier (1,045 shared all-pass attempts) vs. full-suite compatibility (1,928 tasks). Dashed line traces the observed compatibility–memory Pareto frontier. ${link("docs/reports/resource-card-20260812.md", "Resource card")}`
        : `Fig. 1 · Indicative latest points: Moli* (dashed ring) uses November single-engine realtime sampling; Chrome, Lightpanda, and Obscura use October shared attempts. Populations differ and host swap was recorded; no cross-engine efficiency ratio is implied. ${link("docs/reports/benchmark-results-20261127.md", "Validity boundaries")}`;
    }
    window.addEventListener("resize", () => { renderScatter(); updateScrollSpy(); });

    /* ======================================================================
       02B · MULTI-BAR COMPATIBILITY SCORE TABLE (#leaderboard-section)
       ====================================================================== */
    function renderLeaderboard() {
      document.querySelectorAll("[data-view]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.view === view)));
      const isProgress = view === "progress";
      $("bar-show-group").hidden = isProgress;
      $("bar-color-group").hidden = isProgress;

      if (isProgress) {
        $("leaderboard-scope-banner").className = "scope-banner indicative";
        $("leaderboard-scope-banner").textContent = "Historical snapshots across v0.4.1 (August) and v0.4.2 (October / November). Dataset versions and engine pins changed between periods; November reran Moli only.";
        $("leaderboard").innerHTML = reportTable(
          ["Runtime", {html: "Aug 2026 · v0.4.1", cls: "numeric"}, {html: "Oct 2026 · v0.4.2", cls: "numeric"}, {html: "Nov 2026 · v0.4.2", cls: "numeric"}, {html: "Latest vs. Aug", cls: "numeric"}],
          engines.map(engine => {
            const august = data.august.engines.find(e => e.engine === engine);
            const october = data.results.october_snapshot.engines.find(e => e.name.toLowerCase() === engine);
            const latestPassed = engine === "moli" ? data.results.moli_refresh.passed : october.passed;
            const augPct = 100 * august.passed / august.tasks;
            const latestPct = 100 * latestPassed / data.results.tasks;
            const delta = latestPct - augPct;
            const sign = delta > 0.005 ? "+" : "";
            const fmt = (p, t) => `<strong>${percent(p, t)}</strong><span class="num-sub">${number(p)} / ${number(t)}</span>`;
            return row([
              cell(engineInline(engine)),
              cell(fmt(august.passed, august.tasks), "numeric"),
              cell(fmt(october.passed, data.results.tasks), "numeric"),
              cell(engine === "moli" ? fmt(data.results.moli_refresh.passed, data.results.tasks) : "<span class=\"num-sub\">No rerun</span>", "numeric"),
              cell(`<span class="delta-tag${delta > 0.05 ? " pos" : ""}">${sign}${delta.toFixed(2)} pp</span>`, "numeric")
            ]);
          }),
          "Historical compatibility progress across August, October, and November snapshots"
        );
        $("leaderboard-note").innerHTML = `Fig. 2 · Historical compatibility progression. Dataset versions and driver pins changed across v0.4.1 and v0.4.2; November reran Moli 1.1.28 independently. ${link("docs/reports/four-engine-report-20260812.md", "August report")} · ${link("docs/reports/benchmark-results-20261127.md", "November record")}`;
        return;
      }

      const comparable = view === "comparable";
      $("leaderboard-scope-banner").className = "scope-banner";
      $("leaderboard-scope-banner").textContent = comparable
        ? "Latest available results on the 1,308-task 5-engine comparable subset. Moli 1.1.28 was rerun independently in Nov 2026 (score_eligible: false); other local engines retain Oct 2026 results; Kitesurf uses the Aug 2026 remote lane."
        : "Latest available results across all 1,928 checked-in L1+L2 tasks. Moli 1.1.28 was rerun independently in Nov 2026 (score_eligible: false); Chrome, Lightpanda, and Obscura retain Oct 2026 results.";

      /* Update SHOW chip labels to match active scope */
      const primaryBtn = document.querySelector('[data-bar-toggle="primary"]');
      const secondaryBtn = document.querySelector('[data-bar-toggle="secondary"]');
      primaryBtn.textContent = comparable ? "Comparable (1,308)" : "Full Suite (1,928)";
      secondaryBtn.textContent = comparable ? "Full Suite (1,928)" : "Comparable (1,308)";

      const augByEngine = Object.fromEntries(data.august.engines.map(e => [e.engine, e]));
      const rawEntries = currentEngines().map(e => {
        const aug = augByEngine[e.engine];
        return {
          ...e,
          primaryRate: comparable ? 100 * e.comparable_passed / data.results.comparable_subset.tasks : 100 * e.passed / data.results.tasks,
          primaryPassed: comparable ? e.comparable_passed : e.passed,
          primaryTotal: comparable ? data.results.comparable_subset.tasks : data.results.tasks,
          secondaryRate: comparable ? 100 * e.passed / data.results.tasks : 100 * e.comparable_passed / data.results.comparable_subset.tasks,
          secondaryPassed: comparable ? e.passed : e.comparable_passed,
          secondaryTotal: comparable ? data.results.tasks : data.results.comparable_subset.tasks,
          augustRate: aug ? 100 * aug.passed / aug.tasks : null,
          augustPassed: aug ? aug.passed : null,
          augustTotal: aug ? aug.tasks : null
        };
      });

      if (comparable) {
        const ks = data.results.kitesurf;
        rawEntries.push({
          engine: "kitesurf",
          name: "Kitesurf",
          version: ks.version,
          period: "Aug 2026 · remote",
          primaryRate: 100 * ks.comparable_passed / data.results.comparable_subset.tasks,
          primaryPassed: ks.comparable_passed,
          primaryTotal: data.results.comparable_subset.tasks,
          secondaryRate: null,
          augustRate: null
        });
      }

      const metricValue = e => {
        if (sortKey === "secondary") return e.secondaryRate ?? -1;
        if (sortKey === "august") return e.augustRate ?? -1;
        return e.primaryRate;
      };
      const sorted = [...rawEntries].sort((a, b) => metricValue(b) - metricValue(a));

      const sortTh = (key, label, extraCls = "") => {
        const active = sortKey === key;
        return `<th scope="col" class="num-col${active ? " ranked" : ""}${extraCls ? " " + extraCls : ""}" aria-sort="${active ? "descending" : "none"}"><button type="button" data-sort-col="${key}">${label}${active ? " ↓" : ""}</button></th>`;
      };

      const rowsHtml = sorted.map(entry => {
        const tracks = [];
        if (visibleBars.primary) {
          tracks.push(`<div class="track primary" title="${escape(primaryBtn.textContent)}: ${entry.primaryRate.toFixed(2)}%"><span class="fill" style="width:${entry.primaryRate.toFixed(2)}%"></span></div>`);
        }
        if (visibleBars.secondary && entry.secondaryRate != null) {
          tracks.push(`<div class="track secondary" title="${escape(secondaryBtn.textContent)}: ${entry.secondaryRate.toFixed(2)}%"><span class="fill" style="width:${entry.secondaryRate.toFixed(2)}%"></span></div>`);
        }
        if (visibleBars.august && entry.augustRate != null) {
          tracks.push(`<div class="track baseline" title="Aug 2026 v0.4.1: ${entry.augustRate.toFixed(2)}%"><span class="fill" style="width:${entry.augustRate.toFixed(2)}%"></span></div>`);
        }
        return `<tr class="engine-${entry.engine}">
          <th scope="row">${runtimeHead(entry)}</th>
          <td class="bar-col"><div class="bars">${tracks.join("")}</div></td>
          <td class="num-col${sortKey === "primary" ? " ranked" : ""}">${entry.primaryRate.toFixed(2)}%<span class="num-sub">${number(entry.primaryPassed)} / ${number(entry.primaryTotal)}</span></td>
          <td class="num-col hide-sm${sortKey === "secondary" ? " ranked" : ""}">${entry.secondaryRate != null ? `${entry.secondaryRate.toFixed(2)}%<span class="num-sub">${number(entry.secondaryPassed)} / ${number(entry.secondaryTotal)}</span>` : "—"}</td>
          <td class="num-col hide-sm${sortKey === "august" ? " ranked" : ""}">${entry.augustRate != null ? `${entry.augustRate.toFixed(2)}%<span class="num-sub">${escape(entry.period)}</span>` : `<span class="num-sub">${escape(entry.period)}</span>`}</td>
        </tr>`;
      }).join("");

      $("leaderboard").innerHTML = `<table class="score-table${byRuntimeColor ? " by-runtime" : ""}">
        <caption class="sr-only">Cross-runtime compatibility score table</caption>
        <thead>
          <tr>
            <th scope="col">Runtime</th>
            <th scope="col" class="bar-col"><div class="ticks" aria-hidden="true"><span>0</span><span>25</span><span>50</span><span>75</span><span>100%</span></div></th>
            ${sortTh("primary", comparable ? "Comparable" : "Full Suite")}
            ${sortTh("secondary", comparable ? "Full Suite" : "Comparable", "hide-sm")}
            ${sortTh("august", "Aug v0.4.1", "hide-sm")}
          </tr>
        </thead>
        <tbody>${rowsHtml}</tbody>
      </table>`;

      $("leaderboard").querySelectorAll("[data-sort-col]").forEach(btn => {
        btn.addEventListener("click", () => {
          sortKey = btn.dataset.sortCol;
          renderLeaderboard();
        });
      });

      const exclusions = comparable
        ? ` The ${number(data.results.comparable_subset.tasks)}-task comparable population excludes ${data.results.comparable_subset.excluded_subsets.map(escape).join(", ")}. Kitesurf has no local resource telemetry.`
        : "";
      $("leaderboard-note").innerHTML = `Fig. 2 · Pass^3 compatibility rates out of 100% (k = ${data.results.local_attempts_per_task} independent attempts per task). Moli ${escape(data.results.moli_refresh.version)} uses realtime layout (score_eligible: false single-engine refresh); other local runtimes retain October v0.4.2 results.${exclusions} ${link("docs/reports/benchmark-results-20261127.md", "Run record")}`;
    }

    document.querySelectorAll("[data-view]").forEach(b => {
      b.addEventListener("click", () => {
        view = b.dataset.view;
        sortKey = "primary";
        renderLeaderboard();
      });
    });

    document.querySelectorAll("[data-bar-toggle]").forEach(btn => {
      btn.addEventListener("click", () => {
        const key = btn.dataset.barToggle;
        const activeCount = Object.values(visibleBars).filter(Boolean).length;
        if (visibleBars[key] && activeCount <= 1) return;
        visibleBars[key] = !visibleBars[key];
        btn.setAttribute("aria-pressed", String(visibleBars[key]));
        renderLeaderboard();
      });
    });

    $("color-toggle").addEventListener("click", () => {
      byRuntimeColor = !byRuntimeColor;
      $("color-toggle").setAttribute("aria-pressed", String(byRuntimeColor));
      renderLeaderboard();
    });

    /* ======================================================================
       03A · SUBSET HEATMAP, 6-AXIS SPIDER RADAR & TABLE (#subsets)
       ====================================================================== */
    selectOptions("spider-first", engines, e => names[e]);
    selectOptions("spider-second", engines, e => names[e]);
    $("spider-first").value = "moli";
    $("spider-second").value = "lightpanda";

    function heatRank(passed, total) {
      if (!total || !passed) return 6;
      if (passed === total) return 1;
      const ratio = passed / total;
      if (ratio >= 0.95) return 2;
      if (ratio >= 0.80) return 3;
      if (ratio >= 0.60) return 4;
      return 5;
    }

    function computeSpiderAxes() {
      const subsetRate = (subsetIds, engine) => {
        let p = 0, t = 0;
        for (const sid of subsetIds) {
          const s = data.august.subsets[sid];
          if (s) { p += s.by_engine[engine] || 0; t += s.tasks; }
        }
        return t ? 100 * p / t : 0;
      };
      const capGroupRate = (cats, engine) => {
        let p = 0, t = 0;
        for (const cap of Object.values(data.semantic.capabilities)) {
          if (cats.includes(cap.category)) {
            const res = cap.by_engine[engine];
            if (res && res.total) { p += res.pass; t += res.total; }
          }
        }
        return t ? 100 * p / t : 0;
      };

      const defs = [
        {label: "Raw CDP", full: "Raw CDP protocol (l1.raw_cdp · 375 tasks)", fn: e => subsetRate(["l1.raw_cdp"], e)},
        {label: "Node / MCP", full: "Node & MCP stacks (Playwright, Puppeteer, Stagehand, DevTools MCP, CRI, agent-browser)", fn: e => subsetRate(["l1.playwright", "l1.puppeteer", "l1.stagehand", "l1.chrome_devtools_mcp", "l1.chrome_remote_interface", "l1.agent_browser_tool", "l1.agent_browser_scenarios"], e)},
        {label: "Python", full: "Python stacks (Selenium, cdp-use, Pydoll)", fn: e => subsetRate(["l1.selenium", "l1.cdp_use", "l1.pydoll"], e)},
        {label: "Go/Rust/Ruby", full: "Systems stacks (chromedp, Rod, chromiumoxide, Ferrum)", fn: e => subsetRate(["l1.chromedp", "l1.rod", "l1.chromiumoxide", "l1.ferrum"], e)},
        {label: "CSS & DOM", full: "L2 CSS, DOM, HTML & Components probes", fn: e => capGroupRate(["css", "dom", "html", "components", "animations", "view_transitions", "observer"], e)},
        {label: "Storage & Web", full: "L2 Storage, URL, Crypto, Intl & Workflow probes", fn: e => capGroupRate(["storage", "url", "crypto", "workflow", "encoding", "intl", "clipboard", "media"], e)}
      ];

      return defs.map(d => {
        const byEngine = Object.fromEntries(engines.map(e => [e, d.fn(e)]));
        const mean = engines.reduce((acc, e) => acc + byEngine[e], 0) / engines.length;
        return {label: d.label, full: d.full, byEngine, mean};
      });
    }

    function renderSpider() {
      const engA = $("spider-first").value;
      const engB = $("spider-second").value;
      const axes = computeSpiderAxes();
      const cx = 212, cy = 176, R = 108;
      const angle = i => -Math.PI / 2 + (i * 2 * Math.PI) / axes.length;
      const pt = (i, val, clamp = true) => {
        const v = clamp ? Math.max(0, Math.min(100, val)) : val;
        const r = (v / 100) * R;
        return [cx + r * Math.cos(angle(i)), cy + r * Math.sin(angle(i))];
      };
      const poly = getter => axes.map((a, i) => pt(i, getter(a)).map(n => n.toFixed(1)).join(",")).join(" ");

      let svg = `<svg viewBox="0 0 424 356" role="img" aria-label="Six-axis capability comparison between ${names[engA]} and ${names[engB]}">`;
      for (const ring of [25, 50, 75, 100]) {
        svg += `<polygon points="${poly(() => ring)}" fill="none" stroke="var(--plot-grid)" stroke-width="1"/>`;
        if (ring < 100) svg += `<text x="${cx + 4}" y="${(cy - (ring / 100) * R + 3).toFixed(1)}" class="chart-label" style="font-size:9.5px">${ring}%</text>`;
      }
      axes.forEach((a, i) => {
        const [ex, ey] = pt(i, 100);
        const [lx, ly] = pt(i, 118, false);
        const cos = Math.cos(angle(i));
        const sin = Math.sin(angle(i));
        const anchor = Math.abs(cos) < 0.2 ? "middle" : cos > 0 ? "start" : "end";
        const yOff = sin < -0.7 ? -4 : sin > 0.7 ? 10 : 4;
        svg += `<line x1="${cx}" y1="${cy}" x2="${ex.toFixed(1)}" y2="${ey.toFixed(1)}" stroke="var(--plot-grid)" stroke-width="1"/>`;
        svg += `<text x="${lx.toFixed(1)}" y="${(ly + yOff).toFixed(1)}" text-anchor="${anchor}" fill="var(--ink)" style="font:500 11.5px var(--font-body)">${escape(a.label)}</text>`;
      });

      /* 4-engine mean reference */
      svg += `<polygon points="${poly(a => a.mean)}" fill="none" stroke="var(--muted)" stroke-width="1.2"/>`;
      /* Second runtime (dashed ink) */
      svg += `<polygon points="${poly(a => a.byEngine[engB])}" fill="none" stroke="var(--ink)" stroke-width="1.9" stroke-dasharray="5 4"/>`;
      axes.forEach((a, i) => {
        const [px, py] = pt(i, a.byEngine[engB]);
        svg += `<rect x="${(px - 3).toFixed(1)}" y="${(py - 3).toFixed(1)}" width="6" height="6" fill="var(--ink)"/>`;
      });
      /* First runtime (Lexmount accent fill + solid stroke) */
      svg += `<polygon points="${poly(a => a.byEngine[engA])}" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="2.2"/>`;
      axes.forEach((a, i) => {
        const [px, py] = pt(i, a.byEngine[engA]);
        svg += `<circle cx="${px.toFixed(1)}" cy="${py.toFixed(1)}" r="3.8" fill="var(--accent)"/>`;
      });
      svg += "</svg>";

      const tableHtml = reportTable(
        ["Dimension", {html: `<span class="spider-th-a">${names[engA]}</span>`, cls: "numeric"}, {html: `<span class="spider-th-b">${names[engB]}</span>`, cls: "numeric"}, {html: "4-eng avg", cls: "numeric"}],
        axes.map(a => row([
          cell(escape(a.full)),
          cell(`${a.byEngine[engA].toFixed(1)}%`, "numeric"),
          cell(`${a.byEngine[engB].toFixed(1)}%`, "numeric"),
          cell(`${a.mean.toFixed(1)}%`, "numeric")
        ])),
        "Six-axis August v0.4.1 capability breakdown"
      );

      $("subset-spider").innerHTML = `<div class="spider-legend">
        <span><i class="spider-line-a"></i>${names[engA]}</span>
        <span><i class="spider-line-b"></i>${names[engB]}</span>
        <span><i class="spider-line-mean"></i>Four-engine mean</span>
      </div>
      <div class="spider-wrap">
        <div class="spider-svg-box">${svg}</div>
        <div class="scroll-table" style="margin-top:0">${tableHtml}</div>
      </div>`;
    }

    function renderMatrix() {
      const isSpider = subsetMode === "spider";
      const isHeatmap = subsetMode === "heatmap";
      $("subset-spider").hidden = !isSpider;
      $("subset-matrix").hidden = isSpider;
      $("matrix-controls").hidden = isSpider;
      $("spider-controls").hidden = !isSpider;
      $("subset-heat-legend").hidden = !isHeatmap;

      if (isSpider) {
        renderSpider();
        return;
      }

      const unit = $("matrix-unit").value;
      const entries = data.subsets.filter(s => !$("matrix-layer").value || s.layer === $("matrix-layer").value);

      if (isHeatmap) {
        const cols = unit === "attempts"
          ? `<th scope="col">Pooled attempt pass rate</th>`
          : engines.map(e => `<th scope="col">${engineInline(e)}</th>`).join("");
        const rowsHtml = entries.map(subset => {
          const scores = data.august.subsets[subset.subset_id];
          const attempt = data.august.attempt_subsets[subset.subset_id];
          const cells = unit === "attempts"
            ? `<td class="heat-cell" data-rank="${heatRank(attempt.pass, attempt.total)}">${percent(attempt.pass, attempt.total)} (${number(attempt.pass)}/${number(attempt.total)})</td>`
            : engines.map(engine => {
                const p = scores.by_engine[engine];
                const rank = heatRank(p, scores.tasks);
                const label = unit === "rates" ? percent(p, scores.tasks) : `${p} / ${scores.tasks}`;
                return `<td class="heat-cell" data-rank="${rank}" title="${names[engine]} · ${subset.subset_id}: ${p} / ${scores.tasks} (${percent(p, scores.tasks)})">${label}</td>`;
              }).join("");
          return `<tr>
            <th scope="row"><button type="button" class="link-button" data-subset="${escape(subset.subset_id)}">${escape(subset.subset_id)}</button></th>
            <td class="meta-col">${escape(subset.layer)}</td>
            <td class="meta-col">${number(scores.tasks)}</td>
            ${cells}
          </tr>`;
        }).join("");

        $("subset-matrix").innerHTML = `<div class="heat-scroll"><table>
          <caption class="sr-only">Per-subset task heatmap across four local engines</caption>
          <thead><tr><th scope="col">Subset</th><th scope="col" class="meta-col">Layer</th><th scope="col" class="meta-col">Tasks</th>${cols}</tr></thead>
          <tbody>${rowsHtml}</tbody>
        </table></div>`;
        return;
      }

      /* Table mode */
      const headers = [
        "Subset",
        "Layer",
        {html: "Tasks", cls: "numeric"},
        ...(unit === "attempts"
          ? [{html: "Pooled attempt pass / total", cls: "numeric"}]
          : engines.map(e => ({html: engineInline(e), cls: "numeric"})))
      ];
      $("subset-matrix").innerHTML = `<div class="scroll-table">${reportTable(headers, entries.map(subset => {
        const scores = data.august.subsets[subset.subset_id];
        const attempt = data.august.attempt_subsets[subset.subset_id];
        return row([
          cell(`<button type="button" class="link-button" data-subset="${escape(subset.subset_id)}">${escape(subset.subset_id)}</button>`),
          cell(`<span class="layer-tag layer-${escape(subset.layer)}">${escape(subset.layer)}</span>`),
          cell(number(scores.tasks), "numeric"),
          ...(unit === "attempts"
            ? [cell(`${number(attempt.pass)} / ${number(attempt.total)} (${percent(attempt.pass, attempt.total)})`, "numeric")]
            : engines.map(engine => {
                const p = scores.by_engine[engine];
                return cell(unit === "rates" ? percent(p, scores.tasks) : `${p} / ${scores.tasks}`, "numeric");
              }))
        ]);
      }), "Per-subset task matrix across four local engines")}</div>`;
    }

    document.querySelectorAll("[data-subset-mode]").forEach(btn => {
      btn.addEventListener("click", () => {
        subsetMode = btn.dataset.subsetMode;
        document.querySelectorAll("[data-subset-mode]").forEach(b => b.setAttribute("aria-pressed", String(b === btn)));
        renderMatrix();
      });
    });
    ["matrix-layer", "matrix-unit", "spider-first", "spider-second"].forEach(id => $(id).addEventListener("change", renderMatrix));

    /* ======================================================================
       03B · PINNED DRIVERS (#drivers) & 03C · L2 SEMANTICS (#semantics)
       ====================================================================== */
    function driverForSubset(subset) {
      const id = subset.split(".")[1].replace(/^agent_browser_(tool|scenarios)$/, "agent_browser");
      return data.drivers.find(d => d.driver_id === id);
    }

    selectOptions("ecosystem", [...new Set(data.drivers.map(d => d.ecosystem))].sort());
    function renderDrivers() {
      const drivers = data.drivers.filter(d => !$("ecosystem").value || d.ecosystem === $("ecosystem").value);
      $("driver-note").textContent = `${data.drivers.length} pinned drivers across ${new Set(data.drivers.map(d => d.ecosystem)).size} language ecosystems. Select any driver package to filter its tasks.`;
      $("driver-table").innerHTML = reportTable(["Driver package", "Pinned version", "Ecosystem", "Protocol control path"], drivers.map(driver => {
        const subsets = data.subsets.filter(s => driverForSubset(s.subset_id)?.driver_id === driver.driver_id);
        const hopChain = `<div class="hop-chain">${driver.hops.map(hop => `<span class="hop-chip">${escape(hop.protocol)}</span>`).join('<span class="hop-arrow">→</span>')}</div>`;
        return row([
          cell(`<button type="button" class="link-button" data-driver-subsets="${escape(subsets.map(s => s.subset_id).join(","))}">${escape(driver.name)}</button>`),
          cell(`<code>${escape(driver.version)}</code>`),
          cell(`<span class="eco-tag">${escape(driver.ecosystem)}</span>`),
          cell(`${hopChain}<details class="report-details" style="margin-top:6px;padding-top:6px"><summary style="font-size:12px">Recorded adapter path</summary><code style="display:inline-block;margin-top:4px">${escape(driver.control_path)}</code></details>`)
        ]);
      }), "Pinned automation driver bindings");
    }
    $("ecosystem").addEventListener("change", renderDrivers);

    const capabilityEntries = Object.entries(data.semantic.capabilities);
    selectOptions("category", [...new Set(capabilityEntries.map(([, c]) => c.category))].sort());
    selectOptions("capability-engine", engines, e => names[e]);
    $("capability-engine").value = "moli";
    $("semantic-note").textContent = `${capabilityEntries.length} capabilities; ${data.semantic.semantic_capabilities} carry scored semantic probes. ${data.semantic.aggregation}`;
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
        <span class="eyebrow" style="color:var(--accent)">${escape(cap.category)} · ${escape(cap.observable)}</span>
        <h4>${escape(cap.title)}</h4>
        <span class="capability-id">${escape(id)}</span>
        ${reportTable(["Runtime", {html: "Pass / total", cls: "numeric"}, {html: "Verdict", cls: "numeric"}], engines.map(engine => {
          const result = cap.by_engine[engine], status = verdict(result);
          return row([
            cell(engineInline(engine)),
            cell(result ? `${result.pass} / ${result.total}` : "—", "numeric"),
            cell(`<span class="verdict ${status}">${verdictName[status]}</span>`, "numeric")
          ]);
        }))}
        ${probes("SCORED SEMANTIC PROBES", cap.semantic_probe_task_ids)}
        ${probes("DRIVER CROSS-CHECKS · EXCLUDED FROM DENOMINATOR", cap.driver_cross_check_task_ids)}
        ${probes("DIAGNOSTICS · EXCLUDED FROM DENOMINATOR", cap.diagnostic_task_ids)}
      </article>`).join("") || "<p class=\"empty-state\">No capabilities match these filters.</p>";
    }
    ["category", "capability-engine", "verdict"].forEach(id => $(id).addEventListener("change", renderCapabilities));
    $("capability-search").addEventListener("input", renderCapabilities);

    $("failure-tables").innerHTML = [
      ["Failure classes", data.august.failure_classes],
      ["Failure origins", data.august.failure_origins]
    ].map(([title, counts]) => `<div><h4>${title}</h4><div class="scroll-table" style="margin-top:6px">${reportTable(["Attribution", {html: "Attempt rows", cls: "numeric"}], Object.entries(counts).map(([key, count]) => row([cell(`<code>${escape(key)}</code>`), cell(number(count), "numeric")])))}</div></div>`).join("");

    /* ======================================================================
       04 · TASK CORPUS & RUNNABLE CLI (#corpus)
       ====================================================================== */
    selectOptions("task-subset", data.subsets.map(s => s.subset_id));
    selectOptions("task-driver", [...new Set(tasks.map(t => t.driver))].sort());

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
      $("command-note").textContent = `Local runtimes only. Single-engine runs verify the environment and carry score_eligible: false. Commands use the manifest default k=${data.bench.default_k_runs}; published functional counts use k=${data.results.local_attempts_per_task}. Published November Moli results use realtime layout.`;
      if (selectedTask) $("detail-command").textContent = command(data, selection("task"));
    }
    ["command-scope", "command-engine", "command-layout"].forEach(id => $(id).addEventListener("change", renderCommand));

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
      $("task-table").innerHTML = filtered.length ? reportTable(["Task contract / summary", "Layer", "Subset / driver"], filtered.slice(page * pageSize, (page + 1) * pageSize).map(task => {
        const tagPreview = task.tags.slice(0, 3).map(t => `<span>${escape(t)}</span>`).join("");
        return row([
          cell(`<button type="button" class="link-button" data-task="${escape(task.task_id)}">${escape(task.task_id)}</button><p class="task-summary">${escape(task.summary)}</p>${tagPreview ? `<div class="row-tags">${tagPreview}</div>` : ""}`),
          cell(`<span class="layer-tag layer-${escape(task.layer)}">${escape(task.layer)}</span>`),
          cell(`<button type="button" class="link-button" data-subset="${escape(task.subset)}">${escape(task.subset)}</button><p class="task-summary">${escape(task.driver)}</p>`)
        ]);
      }), "Filtered benchmark task corpus") : "<p class=\"empty-state\">No task contracts match these filters. Reset the filters to browse the full 1,928-task corpus.</p>";
      $("page-label").textContent = `PAGE ${page + 1} OF ${pages}`;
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

    function setHash(hash) {
      try { history.replaceState(null, "", "#" + hash); } catch (_) { /* sandboxed preview */ }
    }

    function openTask(id, update = true, trigger = null) {
      const task = taskMap.get(id);
      if (!task) { $("copy-status").textContent = "Task not found: " + id; return; }
      selectedTask = task;
      taskTrigger = trigger;
      if (!trigger) {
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
      $("detail-preview").innerHTML = `<p>Steps: ${task.steps.length} previewed / ${task.preview_counts[0]} recorded entries</p><ol>${task.steps.map(step => `<li>${escape(step)}</li>`).join("") || "<li>See the linked driver script in the full task contract.</li>"}</ol><p>Checks: ${task.checks.length} previewed / ${task.preview_counts[1]} declared</p><ul>${task.checks.map(check => `<li>${escape(check)}</li>`).join("")}</ul><p class="caption">Previews are compact; the checked-in task JSON defines every assertion and timeout.</p>`;
      $("detail-verify").textContent = `sha256sum -c <<'EOF'\n${task.sha256}  ${taskPath(data, task)}\nEOF`;
      renderCommand();
      if (!$("task-detail").open) $("task-detail").showModal();
      $("close-detail").focus();
      if (update) setHash("task=" + encodeURIComponent(id));
    }

    $("close-detail").addEventListener("click", () => $("task-detail").close());
    $("task-detail").addEventListener("close", () => {
      if (location.hash.startsWith("#task=")) setHash("task-browser");
      if (taskTrigger && document.contains(taskTrigger)) taskTrigger.focus();
      taskTrigger = null;
    });
    $("task-detail").addEventListener("click", event => {
      if (event.target === $("task-detail") && event.clientX < $("task-detail").getBoundingClientRect().left) {
        $("task-detail").close();
      }
    });

    document.addEventListener("click", event => {
      const taskLink = event.target.closest("[data-task]");
      if (taskLink) {
        event.preventDefault();
        openTask(taskLink.dataset.task, true, taskLink);
        return;
      }
      const subset = event.target.closest("[data-subset]");
      if (subset) {
        clearFilters();
        $("task-subset").value = subset.dataset.subset;
        $("command-scope").value = "subset";
        renderTasks(true);
        $("task-browser").scrollIntoView({behavior: "smooth", block: "start"});
        setHash("task-browser");
        return;
      }
      const driverLink = event.target.closest("[data-driver-subsets]");
      if (driverLink) {
        const subsets = driverLink.dataset.driverSubsets.split(",");
        const kinds = [...new Set(tasks.filter(task => subsets.includes(task.subset)).map(task => task.driver))];
        clearFilters();
        if (kinds.length === 1) $("task-driver").value = kinds[0];
        else $("task-search").value = "agent_browser";
        renderTasks(true);
        $("task-browser").scrollIntoView({behavior: "smooth", block: "start"});
        setHash("task-browser");
      }
    });

    /* ======================================================================
       05 · RESOURCE TELEMETRY & 06 · PROVENANCE
       ====================================================================== */
    function resourceTable(entries) {
      const maxPss = Math.max(...entries.map(e => e.pss || 1));
      const maxCpu = Math.max(...entries.map(e => e.cpu || 1));
      return `<div class="scroll-table">${reportTable(
        ["Runtime", {html: "Peak PSS median / P95 · MiB", cls: "numeric"}, {html: "CPU median / P95 · ms", cls: "numeric"}, {html: "Attempts", cls: "numeric"}],
        entries.map(e => row([
          cell(engineInline(e.engine)),
          cell(`<div class="metric-bar-cell engine-${e.engine}"><span><strong>${number(e.pss)}</strong>${e.pss95 == null ? " <span class=\"num-sub\" style=\"display:inline\">/ —</span>" : ` <span class="num-sub" style="display:inline">/ ${number(e.pss95)}</span>`}</span><div class="metric-mini-track"><div class="metric-mini-fill" style="width:${Math.max(4, 100 * e.pss / maxPss).toFixed(1)}%"></div></div></div>`, "numeric"),
          cell(`<div class="metric-bar-cell engine-${e.engine}"><span><strong>${number(e.cpu)}</strong>${e.cpu95 == null ? " <span class=\"num-sub\" style=\"display:inline\">/ —</span>" : ` <span class="num-sub" style="display:inline">/ ${number(e.cpu95)}</span>`}</span><div class="metric-mini-track"><div class="metric-mini-fill" style="width:${Math.max(4, 100 * e.cpu / maxCpu).toFixed(1)}%"></div></div></div>`, "numeric"),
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
          cell(engineInline(engine)),
          cell(number(cold.samples), "numeric"),
          cell(number(cold.metrics.ready_ms.median), "numeric"),
          cell(number(cold.metrics.launch_cpu_ms.median), "numeric"),
          cell(number(cold.metrics.launch_peak_pss_bytes.median / 1048576), "numeric")
        ]);
      });
      const observer = resources.observer_effect;
      const observerText = `${number(observer.matched_attempts)} paired attempts; ${observer.status_mismatches} status mismatches. Median task-duration delta ${number(observer.median_duration_delta_pct)}%; collection-wall delta ${number(observer.median_collection_wall_delta_pct)}%; threshold ≤ ${observer.max_observer_effect_pct}%. Host polluted: ${resources.host_quality.polluted}.`;
      const badge = eligible => `<span class="mono-tag ${eligible ? "eligible" : "indicative"}">${svgIcon(eligible ? "shield" : "alert")}<span>resource_comparison_eligible: ${eligible}</span></span>`;

      $("resource-cards").innerHTML = `<section class="resource-block">
        <div class="subsection-bar">
          <div>
            <h3>August · Strict four-engine A/B intersection</h3>
            <p class="sub-dek">${escape(resources.run_id)} · warm engine scope · v0.4.1</p>
          </div>
          ${badge(resources.resource_comparison_eligible)}
        </div>
        ${resourceTable(calibrated)}
        <p class="caption">Same task_id + attempt passing on every selected engine (${number(resources.intersection_attempts)} intersection attempts). ${escape(observerText)} ${link("docs/reports/resource-card-20260812.md", "Resource card")} · ${link("docs/resource-cost.md", "A/B comparison contract")}</p>
        <details class="report-details"><summary>Cold starts · separate diagnostics</summary><div class="scroll-table">${reportTable(["Runtime", {html: "Samples", cls: "numeric"}, {html: "Ready median · ms", cls: "numeric"}, {html: "CPU median · ms", cls: "numeric"}, {html: "Peak PSS median · MiB", cls: "numeric"}], coldRows)}</div><p class="caption">Unequal sample counts; excluded from warm steady-state aggregation.</p></details>
        <details class="report-details"><summary>Observer effect &amp; host quality JSON</summary><pre class="contract" style="margin-top:10px">${escape(JSON.stringify({observer_effect: observer, host_quality: resources.host_quality, quality_flags_by_engine: resources.quality_flags_by_engine}, null, 2))}</pre></details>
      </section>

      <section class="resource-block">
        <div class="subsection-bar">
          <div>
            <h3>October · Four-engine snapshot</h3>
            <p class="sub-dek">v${escape(data.results.dataset_version)} · ${number(october.resource_tasks)} tasks · ${number(october.shared_resource_attempts)} shared passing attempts</p>
          </div>
          ${badge(october.resource_comparison_eligible)}
        </div>
        ${resourceTable(october.engines.map(e => ({engine: e.name.toLowerCase(), pss: e.peak_pss_mib, cpu: e.cpu_ms, attempts: october.shared_resource_attempts})))}
        <div class="notice">${svgIcon("alert")}<span>Indicative measurements only. Host swap was recorded and Obscura Fetch outcomes changed between calibration rounds. The checked-in snapshot records medians only (P95 shown as —). ${link("docs/reports/benchmark-results-20261127.md#october-resource-snapshot", "October record")}</span></div>
      </section>

      <section class="resource-block">
        <div class="subsection-bar">
          <div>
            <h3>November · Moli ${escape(data.results.moli_refresh.version)} realtime telemetry</h3>
            <p class="sub-dek">${number(november.tasks)} tasks · k = ${november.attempts_per_task} · ${november.sample_interval_ms} ms process-tree sampling</p>
          </div>
          ${badge(november.resource_comparison_eligible)}
        </div>
        ${resourceTable([{engine: "moli", pss: november.metrics.pss_peak_mib.median, pss95: november.metrics.pss_peak_mib.p95, cpu: november.metrics.cpu_total_ms.median, cpu95: november.metrics.cpu_total_ms.p95, attempts: november.passing_attempts}])}
        <div class="notice">${svgIcon("alert")}<span>${november.ineligibility_reasons.map(escape).join("; ")}. A passing observer-effect check alone does not make a single-engine sample eligible for cross-engine ratios.</span></div>
        <p class="caption">${number(november.observer_effect.matched_attempts)} paired attempts; ${november.observer_effect.status_mismatches} status mismatches; duration delta ${number(november.observer_effect.median_duration_delta_pct)}%; collection-wall delta ${number(november.observer_effect.median_collection_wall_delta_pct)}% (threshold ≤ ${november.observer_effect.max_observer_effect_pct}%). Host flags: ${escape(november.host_flags.engine.join(", "))}. ${link("docs/reports/benchmark-results-20261127.md#moli-resource-sample", "Sampling record")}</p>
        <details class="report-details"><summary>Cold start &amp; full metric breakdown</summary><p class="caption">${november.cold_start.samples} cold starts · median ready ${november.cold_start.median_ready_ms} ms · launch CPU ${november.cold_start.median_launch_cpu_ms} ms · launch peak PSS ${november.cold_start.median_launch_peak_pss_mib} MiB.</p><pre class="contract" style="margin-top:10px">${escape(JSON.stringify({metrics: november.metrics, measurement_backends: november.measurement_backends, baseline_status_counts: november.baseline_status_counts, profiled_status_counts: november.profiled_status_counts}, null, 2))}</pre></details>
      </section>`;

      $("source-table").innerHTML = reportTable(["Repository input", "SHA-256"], data.sources.map(source => row([cell(link(source.path, source.path)), cell(escape(source.sha256), "hash")])));
      $("verify-sources").textContent = "sha256sum -c <<'EOF'\n" + data.sources.map(source => `${source.sha256}  ${source.path}`).join("\n") + "\nEOF";
      const hashes = [
        ...Object.entries(data.results.moli_refresh).filter(([key]) => key.endsWith("sha256")).map(([key, hash]) => ["functional / " + key, hash]),
        ...Object.entries(november).filter(([key]) => key.endsWith("sha256")).map(([key, hash]) => ["resource / " + key, hash])
      ];
      $("november-hashes").innerHTML = `<div class="scroll-table">${reportTable(["Recorded artifact", "SHA-256"], hashes.map(([key, hash]) => row([cell(`<code>${escape(key)}</code>`), cell(escape(hash), "hash")])))}</div><p class="caption">Recorded source fingerprints from the November single-engine Moli run. ${link("docs/reports/benchmark-results-20261127.md", "Run record")}</p>`;
      $("release-table").innerHTML = reportTable(["Release asset", "SHA-256"], Object.entries(data.release_assets).map(([name, hash]) => row([
        cell(`<a class="text-link" href="${escape(data.repository_url)}/releases/download/evidence-20260812/${escape(name)}" target="_blank" rel="noopener">${escape(name)} ↗</a>`),
        cell(escape(hash), "hash")
      ])));
      $("verify-releases").textContent = "sha256sum -c <<'EOF'\n" + Object.entries(data.release_assets).map(([name, hash]) => `${hash}  ${name}`).join("\n") + "\nEOF";
      $("corpus-digest").textContent = "Corpus SHA-256: " + data.corpus_sha256 + ". " + data.corpus_digest_recipe + " Individual file checksums appear in each task drawer; static build outputs can be verified with sha256sum -c SHA256SUMS.";
    }

    /* Clipboard copy handler */
    document.addEventListener("click", async event => {
      const button = event.target.closest("[data-copy]");
      if (!button) return;
      const target = $(button.dataset.copy);
      if (!target) return;
      const content = target.textContent;
      let copied = false;
      try {
        if (navigator.clipboard?.writeText) { await navigator.clipboard.writeText(content); copied = true; }
      } catch (_) { /* fallback below */ }
      if (!copied) {
        const input = document.createElement("textarea");
        input.value = content;
        input.style.position = "fixed";
        input.style.opacity = "0";
        ($("task-detail").open ? $("task-detail") : document.body).appendChild(input);
        input.select();
        try { copied = document.execCommand("copy"); } catch (_) { /* manual copy */ }
        input.remove();
        button.focus();
      }
      if (copied) {
        const original = button.innerHTML;
        button.innerHTML = `${svgIcon("check")}<span>Copied</span>`;
        setTimeout(() => { button.innerHTML = original; }, 1700);
      }
      $("copy-status").textContent = copied ? "Copied to clipboard." : "Clipboard unavailable. Select and copy manually.";
      clearTimeout(toastTimer);
      toastTimer = setTimeout(() => { $("copy-status").textContent = ""; }, 3000);
    });

    /* Deep-link hash routing (#results, #overview, #task=..., etc.) */
    function readHash() {
      const hash = location.hash.slice(1);
      if (!hash || hash === "main" || hash === "top") return;
      if (hash.startsWith("task=")) {
        try { openTask(decodeURIComponent(hash.slice(5)), false); } catch (_) { /* ignore malformed */ }
        return;
      }
      if ($("task-detail").open) $("task-detail").close();
      const target = $(hash);
      if (target) setActiveToc(hash);
    }
    window.addEventListener("hashchange", readHash);

    renderScatter();
    renderLeaderboard();
    renderMatrix();
    renderDrivers();
    renderCapabilities();
    renderTasks();
    renderResources();
    updateScrollSpy();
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
    message.textContent = "Unable to load the benchmark report: " + error.message;
    console.error(error);
  }
}
