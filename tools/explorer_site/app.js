/* All evidence is embedded by build_explorer_site.py. No network access is needed. */
"use strict";

const Explorer = (() => {
  const engines = ["chrome", "moli", "lightpanda", "obscura"];
  const names = {chrome: "Chrome", moli: "Moli", lightpanda: "Lightpanda", obscura: "Obscura", kitesurf: "Kitesurf"};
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
    const engineLabel = engine => `<span class="engine-label engine-${engine}"><span class="engine-dot"></span>${names[engine]}</span>`;
    const link = (path, label) => `<a href="${escape(repo(path))}" target="_blank" rel="noopener">${escape(label)} ↗</a>`;
    const table = (headers, rows, caption = "") => `<table>${caption ? `<caption class="eyebrow">${escape(caption)}</caption>` : ""}<thead><tr>${headers.map(h => `<th scope="col">${h}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table>`;
    const cell = (text, cls = "") => `<td${cls ? ` class="${cls}"` : ""}>${text}</td>`;
    const row = cells => `<tr>${cells.join("")}</tr>`;
    const selectOptions = (id, values) => {
      $(id).insertAdjacentHTML("beforeend", values.map(v => `<option value="${escape(v)}">${escape(v)}</option>`).join(""));
    };
    const tasks = data.tasks;
    const taskMap = new Map(tasks.map(t => [t.task_id, t]));
    const subsetMap = new Map(data.subsets.map(s => [s.subset_id, s]));
    tasks.forEach(task => {
      const contract = data.contracts[task.contract];
      task.search_text = [task.task_id, task.summary, task.subset, task.layer, task.driver,
        ...task.tags, ...task.steps, ...task.checks, JSON.stringify(contract)].join(" ").toLowerCase();
    });
    let view = "full";
    let selectedTask = null;
    let page = 0;
    const pageSize = 40;
    let filtered = tasks;
    let toastTimer;

    document.querySelectorAll("[data-repo]").forEach(a => {
      a.href = repo(a.dataset.repo); a.target = "_blank"; a.rel = "noopener";
    });
    let savedTheme = "auto";
    try { savedTheme = localStorage.getItem("lexbench-theme") || "auto"; } catch (_) { /* storage is optional */ }
    if (!["auto", "light", "dark"].includes(savedTheme)) savedTheme = "auto";
    $("theme").value = savedTheme;
    const applyTheme = theme => {
      document.documentElement.dataset.theme = theme;
      try { localStorage.setItem("lexbench-theme", theme); } catch (_) { /* file:// or restricted storage */ }
    };
    applyTheme(savedTheme);
    $("theme").addEventListener("change", event => applyTheme(event.target.value));

    function setHash(hash) {
      try { history.replaceState(null, "", "#" + hash); } catch (_) { /* sandboxed local preview */ }
    }
    function showTab(name, update = true) {
      if (!["overview", "capabilities", "corpus", "resources"].includes(name)) name = "overview";
      document.querySelectorAll("[data-tab]").forEach(button => {
        const active = button.dataset.tab === name;
        button.setAttribute("aria-selected", String(active));
        button.tabIndex = active ? 0 : -1;
        $(button.dataset.tab).hidden = !active;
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
        event.preventDefault(); showTab(tabs[index].dataset.tab); tabs[index].focus();
      });
    });
    $("dataset-note").textContent = `Dataset ${data.bench.bench_version} · ${number(tasks.length)} tasks\nAugust → November 2026`;
    $("bench-pill").textContent = "Dataset " + data.bench.bench_version;
    $("summary-stats").innerHTML = [
      ["Task corpus", number(tasks.length), "L1 protocol & driver · L2 semantics"],
      ["Subsets", data.subsets.length, "Manifest-defined task selections"],
      ["Pinned drivers", data.drivers.length, new Set(data.drivers.map(d => d.ecosystem)).size + " language ecosystems"],
      ["L2 capabilities", Object.keys(data.semantic.capabilities).length, data.semantic.semantic_capabilities + " carry scored semantic probes"]
    ].map(([label, value, note]) => `<div class="stat"><span class="stat-kicker">${label}</span><strong>${value}</strong><span>${note}</span></div>`).join("");

    function currentEngines() {
      return data.results.october_snapshot.engines.map(engine => engine.name === "Moli"
        ? {...engine, ...data.results.moli_refresh, engine: "moli", period: "Nov 2026"}
        : {...engine, engine: engine.name.toLowerCase(), period: "Oct 2026"});
    }
    function renderLeaderboard() {
      $("leaderboard").dataset.scope = view;
      document.querySelectorAll("[data-view]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.view === view)));
      if (view === "progress") {
        $("leaderboard").innerHTML = table(["Engine", "Aug 2026 · v0.4.1", "Oct 2026 · v0.4.2", "Nov 2026 · v0.4.2"], engines.map(engine => {
          const august = data.august.engines.find(e => e.engine === engine);
          const october = data.results.october_snapshot.engines.find(e => e.name.toLowerCase() === engine);
          const value = (passed, total) => `<span class="progress-rate">${percent(passed, total)}</span><span class="period-source">${number(passed)} / ${number(total)}</span>`;
          return row([cell(engineLabel(engine)), cell(value(august.passed, august.tasks)),
            cell(value(october.passed, data.results.tasks)),
            cell(engine === "moli" ? value(data.results.moli_refresh.passed, data.results.tasks) : "<span class=\"muted\">No rerun</span>", engine === "moli" ? "latest-highlight" : "")]);
        }));
        $("leaderboard-note").innerHTML = `Dataset versions and engine pins changed; these are historical snapshots. November reran Moli only. August Chrome includes a documented harness routing error. ${link("docs/reports/four-engine-report-20260812.md", "August report")} · ${link("docs/reports/benchmark-results-20261127.md", "November record")}`;
        return;
      }
      const comparable = view === "comparable";
      const total = comparable ? data.results.comparable_subset.tasks : data.results.tasks;
      const entries = currentEngines();
      if (comparable) entries.push({...data.results.kitesurf, engine: "kitesurf", period: "Aug 2026 · remote"});
      $("leaderboard").innerHTML = table(["Engine / version", "Task success", "Passed / tasks", "Rate", "Collected"], entries.map(entry => {
        const passed = comparable ? entry.comparable_passed : entry.passed;
        return row([cell(`${engineLabel(entry.engine)}<span class="version">${escape(entry.version)}</span>`),
          cell(`<div class="bar-track engine-${entry.engine}"><div class="bar" style="width:${100 * passed / total}%"></div></div>`, "bar-cell"),
          cell(`${number(passed)} / ${number(total)}`, "numeric"), cell(percent(passed, total), "numeric rate"), cell(entry.period, "muted")]);
      }));
      const exclusions = comparable ? ` The ${number(total)}-task population excludes ${data.results.comparable_subset.excluded_subsets.map(escape).join(", ")}. Kitesurf has no local resource measurements.` : "";
      $("leaderboard-note").innerHTML = `Moli ${escape(data.results.moli_refresh.version)} uses realtime layout. Other local engines retain October results. Local task verdicts require k=${data.results.local_attempts_per_task}; the single-engine Moli run has score_eligible: false.${exclusions} ${link("docs/reports/benchmark-results-20261127.md", "Run record")}`;
    }
    document.querySelectorAll("[data-view]").forEach(b => b.addEventListener("click", () => {view = b.dataset.view; renderLeaderboard();}));

    function renderScatter() {
      const august = $("scatter-period").value === "august";
      const points = august ? data.august.engines.map(entry => ({engine: entry.engine,
        rate: 100 * entry.passed / entry.tasks, memory: data.resources.by_engine[entry.engine].metrics.pss_peak_bytes.median / 1048576,
        source: `Aug 2026 · ${number(data.resources.intersection_attempts)} all-pass intersection attempts; resource_comparison_eligible: true.`}))
        : currentEngines().map(entry => ({engine: entry.engine, rate: 100 * entry.passed / data.results.tasks,
          memory: entry.engine === "moli" ? data.results.moli_resources.metrics.pss_peak_mib.median : entry.peak_pss_mib,
          hollow: entry.engine === "moli", source: entry.engine === "moli"
            ? `Nov 2026 · ${number(data.results.moli_resources.passing_attempts)} Moli-only passing attempts; resource_comparison_eligible: false.`
            : `Oct 2026 · ${number(data.results.october_snapshot.shared_resource_attempts)} shared passing attempts; resource_comparison_eligible: false.`}));
      const width = window.innerWidth <= 760 ? 450 : 880;
      const height = 325, left = 63, right = 35, top = 35, bottom = 50;
      const maxMemory = Math.ceil(Math.max(...points.map(p => p.memory)) / 200) * 200;
      const x = memory => left + memory / maxMemory * (width - left - right);
      const y = rate => height - bottom - rate / 100 * (height - top - bottom);
      let svg = `<svg viewBox="0 0 ${width} ${height}" role="group" aria-labelledby="scatter-title scatter-desc"><title id="scatter-title">Compatibility vs. peak memory</title><desc id="scatter-desc">${points.map(p => `${names[p.engine]}: ${p.rate.toFixed(2)} percent, ${p.memory.toFixed(2)} MiB.`).join(" ")} Focus or select a point for its source.</desc>`;
      for (let rate = 0; rate <= 100; rate += 25) svg += `<line class="chart-grid" x1="${left}" y1="${y(rate)}" x2="${width-right}" y2="${y(rate)}"/><text class="chart-label" x="${left-12}" y="${y(rate)+4}" text-anchor="end">${rate}%</text>`;
      for (let memory = 0; memory <= maxMemory; memory += maxMemory / 4) svg += `<line class="chart-grid" x1="${x(memory)}" y1="${top}" x2="${x(memory)}" y2="${height-bottom}"/><text class="chart-label" x="${x(memory)}" y="${height-bottom+23}" text-anchor="middle">${memory}</text>`;
      svg += `<text class="chart-label" x="${left}" y="16">Compatibility · full suite</text><text class="chart-label" x="${width-right}" y="${height-4}" text-anchor="end">Median peak PSS · MiB →</text>`;
      points.forEach((point, index) => {
        // Shift the latest Moli label down so equal compatibility values remain legible.
        const labelY = y(point.rate) + (point.hollow ? 23 : -12);
        const anchor = point.memory > maxMemory * .8 ? "end" : "start";
        svg += `<circle class="scatter-point engine-${point.engine}${point.hollow ? " hollow" : ""}" cx="${x(point.memory)}" cy="${y(point.rate)}" r="7" tabindex="0" role="button" data-point="${index}" aria-label="${names[point.engine]}, ${point.rate.toFixed(2)} percent compatibility, ${point.memory.toFixed(2)} MiB"><title>${names[point.engine]} · ${point.memory.toFixed(2)} MiB · ${point.rate.toFixed(2)}%</title></circle><text class="chart-engine" x="${x(point.memory)+(anchor === "end" ? -12 : 12)}" y="${labelY}" text-anchor="${anchor}">${names[point.engine]}</text>`;
      });
      $("scatter").innerHTML = svg + "</svg>" + `<div class="chart-legend">${points.map(p => engineLabel(p.engine)).join("")}</div>`;
      $("scatter-detail").textContent = "Select a point for its source and measurement population.";
      $("scatter").querySelectorAll("[data-point]").forEach(point => {
        const describe = () => {
          const p = points[Number(point.dataset.point)];
          $("scatter-detail").textContent = `${names[p.engine]} · ${percent(p.rate, 100)} compatibility · ${number(p.memory)} MiB peak PSS. ${p.source}`;
        };
        point.addEventListener("click", describe); point.addEventListener("focus", describe);
        point.addEventListener("keydown", event => {if (["Enter", " "].includes(event.key)) {event.preventDefault(); describe();}});
      });
      $("scatter-note").innerHTML = august
        ? `Memory uses the strict August A/B-eligible intersection, while compatibility uses the full August suite. ${link("docs/reports/resource-card-20260812.md", "Resource card")}`
        : `The hollow Moli point uses November single-engine sampling; solid points use October shared attempts. Populations differ and host swap was recorded. These points are indicative; no cross-engine efficiency ratio is implied. Kitesurf has no memory data. ${link("docs/reports/benchmark-results-20261127.md", "Validity boundaries")}`;
    }
    $("scatter-period").addEventListener("change", renderScatter);
    window.addEventListener("resize", renderScatter);

    function renderMatrix() {
      const unit = $("matrix-unit").value;
      const entries = data.subsets.filter(s => !$("matrix-layer").value || s.layer === $("matrix-layer").value);
      const headers = ["Subset", "Layer", "Tasks", ...(unit === "attempts" ? ["Pooled attempt pass / total"] : engines.map(engineLabel))];
      $("subset-matrix").innerHTML = table(headers, entries.map(subset => {
        const scores = data.august.subsets[subset.subset_id];
        const attempt = data.august.attempt_subsets[subset.subset_id];
        return row([cell(`<button class="link-button subset-label" data-subset="${escape(subset.subset_id)}">${escape(subset.subset_id)}</button>`), cell(subset.layer), cell(number(scores.tasks), "numeric"),
          ...(unit === "attempts" ? [cell(`${number(attempt.pass)} / ${number(attempt.total)} · ${percent(attempt.pass, attempt.total)}`, "numeric")]
            : engines.map(engine => cell(unit === "rates" ? percent(scores.by_engine[engine], scores.tasks) : `${scores.by_engine[engine]} / ${scores.tasks}`, "numeric")))]);
      }));
    }
    ["matrix-layer", "matrix-unit"].forEach(id => $(id).addEventListener("change", renderMatrix));

    selectOptions("ecosystem", [...new Set(data.drivers.map(d => d.ecosystem))].sort());
    function renderDrivers() {
      const drivers = data.drivers.filter(d => !$("ecosystem").value || d.ecosystem === $("ecosystem").value);
      $("driver-note").textContent = `${data.drivers.length} drivers across ${new Set(data.drivers.map(d => d.ecosystem)).size} ecosystems. Select a driver to browse its tasks.`;
      $("driver-table").innerHTML = table(["Driver", "Version", "Ecosystem", "Control path"], drivers.map(driver => {
        const subsets = data.subsets.filter(s => driverForSubset(s.subset_id)?.driver_id === driver.driver_id);
        return row([cell(`<button class="link-button" data-driver-subsets="${escape(subsets.map(s => s.subset_id).join(","))}">${escape(driver.name)}</button>`), cell(`<code>${escape(driver.version)}</code>`), cell(driver.ecosystem),
          cell(`<span>${driver.hops.map(hop => escape(hop.protocol)).join(" → ")}</span><details><summary>Recorded adapter path</summary><code>${escape(driver.control_path)}</code></details>`)]);
      }));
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
    const verdictName = {pass: "All pass", partial: "Partial", fail: "No pass", unscored: "Unscored"};
    function renderCapabilities() {
      const query = $("capability-search").value.trim().toLowerCase();
      const entries = capabilityEntries.filter(([id, cap]) => (!$("category").value || cap.category === $("category").value)
        && (!$("verdict").value || verdict(cap.by_engine[$("capability-engine").value]) === $("verdict").value)
        && [id, cap.title, cap.category, cap.observable, ...cap.semantic_probe_task_ids,
          ...cap.diagnostic_task_ids, ...cap.driver_cross_check_task_ids].join(" ").toLowerCase().includes(query));
      $("capability-count").textContent = `${entries.length} / ${capabilityEntries.length} capabilities`;
      const probes = (title, ids) => ids.length ? `<div class="probe-group">${title}<div class="probe-links">${ids.map(id => `<a href="#task=${encodeURIComponent(id)}" data-task="${escape(id)}">${escape(id)}</a>`).join("")}</div></div>` : "";
      $("capability-list").innerHTML = entries.map(([id, cap]) => `<article class="capability"><p class="eyebrow">${escape(cap.category)} · ${escape(cap.observable)}</p><h3>${escape(cap.title)}</h3><code>${escape(id)}</code>${table(["Engine", "Pass / total", "Verdict"], engines.map(engine => {
        const result = cap.by_engine[engine], status = verdict(result);
        return row([cell(engineLabel(engine)), cell(result ? `${result.pass} / ${result.total}` : "—", "numeric"), cell(`<span class="verdict ${status}">${verdictName[status]}</span>`, "numeric")]);
      }))}${probes("Scored semantic probes", cap.semantic_probe_task_ids)}${probes("Driver cross-checks · excluded from denominator", cap.driver_cross_check_task_ids)}${probes("Diagnostics · excluded from denominator", cap.diagnostic_task_ids)}</article>`).join("") || "<p class=\"empty-state\">No capabilities match these filters.</p>";
    }
    ["category", "capability-engine", "verdict"].forEach(id => $(id).addEventListener("change", renderCapabilities));
    $("capability-search").addEventListener("input", renderCapabilities);
    $("failure-tables").innerHTML = [
      ["Failure classes", data.august.failure_classes], ["Failure origins", data.august.failure_origins]
    ].map(([title, counts]) => `<div><h3>${title}</h3>${table(["Attribution", "Rows"], Object.entries(counts).map(([key, count]) => row([cell(escape(key)), cell(number(count), "numeric")])))}</div>`).join("");

    selectOptions("task-subset", data.subsets.map(s => s.subset_id));
    selectOptions("task-driver", [...new Set(tasks.map(t => t.driver))].sort());
    function renderTasks(reset = false) {
      if (reset) page = 0;
      filtered = searchTasks(tasks, {query: $("task-search").value, layer: $("task-layer").value,
        subset: $("task-subset").value, driver: $("task-driver").value});
      const pages = Math.max(1, Math.ceil(filtered.length / pageSize));
      page = Math.min(page, pages - 1);
      $("task-count").textContent = `${number(filtered.length)} / ${number(tasks.length)} tasks`;
      $("task-table").innerHTML = filtered.length ? table(["Task / summary", "Layer", "Subset / driver"], filtered.slice(page * pageSize, (page + 1) * pageSize).map(task => row([
        cell(`<button class="link-button task-id" data-task="${escape(task.task_id)}">${escape(task.task_id)}</button><p class="task-summary">${escape(task.summary)}</p>`),
        cell(task.layer), cell(`<code class="subset-label">${escape(task.subset)}</code><p class="task-summary">${escape(task.driver)}</p>`)]))) : "<p class=\"empty-state\">No tasks match these filters. Reset the filters to browse the corpus.</p>";
      $("page-label").textContent = `Page ${page + 1} of ${pages}`;
      $("previous-page").disabled = page === 0;
      $("next-page").disabled = page >= pages - 1;
      renderCommand();
    }
    ["task-layer", "task-subset", "task-driver"].forEach(id => $(id).addEventListener("change", () => renderTasks(true)));
    $("task-search").addEventListener("input", () => renderTasks(true));
    function clearFilters() { ["task-search", "task-layer", "task-subset", "task-driver"].forEach(id => {$(id).value = "";}); }
    $("clear-filters").addEventListener("click", () => {clearFilters(); renderTasks(true);});
    $("previous-page").addEventListener("click", () => {page--; renderTasks();});
    $("next-page").addEventListener("click", () => {page++; renderTasks();});
    function selection(scope = $("command-scope").value) {
      return {scope, engine: $("command-engine").value, layout: $("command-layout").value,
        task: selectedTask, subset: $("task-subset").value};
    }
    function renderCommand() {
      $("run-command").textContent = command(data, selection());
      $("command-layout").disabled = !["moli", "all"].includes($("command-engine").value);
      $("command-note").textContent = `Local engines only. Single-engine runs verify the environment and have score_eligible: false. Commands use the manifest default k=${data.bench.default_k_runs}; published functional counts use k=${data.results.local_attempts_per_task}. Moli layout changes the measurement; published November results use realtime.`;
      if (selectedTask) $("detail-command").textContent = command(data, selection("task"));
    }
    ["command-scope", "command-engine", "command-layout"].forEach(id => $(id).addEventListener("change", renderCommand));
    function openTask(id, update = true) {
      const task = taskMap.get(id);
      if (!task) {$("copy-status").textContent = "Task not found: " + id; return;}
      selectedTask = task;
      showTab("corpus", false);
      clearFilters(); $("task-search").value = id; $("command-scope").value = "task"; renderTasks(true);
      const contract = data.contracts[task.contract];
      const driver = driverForSubset(task.subset);
      $("detail-subset").textContent = task.layer + " · " + task.subset;
      $("detail-title").textContent = task.task_id;
      $("detail-summary").textContent = task.summary;
      $("detail-tags").innerHTML = task.tags.map(tag => `<span>${escape(tag)}</span>`).join("");
      $("detail-source").href = repo(taskPath(data, task)); $("detail-source").target = "_blank"; $("detail-source").rel = "noopener";
      $("detail-contract").textContent = JSON.stringify({driver: task.driver, protocol: driver?.protocol || "cdp", ...contract}, null, 2);
      $("detail-preview").innerHTML = `<p>Steps: ${task.steps.length} previewed / ${task.preview_counts[0]} recorded entries</p><ol>${task.steps.map(step => `<li>${escape(step)}</li>`).join("") || "<li>See the linked driver script in the full task contract.</li>"}</ol><p>Checks: ${task.checks.length} previewed / ${task.preview_counts[1]} declared</p><ul>${task.checks.map(check => `<li>${escape(check)}</li>`).join("")}</ul><p>Descriptions and previews are compact; full source defines every assertion and timeout.</p>`;
      $("detail-verify").textContent = `sha256sum -c <<'EOF'\n${task.sha256}  ${taskPath(data, task)}\nEOF`;
      renderCommand();
      if (!$("task-detail").open) $("task-detail").showModal();
      $("close-detail").focus();
      if (update) setHash("task=" + encodeURIComponent(id));
    }
    $("close-detail").addEventListener("click", () => $("task-detail").close());
    $("task-detail").addEventListener("close", () => setHash("corpus"));
    $("task-detail").addEventListener("click", event => {if (event.target === $("task-detail") && event.clientX < $("task-detail").getBoundingClientRect().left) $("task-detail").close();});

    document.addEventListener("click", event => {
      const taskLink = event.target.closest("[data-task]");
      if (taskLink) {event.preventDefault(); openTask(taskLink.dataset.task); return;}
      const subset = event.target.closest("[data-subset]");
      if (subset) {
        clearFilters(); $("task-subset").value = subset.dataset.subset; $("command-scope").value = "subset";
        showTab("corpus"); renderTasks(true); $("task-search").focus(); return;
      }
      const driverLink = event.target.closest("[data-driver-subsets]");
      if (driverLink) {
        const subsets = driverLink.dataset.driverSubsets.split(",");
        const kinds = [...new Set(tasks.filter(task => subsets.includes(task.subset)).map(task => task.driver))];
        clearFilters();
        if (kinds.length === 1) $("task-driver").value = kinds[0];
        else $("task-search").value = "agent_browser";
        showTab("corpus"); renderTasks(true); $("task-search").focus();
      }
    });

    function resourceTable(entries) {
      return table(["Engine", "Peak PSS median / P95 · MiB", "CPU median / P95 · ms", "Attempts"], entries.map(e => row([
        cell(engineLabel(e.engine)), cell(`${number(e.pss)}${e.pss95 == null ? " / —" : " / " + number(e.pss95)}`, "numeric"),
        cell(`${number(e.cpu)}${e.cpu95 == null ? " / —" : " / " + number(e.cpu95)}`, "numeric"), cell(number(e.attempts), "numeric")])));
    }
    function renderResources() {
      const resources = data.resources, november = data.results.moli_resources, october = data.results.october_snapshot;
      const calibrated = engines.map(engine => {
        const m = resources.by_engine[engine].metrics;
        return {engine, pss: m.pss_peak_bytes.median / 1048576, pss95: m.pss_peak_bytes.p95 / 1048576,
          cpu: m.cpu_total_ms.median, cpu95: m.cpu_total_ms.p95, attempts: resources.intersection_attempts};
      });
      const coldRows = engines.map(engine => {
        const cold = resources.cold_start[engine];
        return row([cell(engineLabel(engine)), cell(number(cold.samples), "numeric"), cell(number(cold.metrics.ready_ms.median), "numeric"),
          cell(number(cold.metrics.launch_cpu_ms.median), "numeric"), cell(number(cold.metrics.launch_peak_pss_bytes.median / 1048576), "numeric")]);
      });
      const observer = resources.observer_effect;
      const observerText = `${number(observer.matched_attempts)} paired attempts; ${observer.status_mismatches} status mismatches. Median task-duration change ${number(observer.median_duration_delta_pct)}%; collection-wall change ${number(observer.median_collection_wall_delta_pct)}%; threshold ${observer.max_observer_effect_pct}%. Host polluted: ${resources.host_quality.polluted}.`;
      const badge = eligible => `<span class="pill ${eligible ? "eligible" : "indicative"}">resource_comparison_eligible: ${eligible}</span>`;
      $("resource-cards").innerHTML = `<article class="card"><div class="card-heading"><div><h2>August · strict four-engine intersection</h2><p>${escape(resources.run_id)} · warm engine scope · v0.4.1</p></div>${badge(resources.resource_comparison_eligible)}</div><p class="footnote">Same task_id + attempt, passing on every selected engine. ${number(resources.intersection_attempts)} intersection attempts; A/B profiler calibration passed. ${escape(observerText)}</p>${resourceTable(calibrated)}<details><summary>Cold starts · separate diagnostics</summary>${table(["Engine", "Samples", "Ready median · ms", "CPU median · ms", "Peak PSS median · MiB"], coldRows)}<p class="footnote">Unequal sample counts; excluded from warm aggregation.</p></details><details><summary>Observer effect and measurement quality</summary><pre class="contract">${escape(JSON.stringify({observer_effect: observer, host_quality: resources.host_quality, quality_flags_by_engine: resources.quality_flags_by_engine}, null, 2))}</pre></details><p class="footnote">${link("docs/reports/resource-card-20260812.md", "Resource card")} · ${link("docs/resource-cost.md", "A/B comparison contract")}</p></article>
      <article class="card"><div class="card-heading"><div><h2>October · four-engine snapshot</h2><p>v${escape(data.results.dataset_version)} · ${number(october.resource_tasks)} tasks · shared passing attempts</p></div>${badge(october.resource_comparison_eligible)}</div>${resourceTable(october.engines.map(e => ({engine: e.name.toLowerCase(), pss: e.peak_pss_mib, cpu: e.cpu_ms, attempts: october.shared_resource_attempts})))}<p class="notice">Indicative measurements. Host swap was recorded; Obscura Fetch outcomes changed between calibration rounds. The checked-in snapshot contains medians only, so P95 is shown as unavailable. ${link("docs/reports/benchmark-results-20261127.md#october-resource-snapshot", "October record")}</p></article>
      <article class="card"><div class="card-heading"><div><h2>November · Moli ${escape(data.results.moli_refresh.version)} realtime</h2><p>${number(november.tasks)} tasks · k=${november.attempts_per_task} · ${november.sample_interval_ms} ms sampling</p></div>${badge(november.resource_comparison_eligible)}</div>${resourceTable([{engine: "moli", pss: november.metrics.pss_peak_mib.median, pss95: november.metrics.pss_peak_mib.p95, cpu: november.metrics.cpu_total_ms.median, cpu95: november.metrics.cpu_total_ms.p95, attempts: november.passing_attempts}])}<p class="notice">${november.ineligibility_reasons.map(escape).join("; ")}. A passing observer-effect check alone does not make a resource comparison eligible.</p><p class="footnote">${number(november.observer_effect.matched_attempts)} paired attempts; ${november.observer_effect.status_mismatches} status mismatches; duration delta ${number(november.observer_effect.median_duration_delta_pct)}%; collection-wall delta ${number(november.observer_effect.median_collection_wall_delta_pct)}% (threshold ${november.observer_effect.max_observer_effect_pct}%). Host flags: ${escape(november.host_flags.engine.join(", "))}. ${number(november.baseline_end_only_attempts)} attempts have PSS samples only at start and end.</p><details><summary>Cold start &amp; other recorded metrics</summary><p class="footnote">${november.cold_start.samples} cold starts · median ready ${november.cold_start.median_ready_ms} ms · launch CPU ${november.cold_start.median_launch_cpu_ms} ms · launch peak PSS ${november.cold_start.median_launch_peak_pss_mib} MiB.</p><pre class="contract">${escape(JSON.stringify({metrics: november.metrics, measurement_backends: november.measurement_backends, baseline_status_counts: november.baseline_status_counts, profiled_status_counts: november.profiled_status_counts}, null, 2))}</pre></details><p class="footnote">Moli-only passing attempts differ from the October intersection. ${link("docs/reports/benchmark-results-20261127.md#moli-resource-sample", "Sampling and reproduction record")}</p></article>`;
      $("source-table").innerHTML = table(["Repository input", "SHA-256"], data.sources.map(source => row([cell(link(source.path, source.path)), cell(escape(source.sha256), "hash")])));
      $("verify-sources").textContent = "sha256sum -c <<'EOF'\n" + data.sources.map(source => `${source.sha256}  ${source.path}`).join("\n") + "\nEOF";
      const hashes = [
        ...Object.entries(data.results.moli_refresh).filter(([key]) => key.endsWith("sha256")).map(([key, hash]) => ["functional / " + key, hash]),
        ...Object.entries(november).filter(([key]) => key.endsWith("sha256")).map(([key, hash]) => ["resource / " + key, hash])
      ];
      $("november-hashes").innerHTML = table(["Recorded artifact", "SHA-256"], hashes.map(([key, hash]) => row([cell(escape(key)), cell(escape(hash), "hash")]))) + `<p class="footnote">These are recorded source fingerprints. November raw runs are not included in this site or in the August archives. ${link("docs/reports/benchmark-results-20261127.md", "Run record")}</p>`;
      $("release-table").innerHTML = table(["Release asset", "SHA-256"], Object.entries(data.release_assets).map(([name, hash]) => row([
        cell(`<a href="${escape(data.repository_url)}/releases/download/evidence-20260812/${escape(name)}">${escape(name)}</a>`), cell(hash, "hash")])));
      $("verify-releases").textContent = "sha256sum -c <<'EOF'\n" + Object.entries(data.release_assets).map(([name, hash]) => `${hash}  ${name}`).join("\n") + "\nEOF";
      $("corpus-digest").textContent = "Corpus SHA-256: " + data.corpus_sha256 + ". " + data.corpus_digest_recipe + " Task drawers include individual file checksums. Site outputs can be checked with sha256sum -c SHA256SUMS inside the output directory.";
    }

    document.addEventListener("click", async event => {
      const button = event.target.closest("[data-copy]");
      if (!button) return;
      const content = $(button.dataset.copy).textContent;
      let copied = false;
      try {
        if (navigator.clipboard?.writeText) {await navigator.clipboard.writeText(content); copied = true;}
      } catch (_) { /* use the offline fallback */ }
      if (!copied) {
        const input = document.createElement("textarea"); input.value = content;
        input.style.position = "fixed"; input.style.opacity = "0";
        ($("task-detail").open ? $("task-detail") : document.body).appendChild(input);
        input.select();
        try { copied = document.execCommand("copy"); } catch (_) { /* manual selection remains available */ }
        input.remove(); button.focus();
      }
      $("copy-status").textContent = copied ? "Copied to clipboard." : "Clipboard unavailable. Select and copy the command text.";
      clearTimeout(toastTimer); toastTimer = setTimeout(() => {$("copy-status").textContent = "";}, 3500);
    });
    function readHash() {
      const hash = location.hash.slice(1);
      if (hash.startsWith("task=")) {
        try { openTask(decodeURIComponent(hash.slice(5)), false); } catch (_) { showTab("corpus", false); }
      } else {
        if ($("task-detail").open) $("task-detail").close();
        showTab(hash, false);
      }
    }
    window.addEventListener("hashchange", readHash);
    renderLeaderboard(); renderScatter(); renderMatrix(); renderDrivers(); renderCapabilities(); renderTasks(); renderResources(); readHash();
  }
  return {init, searchTasks, command, taskPath, verdict, percent, escape};
})();

if (typeof module !== "undefined" && module.exports) module.exports = Explorer;
if (typeof document !== "undefined") {
  try { Explorer.init(JSON.parse(document.getElementById("explorer-data").textContent)); }
  catch (error) {
    const message = document.getElementById("load-error");
    message.hidden = false; message.textContent = "Unable to load the explorer: " + error.message;
    console.error(error);
  }
}
