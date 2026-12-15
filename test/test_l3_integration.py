from __future__ import annotations

import copy
import hashlib
import json
import pathlib
import os
import subprocess
import sys
import time
from types import SimpleNamespace
import urllib.error
import urllib.request

import pytest

from runner import l3, l3_report, run
from tools import report_four_engine

ROOT = pathlib.Path(__file__).resolve().parents[1]
DEMO_TASK_IDS = [f"l3_apps_demo_checkout__{driver}" for driver in l3.DRIVERS]


@pytest.mark.skipif(sys.platform != "linux", reason="checks Linux process-session containment")
@pytest.mark.parametrize("inherited_pipe", [False, "same_group", "moved_group"])
def test_l3_hard_deadline_contains_sigterm_resistant_processes(tmp_path, inherited_pipe):
    spec = demo()
    variant = next(t for t in l3.expand_episode(spec) if t["l3_driver"] == "playwright")
    variant["timeouts"] = {"task_ms": 250, "hard_kill_ms": 350}
    task = run.task_to_resolved(ROOT / "tasks/L3/apps/apps_demo_checkout.episode.json", variant,
                                {"chrome_gate": "required"})
    pidfile = tmp_path / "pids.json"
    script = """
import json, os, pathlib, signal, subprocess, sys, time
signal.signal(signal.SIGTERM, signal.SIG_IGN)
pids = [os.getpid()]
if sys.argv[2] != 'False':
    child = subprocess.Popen([sys.executable, '-c',
        'import signal,time; signal.signal(signal.SIGTERM,signal.SIG_IGN); time.sleep(60)'],
        **({'process_group': 0} if sys.argv[2] == 'moved_group' else {}))
    pids.append(child.pid)
pathlib.Path(sys.argv[1]).write_text(json.dumps(pids))
if len(pids) == 1:
    time.sleep(60)
"""
    started = time.monotonic()
    try:
        try:
            output = run.run_driver_subprocess(task, [sys.executable, "-c", script, str(pidfile), str(inherited_pipe)],
                run.subprocess_env(), tmp_path, "http://127.0.0.1:1", "short", "chrome", 1, "demo-1", "one")
            assert inherited_pipe
            assert "l3_cleanup" not in output.get("observations", {})
        except subprocess.TimeoutExpired:
            assert not inherited_pipe
        assert time.monotonic() - started < 0.75
        pids = json.loads(pidfile.read_text())
        for pid in pids:
            state = run._read_driver_proc_stat(pid)
            assert state is None or state.state in {"Z", "X"}
    finally:
        if pidfile.exists():
            pids = json.loads(pidfile.read_text())
            for pid in pids:
                state = run._read_driver_proc_stat(pid)
                if state and state.session == pids[0] and state.state not in {"Z", "X"}:
                    os.kill(pid, run.signal.SIGKILL)


def test_darwin_process_inspection_cannot_outlive_the_l3_deadline(monkeypatch):
    native_run = subprocess.run

    def stalled_ps(argv, **kwargs):
        return native_run([sys.executable, "-c", "import time; time.sleep(60)"], **kwargs)

    monkeypatch.setattr(run.subprocess, "run", stalled_ps)
    started = time.monotonic()
    identity = run._DarwinDriverProcessIdentity(123, 123, 123)
    assert run._darwin_session_members(identity, started + 0.05) is None
    assert time.monotonic() - started < 0.5


def demo():
    return json.loads((ROOT / "tasks/L3/apps/apps_demo_checkout.episode.json").read_text())


def test_l1_l2_source_bytes_are_frozen():
    files = sorted(p for directory in ("tasks/L1", "tasks/L2") for p in (ROOT / directory).rglob("*.json"))
    digest = hashlib.sha256()
    for path in files:
        digest.update(path.relative_to(ROOT).as_posix().encode() + b"\0" + path.read_bytes())
    assert len(files) == 1928
    assert digest.hexdigest() == "70eb675cc5ecc2dcdf3342972579a92bdb4ac63c61810a76dc99c439745bc0d2"


def test_manifest_expands_all_drivers_and_task_filter():
    suite, tasks, errors = run.validate_manifest(run.DEFAULT_MANIFEST, requested_tasks=DEMO_TASK_IDS)
    assert errors == []
    assert len(tasks) == 4
    assert suite["bench_version"] == "0.5.0-exp"
    assert {t.task["l3_driver"] for t in tasks} == set(l3.DRIVERS)
    _, selected = run.expand_tasks(run.DEFAULT_MANIFEST, requested_tasks=[tasks[1].task_id])
    assert [t.task_id for t in selected] == [tasks[1].task_id]
    assert run.expected_result_rows(tasks, 1, ["chrome"]) == 12
    assert {run.seed_for_attempt("run-seed", t, a) for t in tasks for a in (1, 2, 3)} == {"demo-1"}
    assert all(run.resolve_gate_policy(t, "off", suite) == "required" for t in tasks)


def test_validate_checks_episode_schema_in_manifest(tmp_path):
    manifest = json.loads(run.DEFAULT_MANIFEST.read_text())
    manifest["layers"] = [manifest["layers"][2]]
    fixture = tmp_path / "fixtures/l3/apps/demo_checkout.html"
    fixture.parent.mkdir(parents=True)
    fixture.write_text("demo")
    path = tmp_path / "tasks/L3/apps/apps_demo_checkout.episode.json"
    path.parent.mkdir(parents=True)
    spec = demo()
    spec["steps"][0]["selector"] = "#username"
    path.write_text(json.dumps(spec))
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest))
    assert any("matching oneOf" in e for e in run.validate_manifest(manifest_path)[2])
    path.write_text("[]")
    assert any("expected JSON type object" in e for e in run.validate_manifest(manifest_path)[2])


def test_fixture_http_endpoints_are_isolated_and_append_only(fixture_server):
    server = fixture_server()
    server.l3.begin("a", "generic_form", "frozen")
    server.l3.begin("b", "generic_form", "frozen")
    assert run.http_json(server.base_url + "/__l3__/submissions?session=a", method="POST", data={"answer": "tea"})["sequence"] == 1
    assert run.http_json(server.base_url + "/__l3__/state?session=b")["submissions"] == []
    assert run.http_json(server.base_url + "/__l3__/state?session=a")["submissions"][0]["answer"] == "tea"
    for endpoint, data in [("events?session=a", []), ("reset?session=a", {}), ("orders?session=missing", {"ok": True})]:
        with pytest.raises(urllib.error.HTTPError):
            run.http_json(server.base_url + "/__l3__/" + endpoint, method="POST", data=data)
    for body in (b"not json", b'{"value":NaN}'):
        request = urllib.request.Request(server.base_url + "/__l3__/events?session=a", method="POST", data=body)
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(request)
        assert exc.value.code == 400


def manifest_and_rows():
    _, tasks = run.expand_tasks(run.DEFAULT_MANIFEST, requested_tasks=DEMO_TASK_IDS)
    manifest = {"run_id": "test", "k_runs": 3, "score_eligible": True, "selected_engines": ["chrome", "moli"],
                "resolved_tasks": [t.to_run_manifest() for t in tasks]}
    rows = [{"layer": "L3", "subset_id": t.subset_id, "task_id": t.task_id, "engine": engine,
             "attempt": attempt, "status": "pass", "fallback_used": False,
             "l3": {"episode_id": "apps_demo_checkout", "driver": t.task["l3_driver"], "state_sha256": "a" * 64,
                    "perf": {"step_latency_ms": [1, 2], "wall_time_ms": 10}, "diagnostics": {}}}
            for t in tasks for engine in ("chrome", "moli") for attempt in (1, 2, 3)]
    return manifest, rows


def test_aggregation_counts_episodes_not_steps_or_driver_collapses():
    manifest, rows = manifest_and_rows()
    moli = [r for r in rows if r["engine"] == "moli" and r["l3"]["driver"] == "cdp_use"]
    moli[1]["status"] = "fail"
    moli[1]["l3"]["diagnostics"]["grader_divergence"] = True
    summary = l3_report.summarize(manifest, rows)
    assert summary["chrome_gate"]["passed"]
    s = summary["by_subset_driver_engine"]["l3.apps/cdp_use/moli"]
    assert s["pass_rate"] == 2 / 3
    assert s["pass_3_rate"] == 0
    assert s["scored_episodes"] == 1
    assert s["grader_divergences"] == 1
    assert len(summary["by_subset_driver_engine"]) == 8


@pytest.mark.parametrize("defect", ["fail", "infra", "missing", "duplicate", "fallback"])
def test_any_chrome_miss_invalidates_whole_episode_on_all_drivers(defect):
    manifest, rows = manifest_and_rows()
    if defect == "missing": rows.pop(0)
    elif defect == "duplicate": rows.insert(0, copy.deepcopy(rows[0]))
    elif defect == "fallback": rows[0]["fallback_used"] = True
    else: rows[0]["status"] = defect
    summary = l3_report.summarize(manifest, rows)
    assert not summary["chrome_gate"]["passed"]
    assert all(not v["scored"] for v in summary["verdicts"].values())
    assert all(s["scored_pass_rate"] is None and s["scored_pass_3_rate"] is None for s in summary["by_subset_driver_engine"].values())


def test_partial_driver_selection_and_nonidentical_replay_are_not_qualified():
    manifest, rows = manifest_and_rows()
    partial = copy.deepcopy(manifest)
    partial["resolved_tasks"].pop()
    assert not l3_report.summarize(partial, rows)["chrome_gate"]["passed"]
    for task in manifest["resolved_tasks"]:
        task["l3"]["env"]["kind"] = "replay_archive"
    rows[0]["l3"]["state_sha256"] = "b" * 64
    assert not l3_report.summarize(manifest, rows)["chrome_gate"]["passed"]


def test_infra_or_missing_candidate_triples_never_enter_denominators():
    manifest, rows = manifest_and_rows()
    candidate = next(r for r in rows if r["engine"] == "moli")
    candidate["status"] = "infra"
    summary = l3_report.summarize(manifest, rows)
    s = summary["by_subset_driver_engine"]["l3.apps/cdp_use/moli"]
    assert s["gradable_episodes"] == s["scored_episodes"] == 0
    assert s["pass_rate"] is None and s["pass_3_rate"] is None
    assert s["infra"] == 1


def test_empty_run_and_noninteger_attempts_never_qualify():
    manifest, rows = manifest_and_rows()
    scores = run.summarize_results(manifest, [])
    assert not scores["layers"]["L3"]["chrome_gate"]["passed"]
    assert "TASK DEFECT" in report_four_engine.build_report(manifest, [], scores)
    rows[0]["attempt"] = True
    assert not l3_report.summarize(manifest, rows)["chrome_gate"]["passed"]


def test_l3_never_changes_l1_l2_scores_or_report_denominators(tmp_path):
    manifest, l3_rows = manifest_and_rows()
    legacy = [{"layer": layer, "subset_id": "unit." + layer, "task_id": "old_" + layer, "engine": engine,
               "attempt": 1, "status": "pass", "failure": None, "chrome_gate": {}, "score_included": True}
              for layer in ("L1", "L2") for engine in ("chrome", "moli")]
    before = run.summarize_results(manifest, legacy)
    after = run.summarize_results(manifest, legacy + l3_rows)
    assert before["layers"]["L1"] == after["layers"]["L1"]
    assert before["layers"]["L2"] == after["layers"]["L2"]
    assert before["failure_classes"] == after["failure_classes"]
    report = report_four_engine.build_report(manifest, legacy + l3_rows, after)
    assert "on 2 tasks" in report
    assert "## L3 frozen interactive environments" in report
    assert report == report_four_engine.build_report(manifest, legacy + l3_rows, after)
    assert "L3 episode report" in report_four_engine.build_report(manifest, l3_rows, after)


@pytest.mark.parametrize("args", [["--engines", "moli"], ["--engines", "chrome", "--chrome-baseline", "off"], ["--engines", "chrome", "--k", "1"]])
def test_l3_cli_has_no_chrome_waivers(args, capsys):
    assert run.main(["run", "--layer", "L3", "--dry-run", *args]) == 1
    assert "L3" in capsys.readouterr().err


def test_l3_finalization_keeps_artifacts_and_rows_consistent(tmp_path):
    manifest, rows = manifest_and_rows()
    for row in rows:
        row["artifact_dir"] = f"artifacts/{row['task_id']}/{row['engine']}/{row['attempt']}"
        artifact = tmp_path / row["artifact_dir"] / "run.json"
        artifact.parent.mkdir(parents=True)
        artifact.write_text("{}")
    summary = l3_report.finalize_run(tmp_path, manifest, rows)
    assert summary["chrome_gate"]["passed"]
    stored = run.read_jsonl(tmp_path / "results.jsonl")
    assert all(r["score_included"] == (r["engine"] == "moli") for r in stored)
    assert all(run.load_json(tmp_path / r["artifact_dir"] / "run.json") == r for r in stored)


@pytest.mark.parametrize("mutate", [
    lambda m: m["layers"][2]["subsets"][3].update(enabled=False, chrome_gate="off"),
    lambda m: m["layers"][2]["subsets"].append(copy.deepcopy(m["layers"][2]["subsets"][3])),
    lambda m: m.update(bench_version="0.4.2"),
    lambda m: m["layers"][2]["subsets"][0].update(task_glob="tasks/L1/raw_cdp/*.json"),
    lambda m: m["layers"][2].update(subsets=None),
    lambda m: m["layers"].pop(),
    lambda m: m["layers"].append({"layer_id": "extra", "subsets": [{"subset_id": "l3.apps", "enabled": False}]}),
    # The experimental layer must stay out of the default selection, or the
    # published L1/L2 commands silently resolve 1,099 extra tasks and abort on
    # the L3 Chrome gate before attempting anything.
    lambda m: m["layers"][2].pop("default_selected"),
    lambda m: m["layers"][2].update(default_selected=True),
])
def test_l3_registry_cannot_be_bypassed_by_narrow_selection(monkeypatch, mutate):
    manifest = json.loads(run.DEFAULT_MANIFEST.read_text())
    mutate(manifest)
    monkeypatch.setattr(run, "load_suite", lambda path: manifest)
    assert any("L3" in e for e in run.validate_manifest(run.DEFAULT_MANIFEST, requested_layers=["L1"])[2])


def test_experimental_layer_is_opt_in_and_still_fully_runnable():
    # The published formal-run command carries no `--layer`, so the default
    # selection has to stay the legacy task set; naming the layer must still
    # resolve every L3 episode binding, and `list` still inventories it.
    _suite, default = run.expand_tasks(run.DEFAULT_MANIFEST)
    assert {t.layer for t in default} == {"L1", "L2"}
    assert len(default) == 1928
    _suite, explicit = run.expand_tasks(run.DEFAULT_MANIFEST, requested_layers=["L3"])
    assert {t.layer for t in explicit} == {"L3"}
    assert (len({t.subset_id for t in explicit}), len(explicit)) == (4, 1099)
    # The frozen v4 configuration: 5 engines x 1,099 bindings x k=3.
    v4_engines = ["chrome", "moli", "lightpanda", "obscura", "kitesurf"]
    assert run.expected_result_rows(explicit, 3, v4_engines) == 16485
    _suite, inventory = run.expand_tasks(run.DEFAULT_MANIFEST, for_list=True)
    assert len(inventory) == 1928 + 1099
    # A subset or task named directly stays selectable without `--layer`.
    _suite, by_subset = run.expand_tasks(run.DEFAULT_MANIFEST, requested_subsets=["l3.apps"])
    assert len(by_subset) == 163
    _suite, by_task = run.expand_tasks(run.DEFAULT_MANIFEST, requested_tasks=DEMO_TASK_IDS)
    assert len(by_task) == len(DEMO_TASK_IDS)


def test_direct_script_and_list_axis(tmp_path, capsys):
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    result = subprocess.run([sys.executable, "-S", str(ROOT / "runner/run.py"), "--help"], cwd=tmp_path,
                            env=env, capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert run.main(["list", "tasks", "--layer", "L3", "--json"]) == 0
    assert {r["evaluation_axis"] for r in json.loads(capsys.readouterr().out)} == {"frozen_interactive_environments"}


def test_state_receipt_is_exact_snapshot_used_to_grade(tmp_path, monkeypatch, fixture_server):
    server = fixture_server()
    spec = demo()
    spec["episode_id"] = "apps_exact_state"
    spec["success"] = [{"kind": "record_count", "name": "one_receipt", "collection": "events", "where": {"action": "finished"}, "equals": 1}]
    source = tmp_path / "tasks/L3/apps/apps_exact_state.episode.json"
    source.parent.mkdir(parents=True)
    source.write_text(json.dumps(spec))
    variant = next(t for t in l3.expand_episode(spec) if t["l3_driver"] == "playwright")
    task = run.task_to_resolved(source, variant, {"chrome_gate": "required"})
    session = f"receipt-{task.task_id}-chrome-1-demo-1"

    def driver(task, browser, artifact_dir, *args, l3_store=None):
        assert l3_store is server.l3
        server.l3.request("POST", "events", session, {"action": "finished"})
        state = server.l3.state(session)
        run.write_json(artifact_dir / "state.json", state)
        observations = {"step_results": [{"ok": True, "latency_ms": 12}, {"skipped": True, "latency_ms": 0}]}
        return {"ok": True, "observations": observations, "grader": l3.grade(spec, state, observations)}

    def cleanup(*args):
        server.l3.request("POST", "events", session, {"action": "late"})
        return {"errors": []}

    monkeypatch.setattr(run, "run_framework_driver", driver)
    monkeypatch.setattr(run, "browser_page_target_ids", lambda browser: set())
    monkeypatch.setattr(run, "cleanup_new_page_targets", cleanup)
    archived_on_end = []
    def end_attempt(ended_session):
        assert ended_session == session
        archived_on_end.append(run.load_json(next(tmp_path.rglob("state.json"))))
    monkeypatch.setattr(server.l3.mounts, "end_attempt", end_attempt)
    browser = run.BrowserProcess("chrome", 0, SimpleNamespace(pid=os.getpid(), poll=lambda: None), {})
    result = run.run_driver_attempt(tmp_path, tmp_path / "results.jsonl", "receipt", task, "chrome", 1, "demo-1", browser,
                                    {"required": True}, False, server.base_url, fixture_server=server)
    state = run.load_json(tmp_path / result["artifact_dir"] / "state.json")
    assert result["status"] == "pass"
    assert len(state["events"]) == 1 and server.l3.state(session) is None
    assert archived_on_end == [state]
    assert hashlib.sha256(l3.canonical(state).encode()).hexdigest() == result["l3"]["state_sha256"]
    assert result["l3"]["perf"]["step_latency_ms"] == [12]


def test_mismatched_server_receipt_stays_infra_through_adapter_hook(tmp_path, fixture_server):
    server = fixture_server()
    server.l3.begin("mismatch", "apps_demo_checkout", "wrong-seed")
    _, tasks = run.expand_tasks(run.DEFAULT_MANIFEST, requested_tasks=DEMO_TASK_IDS)
    task = next(t for t in tasks if t.task["l3_driver"] == "playwright")
    output = {"ok": True, "observations": {"binding": {"verified": True}}}
    result = run.run_driver_subprocess(task, [sys.executable, "-c", f"print({json.dumps(output)!r})"],
        run.subprocess_env(), tmp_path, server.base_url, "test", "chrome", 1, "demo-1", "mismatch", l3_store=server.l3)
    assert result["status"] == "infra"
    assert result["failure"]["class"] == "infra"


def test_l3_grades_the_exact_http_committed_receipt_without_an_http_read(tmp_path, fixture_server, monkeypatch):
    server = fixture_server()
    spec = demo()
    spec["episode_id"] = "committed_receipt"
    spec["success"] = [{"kind": "record_exists", "name": "committed", "collection": "events",
                        "where": {"action": "finished"}}]
    variant = next(t for t in l3.expand_episode(spec) if t["l3_driver"] == "playwright")
    task = run.task_to_resolved(ROOT / "tasks/L3/apps/apps_demo_checkout.episode.json", variant,
                                {"chrome_gate": "required"})
    session = "committed"
    server.l3.begin(session, spec["episode_id"], spec["env"]["seed"])
    run.http_json(server.base_url + "/__l3__/events?session=" + session,
                  method="POST", data={"action": "finished"})
    expected = run.http_json(server.base_url + "/__l3__/state?session=" + session)

    def unavailable_http(*args, **kwargs):
        raise TimeoutError("browser-facing HTTP listener is busy")

    monkeypatch.setattr(run, "http_json", unavailable_http)
    output = {"ok": True, "observations": {"binding": {"verified": True}}}
    result = run.run_driver_subprocess(task, [sys.executable, "-c", f"print({json.dumps(output)!r})"],
        run.subprocess_env(), tmp_path, server.base_url, "test", "chrome", 1, spec["env"]["seed"], session,
        l3_store=server.l3)
    assert result["status"] == "pass"
    assert run.load_json(tmp_path / "state.json") == expected
    assert result["grader"]["state_sha256"] == hashlib.sha256(l3.canonical(expected).encode()).hexdigest()


@pytest.mark.parametrize("missing_store", [False, True])
def test_l3_missing_store_or_unsettled_writes_remain_infra(tmp_path, fixture_server, monkeypatch, missing_store):
    server = fixture_server()
    _, tasks = run.expand_tasks(run.DEFAULT_MANIFEST, requested_tasks=DEMO_TASK_IDS)
    task = next(t for t in tasks if t.task["l3_driver"] == "playwright")
    waits = []
    reads = []

    def unsettled(session, remaining):
        waits.append((session, remaining))
        return False

    monkeypatch.setattr(server.l3, "wait_for_writes", unsettled)
    monkeypatch.setattr(server.l3, "state", lambda session: reads.append(session))
    output = {"ok": True, "observations": {"binding": {"verified": True}}}
    result = run.run_driver_subprocess(task, [sys.executable, "-c", f"print({json.dumps(output)!r})"],
        run.subprocess_env(), tmp_path, server.base_url, "test", "chrome", 1, "demo-1", "unsettled",
        l3_store=None if missing_store else server.l3)
    assert result["status"] == "infra" and result["failure"]["origin"] == "l3_state"
    assert reads == [] and run.load_json(tmp_path / "state.json") is None
    if missing_store:
        assert waits == []
    else:
        assert len(waits) == 1 and 0 < waits[0][1] <= 1.5


def test_duplicate_episode_ids_are_rejected_before_subset_or_task_filter(tmp_path):
    manifest = json.loads(run.DEFAULT_MANIFEST.read_text())
    manifest["layers"] = [manifest["layers"][2]]
    for subset, driver in [("apps", "playwright"), ("webshop", "cdp_use")]:
        spec = demo()
        spec["subset"] = "l3." + subset
        spec["drivers"] = [driver]
        spec["driver_skips"] = {d: "fixture test" for d in l3.DRIVERS if d != driver}
        path = tmp_path / f"tasks/L3/{subset}/apps_demo_checkout.episode.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(spec))
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest))
    errors = run.validate_manifest(path, requested_subsets=["l3.apps"],
                                   requested_tasks=[DEMO_TASK_IDS[-1]])[2]
    assert any("duplicate L3 episode id" in error for error in errors)


@pytest.mark.parametrize("order", [("a", "b", "a"), ("b", "a", "b")])
def test_fresh_engine_attempts_do_not_reuse_process_state(monkeypatch, order):
    manager = run.BrowserManager()
    killed = []
    created = []

    def launch(engine, profile):
        if engine not in manager.processes:
            process = SimpleNamespace(storage={}, children=["popup", "worker"])
            browser = SimpleNamespace(process=process, cgroup=None)
            manager.processes[engine] = browser
            created.append(process)
        return manager.processes[engine]

    def kill(process):
        process.children.clear()
        killed.append(process)

    monkeypatch.setattr(manager, "_launch_locked", launch)
    monkeypatch.setattr(manager, "_kill_process", kill)
    for identity in order:
        process = manager.launch("chrome", fresh=True).process
        assert process.storage == {}
        process.storage[identity] = "cookie/localStorage/IndexedDB/serviceWorker"
    assert len(created) == 3 and killed == created[:-1]
    assert all(not process.children for process in killed)
    assert manager.launch("chrome").process is created[-1]  # Legacy pooling.


def test_external_active_set_resolves_its_own_read_only_artifact_root(monkeypatch):
    monkeypatch.setattr(run, "ACTIVE_ENGINE_SET_PATH", pathlib.Path("/other/checkout/build_artifacts/active-set.json"))
    assert run.active_engine_set_root() == pathlib.Path("/other/checkout")
    monkeypatch.setattr(run, "ACTIVE_ENGINE_SET_PATH", ROOT / "runs/local-set.json")
    assert run.active_engine_set_root() == ROOT


@pytest.mark.parametrize("error", [TimeoutError("state read stalled"), ValueError("invalid JSON"), OSError("connection refused")])
def test_state_snapshot_failures_are_infra_and_never_gradable(tmp_path, fixture_server, monkeypatch, error):
    server = fixture_server()
    _, tasks = run.expand_tasks(run.DEFAULT_MANIFEST, requested_tasks=DEMO_TASK_IDS)
    task = next(t for t in tasks if t.task["l3_driver"] == "playwright")
    output = {"ok": True, "observations": {"binding": {"verified": True}}}

    def broken(*args, **kwargs):
        raise error

    monkeypatch.setattr(server.l3, "state", broken)
    result = run.run_driver_subprocess(task, [sys.executable, "-c", f"print({json.dumps(output)!r})"],
        run.subprocess_env(), tmp_path, server.base_url, "test", "chrome", 1, "demo-1", "broken-state", l3_store=server.l3)
    assert result["status"] == "infra"
    assert result["failure"]["origin"] == "l3_state"
    manifest, rows = manifest_and_rows()
    rows[0].update(status="infra", failure=result["failure"])
    summary = l3_report.summarize(manifest, rows)
    assert not summary["chrome_gate"]["passed"]
    assert all(group["scored_attempts"] == 0 for group in summary["by_subset_driver_engine"].values())
    manifest, rows = manifest_and_rows()
    next(row for row in rows if row["engine"] == "moli").update(status="infra", failure=result["failure"])
    summary = l3_report.summarize(manifest, rows)
    assert summary["chrome_gate"]["passed"]
    group = summary["by_subset_driver_engine"]["l3.apps/cdp_use/moli"]
    assert group["gradable_attempts"] == group["scored_attempts"] == 0


def test_mount_modules_supply_routes_and_state_without_runner_edits(tmp_path, fixture_server):
    directory = tmp_path / "mounted/fixtures/l3/miniwob"
    directory.mkdir(parents=True)
    (directory / "server.py").write_text('''
def mount(registry):
    def transition(state, path, payload):
        if path != "submissions" or payload != {"answer": state["expected"]} or state["submissions"]:
            return 409, {"error": "invalid transition"}
        state["submissions"].append({"answer": state["expected"], "sequence": 1})
        return 200, state["submissions"][-1]
    registry.state("miniwob_", transition, lambda seed: {"expected": seed})
    registry.route("GET", "/fixtures/l3/miniwob/health", lambda http, parsed: http._json({"mounted": True}))
''')
    server = fixture_server(fixtures_dir=directory.parents[1])
    server.l3.begin("mounted", "miniwob_pilot", "tea")
    assert run.http_json(server.base_url + "/fixtures/l3/miniwob/health") == {"mounted": True}
    url = server.base_url + "/__l3__/submissions?session=mounted"
    with pytest.raises(urllib.error.HTTPError) as rejected:
        run.http_json(url, method="POST", data={"answer": "coffee"})
    assert rejected.value.code == 409
    assert run.http_json(url, method="POST", data={"answer": "tea"})["answer"] == "tea"
    assert server.l3.state("mounted")["submissions"] == [{"answer": "tea", "sequence": 1}]


def test_received_writes_settle_before_state_read_and_grace_is_bounded(fixture_server):
    import threading
    import time
    server = fixture_server()
    server.l3.begin("pending", "generic", "fixed")
    started = threading.Event()

    def write():
        with server.l3.writing("pending"):
            started.set()
            time.sleep(0.08)
            server.l3.request("POST", "submissions", "pending", {"answer": "tea"})

    thread = threading.Thread(target=write)
    thread.start()
    assert started.wait(1)
    assert not server.l3.wait_for_writes("pending", 0.01)
    state = run.http_json(server.base_url + "/__l3__/state?session=pending", timeout=1)
    thread.join()
    assert state["submissions"] == [{"answer": "tea", "sequence": 1}]


def test_l3_reverse_order_preserves_legacy_positions_and_task_membership():
    tasks = [SimpleNamespace(layer=layer, task_id=name) for layer, name in [
        ("L1", "legacy-1"), ("L3", "a"), ("L3", "b"), ("L2", "legacy-2"), ("L3", "c")]]
    assert [t.task_id for t in l3.order_tasks(tasks, "reverse")] == ["legacy-1", "c", "b", "legacy-2", "a"]
    assert l3.order_tasks(tasks, "source") == tasks
    assert {id(t) for t in l3.order_tasks(tasks, "reverse")} == {id(t) for t in tasks}


def test_mount_loader_supports_dataclasses_and_isolates_module_globals(tmp_path):
    from runner.l3_fixture import EpisodeStore
    directory = tmp_path / "l3/apps"
    directory.mkdir(parents=True)
    (directory / "server.py").write_text('''
from __future__ import annotations
from dataclasses import dataclass
@dataclass
class Settings:
    answer: str = "tea"
loads = 0
def mount(registry):
    global loads
    loads += 1
    registry.state("apps_import", lambda state, collection, payload: (409, {"error":"unused"}),
                   lambda seed: {"answer": Settings().answer, "loads": loads})
''')
    for _ in range(2):
        store = EpisodeStore(tmp_path)
        store.begin("mounted", "apps_import", "1")
        assert store.state("mounted")["answer"] == "tea"
        assert store.state("mounted")["loads"] == 1


def test_subset_mount_state_handlers_allow_unprefixed_episode_ids(tmp_path):
    from runner.l3_fixture import EpisodeStore
    for subset in ("apps", "miniwob"):
        directory = tmp_path / f"l3/{subset}"
        directory.mkdir(parents=True)
        (directory / "server.py").write_text(f'''
def mount(registry):
    def transition(state, collection, payload):
        if payload != {{"answer": "{subset}"}}:
            return 409, {{"error": "wrong subset"}}
        record = {{"answer": "{subset}", "sequence": 1}}
        state[collection].append(record)
        return 200, record
    registry.state("", transition, lambda seed: {{"expected": "{subset}"}})
''')
    store = EpisodeStore(tmp_path)
    for subset in ("apps", "miniwob"):
        spec = demo()
        spec.update(subset="l3." + subset, episode_id="unprefixed_" + subset)
        assert l3.prepare_attempt(spec, store, subset) is None
        assert store.state(subset)["expected"] == subset
        assert store.request("POST", "submissions", subset, {"answer": subset})[0] == 200
    assert store.request("POST", "submissions", "miniwob", {"answer": "apps"})[0] == 409
    with pytest.raises(ValueError, match="ambiguous"):
        store.begin("unscoped", "unprefixed", "1")


def test_unconfigured_replay_transport_is_excluded_even_in_historical_rows():
    manifest, rows = manifest_and_rows()
    for task in manifest["resolved_tasks"]:
        task["subset_id"] = "l3.real_replay"
    for row in rows:
        row["subset_id"] = "l3.real_replay"
        if row["engine"] == "moli":
            row.update(status="unsupported", failure={"origin": "l3_replay_transport"})
    summary = l3_report.summarize(manifest, rows)
    replay = summary["by_lane"]["L3-b"]
    assert replay["chrome"]["passed_3"] == 4
    assert replay["moli"]["episodes"] == 4
    assert replay["moli"]["gradable_episodes"] == 0
    assert replay["moli"]["scored_episodes"] == 0
    for row in rows:
        if row["engine"] == "moli":
            row["failure"]["origin"] = "l3_oracle"
    assert l3_report.summarize(manifest, rows)["by_lane"]["L3-b"]["moli"]["scored_episodes"] == 4
