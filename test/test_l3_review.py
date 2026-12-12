"""Measurement and isolation regressions from the independent core review."""
from __future__ import annotations

import copy
import hashlib
import json
import pathlib
import subprocess

import pytest

from runner import l3, run
from runner.l3_fixture import EpisodeStore
from test_l3_integration import demo, manifest_and_rows


@pytest.mark.parametrize("broken,status,klass,origin", [
    ({"index": 2, "op": "click", "detail": "TimeoutError"}, "timeout", "timeout", "l3_oracle"),
    ({"index": 1, "op": "wait_for", "detail": "oracle step timeout"}, "timeout", "timeout", "l3_oracle"),
    ({"index": -1, "op": "navigate", "detail": "episode budget exhausted"}, "timeout", "timeout", "l3_navigate"),
    ({"index": -1, "op": "navigate", "detail": "navigation failed"}, "fail", "navigation", "l3_navigate"),
    ({"index": 0, "op": "observe", "detail": "pinned parser missing", "failure_class": "infra"}, "infra", "infra", "l3_oracle"),
])
def test_oracle_break_has_distinct_status_class_and_origin(broken, status, klass, origin):
    grader = {"ok": False, "failure": {"class": "cdp_semantic", "origin": "l3_state"}}
    verdict = l3.oracle_verdict(grader, {"oracle_break": broken})
    assert verdict["status"] == status
    assert verdict["failure"]["class"] == klass and verdict["failure"]["origin"] == origin
    assert str(broken["index"]) in verdict["failure"]["detail"] and broken["op"] in verdict["failure"]["detail"]
    assert l3.oracle_verdict({"ok": True, "failure": None}, {"oracle_break": broken})["status"] == "pass"
    assert l3.oracle_verdict({"ok": False, "failure": {"class": "infra", "origin": "l3_state"}},
                             {"oracle_break": broken})["failure"]["origin"] == "l3_state"


def test_server_checks_without_break_keep_semantic_attribution():
    failure = {"class": "cdp_semantic", "origin": "l3_state"}
    assert l3.oracle_verdict({"ok": False, "failure": failure}, {}) == {"status": "fail", "failure": failure}


def test_perf_separates_episode_and_harness_time_and_counts_failure_origins():
    from runner import l3_report
    manifest, rows = manifest_and_rows()
    for row in rows:
        row["duration_ms"] = 4000
        row["l3"]["perf"].update(wall_time_ms=1000, oracle_wall_time_ms=1000,
                                 attempt_duration_ms=4000, harness_overhead_ms=3000)
    failed = next(r for r in rows if r["engine"] == "moli")
    failed.update(status="timeout", failure={"class": "timeout", "origin": "l3_oracle"})
    summary = l3_report.summarize(manifest, rows)
    lane = summary["by_subset_driver_engine"]["l3.apps/cdp_use/moli"]
    assert lane["perf"]["wall_time_median_ms"] == 1000
    assert lane["perf"]["attempt_duration_median_ms"] == 4000
    assert lane["perf"]["harness_overhead_median_ms"] == 3000
    assert lane["failures"] == {"timeout/l3_oracle": 1}


def test_empty_match_cannot_witness_positive_receipt(tmp_path):
    spec = demo()
    spec["success"] = [{"kind": "record_exists", "name": "junk", "collection": "events", "where": {}}]
    assert any("positive server receipt" in error for error in l3.validate_episode(spec))
    spec["success"][0]["where"] = {"action": "accepted"}
    assert l3.validate_episode(spec) == []
    spec["success"].append({"kind": "record_count", "name": "unconstrained", "collection": "events", "where": {}, "equals": 1})
    spec["subset"] = "l3.miniwob"
    spec["episode_id"] = "unregistered"
    with pytest.raises(ValueError, match="unregistered L3 state handler"):
        l3.prepare_attempt(spec, EpisodeStore(tmp_path), "unowned")


def test_archive_digest_is_streamed_cached_and_invalidated_by_file_change(tmp_path):
    path = tmp_path / "archive"
    path.write_bytes(b"a" * (2 * 1024 * 1024))
    l3._file_digest.cache_clear()
    assert l3.file_digest(path) == hashlib.sha256(path.read_bytes()).hexdigest()
    assert l3.file_digest(path) == l3.file_digest(path)
    assert l3._file_digest.cache_info().misses == 1
    path.write_bytes(b"new")
    assert l3.file_digest(path) == hashlib.sha256(b"new").hexdigest()
    assert l3._file_digest.cache_info().misses == 2


def test_discard_releases_scope_and_subset_state(tmp_path):
    store = EpisodeStore(tmp_path)
    store.begin("once", "generic", "fixed", subset="l3.apps")
    store.request("POST", "events", "once", {"action": "accepted"})
    receipt = store.state("once")
    store.discard("once")
    assert store.state("once") is None
    assert not store._states and not store._subsets
    assert receipt["events"] == [{"action": "accepted", "sequence": 1}]


def test_pinned_playwright_yaml_module_resolves_and_missing_module_is_infra(tmp_path):
    script = """
      const {snapshotNodes,runOracle}=require('./runner/scripts/lib/l3_oracle');
      const fs=require('fs'),Module=require('module');
      const p=JSON.parse(fs.readFileSync(0,'utf8'));
      const version=require('playwright-core/package.json').version;
      const resolved=require.resolve('playwright-core/lib/utilsBundle');
      const load=Module._load;
      Module._load=function(name,...args){if(name==='playwright-core/lib/utilsBundle')throw Error('missing');return load.call(this,name,...args)};
      runOracle({protocol:'l3_oracle/1',step_timeout_ms:100,diagnostics:{},perf:{}},[{op:'observe'}],{
        start:async()=>{},observe:async()=>({raw:'aria',nodes:snapshotNodes('- heading "Ready"','playwright')})
      },p.dir,performance.now()+500).then(result=>process.stdout.write(JSON.stringify({version,resolved,result})));
    """
    proc = subprocess.run(["node", "-e", script], cwd=pathlib.Path(__file__).resolve().parents[1],
                          input=json.dumps({"dir": str(tmp_path)}), capture_output=True, text=True, timeout=10)
    assert proc.returncode == 0, proc.stderr
    result = json.loads(proc.stdout)
    assert result["version"] == "1.61.1"
    assert result["result"]["oracle_break"]["failure_class"] == "infra"
    assert "1.61.1" in result["result"]["oracle_break"]["detail"]


@pytest.mark.parametrize("engine", ["chrome", "moli", "lightpanda", "obscura", "kitesurf"])
def test_every_engine_launch_receives_fresh_storage_and_home(tmp_path, monkeypatch, engine):
    import sys
    binary = tmp_path / "fake-engine"
    binary.write_text("#!" + sys.executable + "\n" + '''
import http.server,json,os,pathlib,sys
args=sys.argv[1:]
port=int(next((x.split('=',1)[1] for x in args if x.startswith('--remote-debugging-port=')), '0'))
if not port: port=int(args[args.index('--port')+1])
profile=pathlib.Path(os.environ['HOME'])
for flag in ('--profile-dir','--storage-dir'):
    if flag in args: profile=pathlib.Path(args[args.index(flag)+1])
for arg in args:
    if arg.startswith('--user-data-dir='): profile=pathlib.Path(arg.split('=',1)[1])
profile.mkdir(parents=True,exist_ok=True)
marker=profile/'probe-storage';old=marker.exists();marker.write_text('stored')
class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body=json.dumps({'Browser':'Probe/1','old_storage':old,'home':os.environ['HOME'],
                         'cwd':os.getcwd(),'profile':str(profile),'argv':args}).encode()
        self.send_response(200);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
    def log_message(self,*args): pass
http.server.HTTPServer(('127.0.0.1',port),Handler).serve_forever()
''')
    binary.chmod(0o755)
    monkeypatch.setitem(run.ENGINE_DEFS[engine], "binary", binary)
    manager = run.BrowserManager(dynamic_ports=True)
    monkeypatch.setattr(manager, "_warm_up", lambda browser: None)
    try:
        first = manager.launch(engine, fresh=True)
        first_root = pathlib.Path(first.l3_storage["root"])
        first_home = first.version_info["home"]
        second = manager.launch(engine, fresh=True)
        assert not first.version_info["old_storage"] and not second.version_info["old_storage"]
        assert first.process.pid != second.process.pid
        assert first_home != second.version_info["home"]
        assert second.version_info["home"] != str(pathlib.Path.home())
        assert second.version_info["cwd"] == second.l3_storage["root"]
        assert not first_root.exists()
        assert manager.launch(engine).process.pid == second.process.pid
        assert run.engine_provenance(second)["l3_storage"]["supported"]
    finally:
        manager.close_all()


def test_legacy_fixture_paths_do_not_import_l3_servers(fixture_server, tmp_path):
    root = tmp_path / "fixtures"
    broken = root / "l3/broken/server.py"
    broken.parent.mkdir(parents=True)
    broken.write_text("raise RuntimeError('must stay lazy')\n")
    server = fixture_server(root)
    assert server._l3 is None
    import urllib.request
    with urllib.request.urlopen(server.base_url + "/favicon.ico", timeout=2) as response:
        assert response.status == 204
    assert server._l3 is None
    with pytest.raises(RuntimeError, match="must stay lazy"):
        server.l3


def test_l3_serves_same_fixture_on_both_loopback_families(fixture_server):
    import urllib.request
    server = fixture_server(run.BENCH_ROOT / "fixtures")
    server.l3  # L3 opts into the second loopback listener.
    port = server.server.server_address[1]
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    bodies = []
    for host in ("127.0.0.1", "[::1]"):
        with opener.open(f"http://{host}:{port}/fixtures/l3/apps/core_frame_child.html", timeout=2) as response:
            bodies.append(response.read())
    assert bodies[0] == bodies[1] and b"Same-origin" in bodies[0]


def test_bad_l3_registry_keeps_all_legacy_validation_results(tmp_path, monkeypatch):
    spec = json.loads(run.DEFAULT_MANIFEST.read_text())
    spec["layers"][2]["subsets"][0]["chrome_gate"] = "off"
    original = run.load_json
    monkeypatch.setattr(run, "load_json", lambda path: copy.deepcopy(spec) if path == run.DEFAULT_MANIFEST else original(path))
    _, tasks, errors = run.validate_manifest(run.DEFAULT_MANIFEST)
    assert any("L3" in error for error in errors)
    assert len(tasks) == 1928 and {task.layer for task in tasks} == {"L1", "L2"}


def test_validate_task_uses_explicit_bench_root_at_arbitrary_path_depth(tmp_path):
    spec = demo()
    spec["env"]["url"] = "/fixtures/l3/apps/demo_checkout.html"
    fixture = tmp_path / "fixtures/l3/apps/demo_checkout.html"
    fixture.parent.mkdir(parents=True)
    fixture.write_text("fixture")
    path = tmp_path / "nonstandard" / "apps_demo_checkout.episode.json"
    path.parent.mkdir()
    path.write_text(json.dumps(spec))
    task = run.task_to_resolved(path, l3.expand_episode(spec)[0], {"chrome_gate": "required"})
    assert run.validate_task(task, {"chrome_gate": "required"}, tmp_path) == []


def test_external_relative_engine_paths_are_l3_only_and_fail_closed(tmp_path, monkeypatch):
    selection = tmp_path / "build_artifacts/active-set.json"
    selection.parent.mkdir()
    selection.write_text(json.dumps({"engines": {"chrome": {"binary": "build_artifacts/missing"}}}))
    monkeypatch.setattr(run, "ACTIVE_ENGINE_SET_PATH", selection)
    monkeypatch.setitem(run.ENGINE_DEFS, "chrome", dict(run.ENGINE_DEFS["chrome"]))
    run.apply_active_engine_set()
    assert run.ENGINE_DEFS["chrome"]["binary"] == run.REPO_ROOT / "build_artifacts/missing"
    with pytest.raises(RuntimeError, match="external L3 engine set.*missing file"):
        run.apply_active_engine_set(l3=True)


def test_all_five_engines_are_eligible_only_for_the_l3_comparison():
    _, tasks = run.expand_tasks(run.DEFAULT_MANIFEST, requested_tasks=["l3_apps_demo_checkout__playwright"])
    suite = {"fallback_allowed": False}
    assert run.score_eligible_for_run(suite, tasks, list(run.KNOWN_ENGINES), None, False, "independent") == (True, [])
    _, legacy = run.expand_tasks(run.DEFAULT_MANIFEST, requested_layers=["L1"])
    assert "partial engine set" in run.score_eligible_for_run(suite, legacy[:1], list(run.KNOWN_ENGINES), None, False, "independent")[1]

def test_playwright_reobserves_a_named_control_until_native_ref_is_available(tmp_path):
    script = """
      const {runOracle}=require('./runner/scripts/lib/l3_oracle');
      const {playwrightHooks}=require('./runner/scripts/lib/l3_drivers');
      const p=JSON.parse(require('fs').readFileSync(0,'utf8'));let snapshots=0,inputs=0;const locators=[];
      const handle={ownerFrame:async()=>null,isEnabled:async()=>true,scrollIntoViewIfNeeded:async()=>{},dispose:async()=>{},
        evaluate:async()=>({ready:'complete',enabled:true,visible:true,hit:true,box:[0,0,30,20]}),click:async()=>inputs++};
      const page={goto:async()=>{},ariaSnapshot:async()=>++snapshots<3?'- button "Submit"':'- button "Submit" [ref=e9]',
        locator:ref=>{locators.push(ref);return {elementHandle:async()=>handle}}};
      runOracle({protocol:'l3_oracle/1',step_timeout_ms:5000,diagnostics:{},perf:{}},
        [{op:'click',target:{role:'button',name:'Submit'}}],playwrightHooks({},async()=>page,'http://fixture'),p.dir,
        performance.now()+10000).then(result=>process.stdout.write(JSON.stringify({result,snapshots,inputs,locators})));
    """
    proc = subprocess.run(['node', '-e', script], cwd=pathlib.Path(__file__).resolve().parents[1],
                          input=json.dumps({'dir':str(tmp_path)}), text=True, capture_output=True, timeout=20)
    assert proc.returncode == 0, proc.stderr
    result = json.loads(proc.stdout)
    assert result['result']['oracle_break'] is None
    assert result['inputs'] == 1 and result['snapshots'] >= 4
    assert result['locators'] == ['aria-ref=e9', 'aria-ref=e9']


def test_l3_connection_breaks_are_not_misattributed_to_server_state():
    grader = {"ok": False, "failure": {"class": "cdp_semantic", "origin": "l3_state"}}
    result = l3.oracle_verdict(grader, {"connect_error": "Protocol method not found"})
    assert result["status"] == "unsupported" and result["failure"]["origin"] == "l3_connect"
    assert result["failure"]["class"] == "engine_unsupported"
    result = l3.oracle_verdict(grader, {"connect_error": "connection timed out"})
    assert result["status"] == "timeout" and result["failure"]["origin"] == "l3_connect"
    result = l3.oracle_verdict(grader, {"oracle_break": {"index": 1, "op": "click", "detail": "No node with given id found"}})
    assert result["status"] == "fail" and result["failure"]["origin"] == "l3_oracle"


def test_fresh_l3_engine_switch_releases_the_previous_engine(monkeypatch):
    from types import SimpleNamespace
    manager = run.BrowserManager()
    killed = []
    old = SimpleNamespace(process="old-process", cgroup=None, l3_storage=None)
    manager.processes["chrome"] = old
    monkeypatch.setattr(manager, "_kill_process", lambda process: killed.append(process))
    monkeypatch.setattr(manager, "_launch_locked", lambda engine, profile: SimpleNamespace(engine=engine))
    assert manager.launch("moli", fresh=True).engine == "moli"
    assert killed == ["old-process"] and not manager.processes
    manager.processes["chrome"] = old
    manager.launch("moli")  # The pure legacy pooled path leaves it alive.
    assert killed == ["old-process"] and manager.processes["chrome"] is old


def test_l3_bindings_do_not_use_the_frozen_legacy_browser_catalog(monkeypatch):
    _, tasks = run.expand_tasks(run.DEFAULT_MANIFEST, requested_tasks=["l3_apps_demo_checkout__cdp_use"])
    def unexpected():
        raise AssertionError("L3 must use its bound native adapter")
    monkeypatch.setattr(run.binding_catalog, "load_catalog", unexpected)
    assert run.resolve_unavailable_runtime_bindings(tasks, list(run.KNOWN_ENGINES)) == {}
    _, legacy = run.expand_tasks(run.DEFAULT_MANIFEST, requested_layers=["L1"])
    legacy = [t for t in legacy if t.driver.get("kind") in run.CATALOG_DRIVER_BY_TASK_KIND][:1]
    with pytest.raises(AssertionError, match="bound native adapter"):
        run.resolve_unavailable_runtime_bindings(legacy, ["chrome"])


@pytest.mark.parametrize("value", ["Native/1.0", None])
def test_l3_native_identity_reference_uses_verified_endpoint_and_cleans_up(tmp_path, monkeypatch, value):
    calls = []
    class Client:
        def command(self, method, params, session_id=None):
            calls.append((method, params, session_id))
            return {"result": {"value": value}}
        def close(self):
            calls.append(("close",))
    browser = object()
    def page(actual, path, timeout_s):
        assert actual is browser and path == tmp_path / "reference.jsonl"
        assert timeout_s == 3
        return Client(), "native-session", "probe-target"
    monkeypatch.setattr(run, "open_page_session", page)
    assert run.l3_navigator_identity(browser, tmp_path / "reference.jsonl") == (value or "")
    assert calls[0] == ("Runtime.evaluate", {"expression": "navigator.userAgent", "returnByValue": True}, "native-session")
    assert calls[1] == ("Target.closeTarget", {"targetId": "probe-target"}, None)
    assert calls[-1] == ("close",)


def test_native_readiness_does_not_reuse_an_old_box_after_a_different_target(tmp_path):
    script = """
      const {agentBrowserHooks}=require('./runner/scripts/lib/l3_drivers');
      const positions=[5,6,6,6,20,21,21,21,5,6,6,6];
      const calls=[];const command=async args=>{calls.push(args);
        if(args[0]==='is')return {data:{[args[1]]:true}};
        if(args[0]==='get')return {data:{x:positions.shift(),y:10,width:30,height:20}};
        return {data:{}};};
      const hooks=agentBrowserHooks(command,null,'http://fixture');const budget={remaining:()=>1000};
      (async()=>{const ready=[];for(const ref of ['@e1','@e1','@e2','@e2','@e1','@e1'])
        ready.push(Boolean(await hooks.actionable({ref},budget,{op:'click'})));
        process.stdout.write(JSON.stringify({ready,calls}));})();
    """
    proc = subprocess.run(['node','-e',script], cwd=pathlib.Path(__file__).resolve().parents[1], capture_output=True,text=True,timeout=20)
    assert proc.returncode == 0, proc.stderr
    result = json.loads(proc.stdout)
    assert result['ready'] == [False,True,False,True,False,True]
    assert [args[2] for args in result['calls'] if args[:2] == ['get', 'box']] == [
        '@e1', '@e1', '@e1', '@e1', '@e2', '@e2', '@e2', '@e2', '@e1', '@e1', '@e1', '@e1']
    assert not any(args[0] == 'click' for args in result['calls'])


def test_fixture_listener_backlog_changes_only_when_l3_is_activated(tmp_path):
    import http.server
    server = run.FixtureServer(tmp_path / 'fixtures')
    server.start()
    try:
        assert server.server.request_queue_size == http.server.ThreadingHTTPServer.request_queue_size
        assert server._l3 is None
        server.l3
        assert server.server.request_queue_size == 256
        assert server._l3_ipv6_server.request_queue_size == 256
    finally:
        server.stop()


@pytest.mark.parametrize("detail", [
    "DOM.getNodeForLocation: {'code': -32601, 'message': \"'DOM.getNodeForLocation' wasn't found\"}",
    'Protocol error: {"code": -32601, "message": "method missing"}',
    "Protocol error: \"DOM.getNodeForLocation\" wasn't found",
])
def test_native_method_not_found_code_is_unsupported(detail):
    grader = {"ok": False, "failure": {"class": "cdp_semantic", "origin": "l3_state"}}
    result = l3.oracle_verdict(grader, {"oracle_break": {"index": 0, "op": "click", "detail": detail}})
    assert result["status"] == "unsupported"
    assert result["failure"]["class"] == "engine_unsupported"
    assert result["failure"]["origin"] == "l3_oracle"


def test_agent_browser_resolves_refs_only_after_native_document_load(tmp_path):
    script = """
      const {agentBrowserHooks}=require('./runner/scripts/lib/l3_drivers');
      let initialized=false,clicks=0,reads=0;const calls=[];
      const command=async(args,remaining)=>{calls.push({args,remaining});
        if(args[0]==='eval'){initialized=++reads>1;return {data:{result:initialized?'complete':'loading'}};}
        if(args[0]==='snapshot')return {data:{snapshot:'- link "Article" [ref=e1]'}};
        if(args[0]==='click'){if(!initialized)throw Error('navigation handler not installed');clicks++;return {data:{}};}
        return {data:{}};};
      const hooks=agentBrowserHooks(command,null,'http://fixture');const budget={remaining:()=>700};
      (async()=>{const loading=await hooks.observe(budget);if(loading.nodes.length)throw Error('premature refs');
        const observed=await hooks.observe(budget);
        await hooks.act({op:'click'},observed.nodes[0],budget);
        process.stdout.write(JSON.stringify({initialized,clicks,calls}));})();
    """
    proc = subprocess.run(['node','-e',script], cwd=pathlib.Path(__file__).resolve().parents[1],
                          capture_output=True,text=True,timeout=10)
    assert proc.returncode == 0, proc.stderr
    result = json.loads(proc.stdout)
    assert result['initialized'] and result['clicks'] == 1
    assert result['calls'][0] == {'args':['eval','document.readyState'],'remaining':700}
    assert result['calls'][1]['args'] == ['eval','document.readyState']
    assert result['calls'][2]['args'] == ['snapshot']


def test_agent_browser_refreshes_missing_context_only_for_read_only_observations(tmp_path):
    script = """
      const {agentBrowserHooks}=require('./runner/scripts/lib/l3_drivers');let reads=0,clicks=0;
      const command=async args=>{
        if(args[0]==='eval'){if(++reads===1)throw Error('CDP error (Runtime.evaluate): Cannot find default execution context');return {data:{result:'complete'}};}
        if(args[0]==='snapshot')return {data:{snapshot:'- button "Buy" [ref=e3]'}};
        if(args[0]==='click'){clicks++;throw Error('Cannot find default execution context');}
        throw Error('unexpected command');};
      (async()=>{const hooks=agentBrowserHooks(command,null,null);const budget={remaining:()=>400};
        const pending=await hooks.observe(budget);const observed=await hooks.observe(budget);let error;
        try{await hooks.act({op:'click'},observed.nodes[0],budget);}catch(e){error=e.message;}
        process.stdout.write(JSON.stringify({pending,observed,reads,clicks,error}));})();
    """
    proc = subprocess.run(['node','-e',script], cwd=pathlib.Path(__file__).resolve().parents[1],
                          capture_output=True,text=True,timeout=10)
    assert proc.returncode == 0, proc.stderr
    result = json.loads(proc.stdout)
    assert result['pending']['nodes'] == [] and 'execution context' in result['pending']['raw']['observation_pending']
    assert result['observed']['nodes'][0]['ref'] == '@e3'
    assert result['reads'] == 2 and result['clicks'] == 1
    assert result['error'] == 'Cannot find default execution context'
