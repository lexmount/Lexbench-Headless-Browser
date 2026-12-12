from __future__ import annotations

import asyncio
import json
import pathlib
import shutil
import subprocess
import time

import pytest

from runner.scripts.adapters.l3_oracle import CdpOracle, resolve_target, run_cdp_oracle

ROOT = pathlib.Path(__file__).resolve().parents[1]


def node(script, payload):
    if not shutil.which("node"):
        pytest.skip("Node unavailable")
    result = subprocess.run(["node", "-e", script], input=json.dumps(payload),
                            text=True, capture_output=True, cwd=ROOT, timeout=10)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


@pytest.mark.parametrize("surface,snapshot,identity", [
    ("playwright", '- button "Buy \\"tea\\"" [ref=e3]:\n  - text: Green tea', "ref"),
    ("agent_browser", '- button "Buy \\"tea\\"" [required, ref=e7]', "ref"),
    ("mcp", {"id": "4_7", "role": "button", "name": 'Buy "tea"'}, "uid"),
])
def test_native_snapshot_parsing(surface, snapshot, identity):
    result = node("""
      const {snapshotNodes, resolveTarget} = require('./runner/scripts/lib/l3_oracle');
      const p = JSON.parse(require('fs').readFileSync(0, 'utf8'));
      const nodes = snapshotNodes(p.snapshot, p.surface);
      process.stdout.write(JSON.stringify(resolveTarget(nodes, {role:'button', name:'Buy "tea"'})));
    """, {"surface": surface, "snapshot": snapshot})
    assert result["name"] == 'Buy "tea"'
    assert identity in result


@pytest.mark.parametrize("name,suffix", [
    (r"Sample C:\products\new", ''),
    ('Buy "tea"', ' disableable disabled'),
    ('A "quoted" name with \\literal', ' level="2"'),
    ('Name ending in "', ' url="http://127.0.0.1/item"'),
])
def test_mcp_structured_names_keep_raw_quotes_and_backslashes(name, suffix):
    out = node("""
      const {snapshotNodes,resolveTarget}=require('./runner/scripts/lib/l3_oracle');
      const p=JSON.parse(require('fs').readFileSync(0,'utf8'));
      process.stdout.write(JSON.stringify(resolveTarget(snapshotNodes(p.raw,'mcp'),{role:'button',name:p.name})));
    """, {"raw": {"id": "4_7", "role": "button", "name": name}, "name": name})
    assert out["name"] == name
    assert out["uid"] == "4_7"


def test_target_resolution_is_exact_and_ambiguity_is_not_first_match():
    nodes = [{"role": "button", "name": "Buy", "text": "Green tea", "ref": "e1"},
             {"role": "button", "name": "Buy", "text": "Black tea", "ref": "e2"}]
    with pytest.raises(RuntimeError, match="ambiguous"):
        resolve_target(nodes, {"role": "button", "name": "Buy"})
    assert resolve_target(nodes, {"role": "button", "name": "Buy", "nth": 1})["ref"] == "e2"
    assert resolve_target(nodes, {"role": "button", "name": "Buy", "text": "Green"})["ref"] == "e1"
    assert resolve_target(nodes, {"role": "button", "name": "buy"}) is None
    assert resolve_target(nodes, {"role": "button", "name": "Buy", "nth": 2}) is None


def test_js_native_driver_budgets_are_positive_integer_milliseconds(tmp_path):
    result = node("""
      const {runOracle}=require('./runner/scripts/lib/l3_oracle');
      const p=JSON.parse(require('fs').readFileSync(0,'utf8'));
      const budgets=[];
      const check=b=>{const n=b.remaining();budgets.push(n);if(!Number.isInteger(n)||n<=0)throw Error('invalid native timeout');};
      const hooks={surface:'test',start:async b=>check(b),
        observe:async b=>{check(b);return {raw:'button',nodes:[{role:'button',name:'Go'}]};},
        act:async(s,n,b)=>check(b)};
      runOracle({protocol:'l3_oracle/1',step_timeout_ms:100,diagnostics:{},perf:{}},
        [{op:'click',target:{role:'button',name:'Go'}}],hooks,p.dir,performance.now()+1000)
        .then(r=>process.stdout.write(JSON.stringify({r,budgets})));
    """, {"dir": str(tmp_path)})
    assert result["r"]["oracle_break"] is None
    assert len(result["budgets"]) == 3
    assert all(type(value) is int and value > 0 for value in result["budgets"])


def test_mcp_readiness_scrolls_clipped_ancestors_before_click(tmp_path):
    result = node("""
      const {runOracle}=require('./runner/scripts/lib/l3_oracle');
      const {mcpHooks}=require('./runner/scripts/lib/l3_drivers');
      const p=JSON.parse(require('fs').readFileSync(0,'utf8'));
      const calls=[];let scrolled=false,observed=0;
      const hooks=mcpHooks(async(name,args)=>{
        calls.push(name);
        if(name==='take_snapshot'){observed++;return {snapshot:{id:'1_1',role:'button',name:'Buy'}};}
        if(name==='hover')scrolled=true;
      },async()=>({ready:'complete',enabled:true,visible:true,inViewport:true,hit:scrolled,box:[12,187,126,34]}),'http://fixture');
      runOracle({protocol:'l3_oracle/1',step_timeout_ms:500,diagnostics:{},perf:{}},
        [{op:'click',target:{role:'button',name:'Buy'}}],hooks,p.dir,performance.now()+1000)
        .then(r=>process.stdout.write(JSON.stringify({r,calls,observed})));
    """, {"dir": str(tmp_path)})
    assert result["r"]["oracle_break"] is None
    assert result["observed"] >= 3
    assert result["calls"].count("click") == 1
    assert result["calls"].index("hover") < result["calls"].index("click")


def test_js_interpreter_reobserves_and_stops_at_first_break(tmp_path):
    out = node("""
      const {runOracle} = require('./runner/scripts/lib/l3_oracle');
      const p = JSON.parse(require('fs').readFileSync(0, 'utf8'));
      let count = 0; const actions = [];
      const hooks = {surface:'native-test', start:async()=>{},
        observe:async()=>({raw:`snapshot-${++count}`,nodes:[{role:'button',name:'Buy',ref:`@e${count}`}]}),
        act:async(step,n)=>actions.push(n.ref),reward:async()=>1};
      runOracle(p.config,p.steps,hooks,p.dir,performance.now()+1000).then(r=>process.stdout.write(JSON.stringify({r,actions})));
    """, {"dir": str(tmp_path), "config": {"protocol": "l3_oracle/1", "step_timeout_ms": 100,
            "diagnostics": {"in_page_reward": "reward"}, "perf": {"step_latency": True, "wall_time": True}},
            "steps": [{"op": "click", "target": {"role": "button", "name": "Buy"}},
                      {"op": "click", "target": {"role": "button", "name": "Buy"}},
                      {"op": "assert_observed", "target": {"role": "button", "name": "Gone"}},
                      {"op": "click", "target": {"role": "button", "name": "Buy"}}]})
    assert out["actions"] == ["@e1", "@e2"]
    assert out["r"]["oracle_break"]["index"] == 2
    assert out["r"]["step_results"][3]["skipped"]
    assert out["r"]["in_page_reward"] == 1
    assert all(r["latency_ms"] >= 0 for r in out["r"]["step_results"] if not r.get("skipped"))
    assert "latency_ms" not in out["r"]["step_results"][3]
    assert len((tmp_path / "oracle.jsonl").read_text().splitlines()) == 4


def test_js_wait_is_bounded_and_never_acts_without_observation(tmp_path):
    out = node("""
      const {runOracle} = require('./runner/scripts/lib/l3_oracle');
      const p = JSON.parse(require('fs').readFileSync(0, 'utf8'));
      runOracle({protocol:'l3_oracle/1',step_timeout_ms:30,diagnostics:{},perf:{}},
       [{op:'click',target:{role:'button',name:'Absent'}}],
       {start:async()=>{},observe:async()=>({raw:'empty',nodes:[]}),act:async()=>{throw Error('must not act')}},
       p.dir,performance.now()+1000).then(r=>process.stdout.write(JSON.stringify(r)));
    """, {"dir": str(tmp_path)})
    assert "timeout" in out["oracle_break"]["detail"]
    assert "latency_ms" not in out["step_results"][0]


def test_js_delayed_observation_cannot_act_after_timeout(tmp_path):
    out = node("""
      const {runOracle} = require('./runner/scripts/lib/l3_oracle');
      const p = JSON.parse(require('fs').readFileSync(0, 'utf8')); let acts=0;
      (async()=>{
        const r=await runOracle({protocol:'l3_oracle/1',step_timeout_ms:10,diagnostics:{},perf:{}},
          [{op:'click',target:{role:'button',name:'Buy'}}],
          {start:async()=>{},observe:async()=>{await new Promise(r=>setTimeout(r,40));return {raw:'late',nodes:[{role:'button',name:'Buy'}]}},act:async()=>acts++},
          p.dir,performance.now()+1000);
        await new Promise(r=>setTimeout(r,80)); process.stdout.write(JSON.stringify({r,acts}));
      })();
    """, {"dir": str(tmp_path)})
    assert out["r"]["oracle_break"]["index"] == 0
    assert out["acts"] == 0


def test_js_observation_and_action_share_one_monotonic_step_budget(tmp_path):
    out = node("""
      const {runOracle}=require('./runner/scripts/lib/l3_oracle');
      const p=JSON.parse(require('fs').readFileSync(0,'utf8'));
      let now=0,remaining;Object.defineProperty(performance,"now",{value:()=>now});
      (async()=>{const r=await runOracle({protocol:'l3_oracle/1',step_timeout_ms:100,diagnostics:{},perf:{}},
        [{op:'click',target:{role:'button',name:'Buy'}}],{
          start:async()=>{},observe:async()=>{now+=60;return {raw:'button',nodes:[{role:'button',name:'Buy'}]};},
          act:async(s,n,b)=>{remaining=b.remaining();now+=60;}},p.dir,performance.now()+2000);
        process.stdout.write(JSON.stringify({r,remaining}));})();
    """, {"dir": str(tmp_path)})
    assert out["r"]["oracle_break"]["index"] == 0
    assert "timeout" in out["r"]["oracle_break"]["detail"]
    assert 0 < out["remaining"] < 60
    assert isinstance(out["remaining"], int)


def test_js_missing_click_ack_stops_later_input_within_the_same_step(tmp_path):
    out = node("""
      const {runOracle}=require('./runner/scripts/lib/l3_oracle');
      const p=JSON.parse(require('fs').readFileSync(0,'utf8'));let acts=0;
      (async()=>{const r=await runOracle({protocol:'l3_oracle/1',step_timeout_ms:60,diagnostics:{},perf:{}},
        [{op:'click',target:{role:'button',name:'Submit'},ack:{role:'status',name:'Accepted'}},
         {op:'click',target:{role:'button',name:'Submit'}}],{
          start:async()=>{},observe:async()=>({raw:'unacknowledged',nodes:[{role:'button',name:'Submit'}]}),
          act:async()=>{acts++;}},p.dir,performance.now()+2000);
        process.stdout.write(JSON.stringify({r,acts}));})();
    """, {"dir": str(tmp_path)})
    assert out["acts"] == 1
    assert out["r"]["oracle_break"]["index"] == 0
    assert out["r"]["step_results"][0]["ack_observation"]["sha256"] == __import__("hashlib").sha256(json.dumps("unacknowledged").encode()).hexdigest()
    assert out["r"]["step_results"][1]["skipped"]


def test_js_multi_command_action_stops_when_its_budget_expires(tmp_path):
    out = node("""
      const {runOracle} = require('./runner/scripts/lib/l3_oracle');
      const {agentBrowserHooks}=require('./runner/scripts/lib/l3_drivers');
      const p=JSON.parse(require('fs').readFileSync(0,'utf8')); const commands=[];
      const command=async args=>{commands.push(args[0]);if(args[0]==='eval')return {data:{result:'complete'}};if(args[0]==='focus') await new Promise(r=>setTimeout(r,140));return {data:{visible:true,enabled:true,x:0,y:0,width:20,height:20,snapshot:'- textbox "Query" [ref=e1]'}};};
      (async()=>{const r=await runOracle({protocol:'l3_oracle/1',step_timeout_ms:100,diagnostics:{},perf:{}},
        [{op:'press',target:{role:'textbox',name:'Query'},key:'Enter'}],agentBrowserHooks(command,async()=>null,'http://127.0.0.1/'),p.dir,performance.now()+1000);
        await new Promise(r=>setTimeout(r,180));process.stdout.write(JSON.stringify({r,commands}));})();
    """, {"dir": str(tmp_path)})
    assert "focus" in out["commands"] and "press" not in out["commands"]
    assert out["r"]["oracle_break"]["index"] == 0


def test_js_timeout_aborts_pending_input_and_skips_reward(tmp_path):
    out = node("""
      const {runOracle}=require('./runner/scripts/lib/l3_oracle');
      const p=JSON.parse(require('fs').readFileSync(0,'utf8'));let stopped=false,acts=0,rewards=0;
      (async()=>{const r=await runOracle({protocol:'l3_oracle/1',step_timeout_ms:10,diagnostics:{in_page_reward:'reward'},perf:{}},
        [{op:'click',target:{role:'button',name:'Buy'}}],{
          start:async()=>{},observe:async()=>({raw:'button',nodes:[{role:'button',name:'Buy'}]}),
          act:async()=>{await new Promise(r=>setTimeout(r,40));if(!stopped)acts++;},
          abort:()=>{stopped=true;},reward:async()=>{rewards++;return 1;}},p.dir,performance.now()+1000);
        await new Promise(r=>setTimeout(r,80));process.stdout.write(JSON.stringify({r,stopped,acts,rewards}));})();
    """, {"dir": str(tmp_path)})
    assert out["stopped"] and out["acts"] == out["rewards"] == 0
    assert out["r"]["in_page_reward"] is None


def test_agent_browser_select_uses_observed_option_text_when_value_absent():
    out = node("""
      const {agentBrowserHooks}=require('./runner/scripts/lib/l3_drivers');const calls=[];
      const command=async args=>{calls.push(args);return args[1]==='attr'?{data:{value:null}}:{data:{text:'  Green \\n tea '}};};
      (async()=>{await agentBrowserHooks(command,null,null).act({op:'select',value:'Friendly label'},
        {ref:'@e1',options:[{name:'Friendly label',ref:'@e2'}]},{remaining:()=>1000});process.stdout.write(JSON.stringify(calls));})();
    """, {})
    assert out[-1] == ["select", "@e1", "Green tea"]


class FakeAdapter:
    def __init__(self, tmp_path):
        import time
        from types import SimpleNamespace
        self.calls = []
        self.session_id = "root-session"
        self.created_targets = ["root-target"]
        self.client = SimpleNamespace(register=SimpleNamespace(Target=SimpleNamespace(
            attachedToTarget=lambda callback: None, detachedFromTarget=lambda callback: None),
            Page=SimpleNamespace(frameNavigated=lambda callback: None)))
        self.artifact_dir = tmp_path
        self.budget_deadline = time.monotonic() + 2
        self.fixture_url = "http://127.0.0.1/fixtures/l3/demo"
        self.payload = {"oracle": {"protocol": "l3_oracle/1", "step_timeout_ms": 100,
                        "diagnostics": {"in_page_reward": None}, "perf": {"step_latency": True, "wall_time": True}},
                        "steps": [{"op": "click", "target": {"role": "button", "name": "Buy"}}]}

    @staticmethod
    def ax_value(value):
        return value.get("value", "") if isinstance(value, dict) else ""

    async def full_ax_tree(self):
        return [{"nodeId": "1", "backendDOMNodeId": 7, "role": {"value": "button"}, "name": {"value": "Buy"}}]

    async def ensure_session(self):
        return "session"

    async def navigate_and_settle(self, url, timeout):
        pass

    async def send(self, method, params=None, **kwargs):
        self.calls.append((method, params))
        if method == "Page.getFrameTree":
            return {"frameTree": {"frame": {"id": "root-target"}}}
        if method == "Accessibility.getFullAXTree":
            return {"nodes": await self.full_ax_tree()}
        if method == "DOM.getContentQuads":
            return {"quads": [[90, 70, 110, 70, 110, 90, 90, 90]]}
        if method == "Page.getLayoutMetrics":
            return {"cssLayoutViewport": {"pageX": 0, "pageY": 0, "clientWidth": 200, "clientHeight": 200}}
        if method == "DOM.getNodeForLocation":
            return {"backendNodeId": 7}
        if method == "DOM.getDocument":
            return {"root": {"backendNodeId": 7, "localName": "button"}}
        if method == "DOM.resolveNode":
            return {"object": {"objectId": "observed-7"}}
        if method == "Runtime.callFunctionOn":
            if params.get('functionDeclaration') == 'function() { return this.ownerDocument.readyState; }':
                return {"result": {"value": "complete"}}
            return {"result": {"value": {"x": 100, "y": 80, "ready": "complete", "box": [90, 70, 20, 20], "enabled": True, "visible": True, "hit": True}}}
        return {}


def test_cdp_input_uses_observed_backend_identity(tmp_path):
    adapter = FakeAdapter(tmp_path)
    out = asyncio.run(run_cdp_oracle(adapter))
    assert out["oracle_break"] is None
    assert ("DOM.resolveNode", {"backendNodeId": 7}) in adapter.calls
    assert [p["type"] for m, p in adapter.calls if m == "Input.dispatchMouseEvent"] == ["mouseMoved", "mousePressed", "mouseReleased"]
    assert out["step_results"][0]["resolved"]["backendDOMNodeId"] == 7


def test_cdp_waits_for_loaded_stable_layout_before_native_input(tmp_path):
    class MovingAdapter(FakeAdapter):
        samples = 0

        async def send(self, method, params=None, **kwargs):
            if method == "Runtime.callFunctionOn":
                self.samples += 1
                assert not any(m == "Input.dispatchMouseEvent" for m, _ in self.calls)
                point = {"x": 100, "y": 80, "box": [90, 30 if self.samples == 1 else 70, 20, 20],
                         "ready": "loading" if self.samples == 1 else "complete", "enabled": True, "visible": True, "hit": True}
                return {"result": {"value": point}}
            return await super().send(method, params, **kwargs)

    adapter = MovingAdapter(tmp_path)
    adapter.payload["oracle"]["step_timeout_ms"] = 500
    result = asyncio.run(run_cdp_oracle(adapter))
    assert result["oracle_break"] is None
    assert adapter.samples == 3
    presses = [p for m, p in adapter.calls if m == "Input.dispatchMouseEvent"]
    assert presses[1]["buttons"] == 1 and presses[2]["buttons"] == 0
    assert all(p["y"] == 80 for p in presses)


def test_cdp_rescrolls_after_navigation_restores_scroll(tmp_path):
    class RestoredScrollAdapter(FakeAdapter):
        samples = 0
        scrolls = 0

        async def send(self, method, params=None, **kwargs):
            if method == "DOM.scrollIntoViewIfNeeded":
                self.scrolls += 1
            result = await super().send(method, params, **kwargs)
            if method == "Runtime.callFunctionOn":
                self.samples += 1
                if self.samples == 1:
                    result["result"]["value"].update(y=-80, box=[90, -90, 20, 20], hit=False)
            return result

    adapter = RestoredScrollAdapter(tmp_path)
    adapter.payload["oracle"]["step_timeout_ms"] = 500
    result = asyncio.run(run_cdp_oracle(adapter))
    assert result["oracle_break"] is None
    assert adapter.scrolls == 3
    assert adapter.samples == 3


def test_cdp_reobserves_stale_navigation_node_before_sending_input(tmp_path):
    class NavigatingAdapter(FakeAdapter):
        observations = 0

        async def full_ax_tree(self):
            self.observations += 1
            tree = await super().full_ax_tree()
            tree[0]["backendDOMNodeId"] = 6 + min(2, self.observations)
            return tree

        async def send(self, method, params=None, **kwargs):
            if method == "DOM.getDocument":
                return {"root": {"backendNodeId": 6 + min(2, self.observations + 1), "localName": "button"}}
            if method == "DOM.getNodeForLocation":
                return {"backendNodeId": 6 + min(2, self.observations)}
            if method == "DOM.scrollIntoViewIfNeeded" and self.observations == 1:
                raise RuntimeError("DOM.scrollIntoViewIfNeeded: Node does not have a layout object")
            return await super().send(method, params, **kwargs)

    adapter = NavigatingAdapter(tmp_path)
    out = asyncio.run(run_cdp_oracle(adapter))
    assert out["oracle_break"] is None
    assert adapter.observations == 2
    assert [p["backendNodeId"] for m, p in adapter.calls if m == "DOM.resolveNode"] == [8, 8]
    assert len([m for m, _ in adapter.calls if m == "Input.dispatchMouseEvent"]) == 3


def test_cdp_snapshot_excludes_ax_nodes_from_the_previous_document(tmp_path):
    class NewDocumentAdapter(FakeAdapter):
        async def send(self, method, params=None, **kwargs):
            if method == "DOM.getDocument":
                return {"root": {"backendNodeId": 99, "localName": "html"}}
            return await super().send(method, params, **kwargs)

    async def observe():
        oracle = CdpOracle(NewDocumentAdapter(tmp_path))
        await oracle.frames.start()
        return await oracle.observe()
    assert asyncio.run(observe())["nodes"] == []


def test_cdp_reobserves_focus_invalidated_by_navigation_before_fill(tmp_path):
    class FocusAdapter(FakeAdapter):
        focuses = 0

        async def send(self, method, params=None, **kwargs):
            if method == "DOM.focus":
                self.focuses += 1
                if self.focuses == 1:
                    raise RuntimeError("DOM.focus: Element is not focusable")
            return await super().send(method, params, **kwargs)

    adapter = FocusAdapter(tmp_path)
    adapter.payload['oracle']['step_timeout_ms'] = 500
    adapter.payload["steps"] = [{"op": "fill", "target": {"role": "button", "name": "Buy"}, "value": "once"}]
    result = asyncio.run(run_cdp_oracle(adapter))
    assert result["oracle_break"] is None
    assert adapter.focuses == 2
    assert [p["text"] for m, p in adapter.calls if m == "Input.insertText"] == ["once"]


def test_cdp_missing_click_ack_never_starts_later_input(tmp_path):
    adapter = FakeAdapter(tmp_path)
    click = adapter.payload["steps"][0]
    click["ack"] = {"role": "status", "name": "Accepted"}
    adapter.payload["steps"].append({"op": "click", "target": {"role": "button", "name": "Buy"}})
    result = asyncio.run(run_cdp_oracle(adapter))
    assert result["oracle_break"]["index"] == 0
    assert result["step_results"][1]["skipped"]
    assert "ack_observation" in result["step_results"][0]
    assert len([m for m, _ in adapter.calls if m == "Input.dispatchMouseEvent"]) == 3


def test_cdp_missing_target_never_becomes_a_selector(tmp_path):
    adapter = FakeAdapter(tmp_path)
    adapter.payload["steps"][0]["target"]["name"] = "Missing"
    out = asyncio.run(run_cdp_oracle(adapter))
    assert out["oracle_break"]["index"] == 0
    assert not any(method.startswith("Input.") or method == "DOM.resolveNode" for method, _ in adapter.calls)


def test_cdp_native_selection_skips_disabled_options(tmp_path):
    class SelectAdapter(FakeAdapter):
        selected = 0

        async def full_ax_tree(self):
            def n(identity, role, name, children=None, **extra):
                return {"nodeId": identity, "backendDOMNodeId": int(identity), "role": {"value": role},
                        "name": {"value": name}, "childIds": children or [], **extra}
            return [n("7", "combobox", "Color", ["8"], value={"value": ["Red", "Green", "Blue"][self.selected]}),
                    n("8", "MenuListPopup", "", ["13"]),
                    n("13", "generic", "", ["9", "10", "11", "12"], ignored=True),
                    n("9", "option", "Red"), n("10", "option", "Disabled", properties=[{"name": "disabled", "value": {"value": True}}]),
                    n("11", "option", "Green"), n("12", "option", "Blue")]

        async def send(self, method, params=None, **kwargs):
            if method == "Input.dispatchKeyEvent" and params["type"] == "keyDown" and params["key"] == "ArrowDown":
                self.selected += 1
            return await super().send(method, params, **kwargs)

    adapter = SelectAdapter(tmp_path)
    adapter.payload["steps"] = [{"op": "select", "target": {"role": "combobox", "name": "Color"}, "value": "Green"}]
    out = asyncio.run(run_cdp_oracle(adapter))
    assert out["oracle_break"] is None
    assert adapter.selected == 1


@pytest.mark.parametrize("jump", [10**12, -(10**12)])
def test_js_deadlines_ignore_wall_clock_jumps_and_accept_short_budgets(tmp_path, jump):
    out = node("""
      const {runOracle,oracleDeadline}=require('./runner/scripts/lib/l3_oracle');
      const p=JSON.parse(require('fs').readFileSync(0,'utf8'));let acts=0, observations=0;
      const started=performance.now();
      Date.now=()=>p.jump;
      runOracle({protocol:'l3_oracle/1',step_timeout_ms:100,diagnostics:{},perf:{}},
        [{op:'click',target:{role:'button',name:'Buy'}}],{start:async()=>{},
          observe:async()=>({raw:'native',nodes:++observations<2?[]:[{role:'button',name:'Buy'}]}),
          act:async()=>acts++},p.dir,oracleDeadline(200,started))
        .then(r=>process.stdout.write(JSON.stringify({r,acts,elapsed:performance.now()-started})));
    """, {"dir": str(tmp_path), "jump": jump})
    assert out["r"]["oracle_break"] is None and out["acts"] == 1
    assert 30 <= out["elapsed"] < 180


def test_python_short_oracle_budget_keeps_time_for_actions(tmp_path):
    import time
    from runner.scripts.adapters.cdp_use_adapter import Adapter
    adapter = Adapter({"task_url": "http://localhost/", "task_timeout_ms": 200,
                       "artifact_dir": str(tmp_path), "oracle": {"protocol": "l3_oracle/1"}})
    assert 0.15 < adapter.budget_deadline - time.monotonic() <= 0.18


@pytest.mark.parametrize("is_l3", [False, True])
def test_cdp_initial_navigation_accepts_spa_query_normalization_only_for_l3(tmp_path, is_l3):
    from runner.scripts.adapters.cdp_use_adapter import Adapter
    requested = "http://fixture.test/inventory/index.html?session=frozen"
    cases = [
        {"url": requested, "ready": "complete"},
        {"url": requested + "&q=", "ready": "complete"},
        {"url": requested, "ready": "loading"},
        {"url": "about:blank", "ready": "complete"},
        {"url": "http://fixture.test/other.html?session=frozen", "ready": "complete"},
        {"url": "http://other.test/inventory/index.html?session=frozen", "ready": "complete"},
    ]

    class NativeDocumentAdapter(Adapter):
        async def send(self, method, params=None, **kwargs):
            assert method == "Page.navigate" and params == {"url": requested}
            self.navigations += 1
            return {"frameId": "native-frame", "loaderId": "native-loader"}

        async def poll_until(self, expression, timeout_ms, what):
            results = node("""
              const vm=require('vm'),p=JSON.parse(require('fs').readFileSync(0,'utf8'));
              process.stdout.write(JSON.stringify(p.cases.map(c=>vm.runInNewContext(p.expression,
                {location:new URL(c.url),document:{readyState:c.ready}}))));
            """, {"expression": expression, "cases": cases})
            # Legacy intentionally retains its original path/query-only test.
            assert [bool(value) for value in results] == [True, is_l3, False, False, False, not is_l3]
            return results[1 if is_l3 else 0]

    payload = {"task_url": requested, "artifact_dir": str(tmp_path)}
    if is_l3:
        payload["oracle"] = {"protocol": "l3_oracle/1"}
    adapter = NativeDocumentAdapter(payload)
    adapter.navigations = 0
    asyncio.run(adapter.navigate_and_settle(requested, 1000))
    assert adapter.navigations == 1
    if is_l3:
        trace = json.loads(adapter.cdp_path.read_text())
        assert trace["requested_url"] == requested and trace["observed"]["url"] == requested + "&q="
        assert trace["frame_id"] == "native-frame" and trace["loader_id"] == "native-loader"
    else:
        assert not adapter.cdp_path.exists()


def test_pinned_playwright_yaml_scalars_and_keys_keep_native_identities():
    fixture = json.loads((ROOT / "test/fixtures/l3/playwright_snapshot.json").read_text())
    out = node("""
      const {snapshotNodes,resolveTarget}=require('./runner/scripts/lib/l3_oracle');
      const p=JSON.parse(require('fs').readFileSync(0,'utf8'));
      process.stdout.write(JSON.stringify({plain:snapshotNodes(p.default,'playwright'),ai:snapshotNodes(p.ai,'playwright')}));
    """, fixture)
    names = ['Buy: tea', 'Buy #1', 'Buy "tea"', "It's tea: #1", 'Back\\slash', 'Name line', 'Buy: green']
    for surface in out.values():
        assert [n["name"] for n in surface if n["role"] == "button"][:7] == names
    same = [n for n in out["ai"] if n["name"] == "Same"]
    assert [(n["ref"], n["text"].splitlines()[-1]) for n in same] == [("e9", "LAST"), ("e10", "FIRST")]
    assert [(n["name"], n["ref"]) for n in out["ai"] if n["name"].startswith("Slotted")] == [
        ("Slotted right", "e12"), ("Slotted left", "e13")]


def test_playwright_actions_use_observed_refs_even_when_ax_order_differs():
    out = node("""
      const {playwrightHooks}=require('./runner/scripts/lib/l3_drivers');
      const {snapshotNodes,resolveTarget}=require('./runner/scripts/lib/l3_oracle');
      const p=JSON.parse(require('fs').readFileSync(0,'utf8'));const calls=[];
      const page={goto:async()=>{},ariaSnapshot:async()=>p.ai,
        locator:ref=>({elementHandle:async()=>({click:async()=>calls.push(ref),dispose:async()=>{},
          ownerFrame:async()=>null,isEnabled:async()=>true,scrollIntoViewIfNeeded:async()=>{},
          evaluate:async fn=>{if(typeof fn!=='function')throw Error('Expected an element readiness callback');
            return {ready:'complete',enabled:true,visible:true,hit:true,box:[0,0,10,10]};}})})};
      (async()=>{const hooks=playwrightHooks({},async()=>page,'http://localhost/');
        await hooks.start({remaining:()=>1000});const observed=await hooks.observe({remaining:()=>1000});
        for (const target of [{role:'button',name:'Same',text:'LAST'}, {role:'button',name:'Slotted right'}]) {
          const node=resolveTarget(observed.nodes,target);
          const before=calls.length;
          await hooks.actionable(node,{remaining:()=>1000},{op:'click'});
          await hooks.actionable(node,{remaining:()=>1000},{op:'click'});
          if(calls.length!==before)throw Error('Readiness dispatched click input');
          await hooks.act({op:'click'},node,{remaining:()=>1000});
        }
        process.stdout.write(JSON.stringify(calls));})();
    """, json.loads((ROOT / "test/fixtures/l3/playwright_snapshot.json").read_text()))
    assert out == ["aria-ref=e9", "aria-ref=e12"]


def test_native_hover_retries_scrolling_without_click_input_and_respects_budget():
    out = node("""
      const {playwrightHooks}=require('./runner/scripts/lib/l3_drivers');
      let inputs=0;const hits=new Set();
      const page={goto:async()=>{},locator:ref=>({elementHandle:async()=>({
        ownerFrame:async()=>null,isEnabled:async()=>true,scrollIntoViewIfNeeded:async()=>{},
        evaluate:async()=>({ready:'complete',enabled:true,visible:true,hit:hits.has(ref),box:[0,0,30,20]}),
        hover:async options=>{
          await new Promise(resolve=>setTimeout(resolve,Math.min(180,options.timeout)));
          if(options.timeout<180)throw new Error('Timeout during native scroll retry');
          hits.add(ref);
        },click:async()=>inputs++,dispose:async()=>{}})})};
      (async()=>{const hooks=playwrightHooks({},async()=>page,'http://localhost/');
        await hooks.start({remaining:()=>2000});
        await hooks.actionable({ref:'e1'},{remaining:()=>2000},{op:'click'});
        const ready=await hooks.actionable({ref:'e1'},{remaining:()=>2000},{op:'click'});
        const short=await hooks.actionable({ref:'e2'},{remaining:()=>50},{op:'click'});
        process.stdout.write(JSON.stringify({ready,short,inputs}));})();
    """, {})
    assert out == {"ready": True, "short": False, "inputs": 0}


def test_playwright_native_scroll_can_finish_throttled_frame_stability_within_step_budget():
    out = node("""
      const {playwrightHooks}=require('./runner/scripts/lib/l3_drivers');
      let inputs=0;
      const page={goto:async()=>{},locator:()=>({elementHandle:async()=>({
        ownerFrame:async()=>null,isEnabled:async()=>true,
        scrollIntoViewIfNeeded:async options=>{
          await new Promise(resolve=>setTimeout(resolve,Math.min(180,options.timeout)));
          if(options.timeout<180)throw new Error('Timeout waiting for stable child frame');
        },
        evaluate:async()=>({ready:'complete',enabled:true,visible:true,hit:true,box:[0,0,30,20]}),
        click:async()=>inputs++,dispose:async()=>{}})})};
      (async()=>{const hooks=playwrightHooks({},async()=>page,'http://localhost/');
        const budget={remaining:()=>2000};await hooks.start(budget);
        await hooks.actionable({ref:'f1e5'},budget,{op:'click'});
        const ready=await hooks.actionable({ref:'f1e5'},budget,{op:'click'});
        const target={ref:'f1e6'};
        const short=await hooks.actionable(target,{remaining:()=>50},{op:'click'});
        process.stdout.write(JSON.stringify({ready,short,inputs,error:target.actionability_error}));})();
    """, {})
    assert out == {"ready": True, "short": False, "inputs": 0,
                   "error": "Timeout waiting for stable child frame"}


def test_playwright_scroll_reveals_native_frame_ancestors_before_observed_control():
    out = node("""
      const {playwrightHooks}=require('./runner/scripts/lib/l3_drivers');
      const calls=[];let outerVisible=false,innerVisible=false,inputs=0;
      const root={parentFrame:()=>null};
      const outer={parentFrame:()=>root,frameElement:async()=>({
        scrollIntoViewIfNeeded:async()=>{calls.push('outer');outerVisible=true;},
        dispose:async()=>calls.push('dispose-outer')})};
      const inner={parentFrame:()=>outer,frameElement:async()=>({
        scrollIntoViewIfNeeded:async()=>{if(!outerVisible)throw Error('Outer frame is offscreen');
          calls.push('inner');innerVisible=true;},dispose:async()=>calls.push('dispose-inner')})};
      const page={goto:async()=>{},locator:()=>({elementHandle:async()=>({
        ownerFrame:async()=>inner,isEnabled:async()=>true,
        scrollIntoViewIfNeeded:async()=>{if(!innerVisible)throw Error('Animation callbacks are paused');calls.push('target');},
        evaluate:async()=>({ready:'complete',enabled:true,visible:true,hit:true,box:[0,0,30,20]}),
        click:async()=>inputs++,dispose:async()=>{}})})};
      (async()=>{const hooks=playwrightHooks({},async()=>page,'http://localhost/');
        const budget={remaining:()=>2000};await hooks.start(budget);
        await hooks.actionable({ref:'f2e5'},budget,{op:'click'});
        const ready=await hooks.actionable({ref:'f2e5'},budget,{op:'click'});
        process.stdout.write(JSON.stringify({ready,inputs,calls}));})();
    """, {})
    assert out == {"ready": True, "inputs": 0,
                   "calls": ["outer", "dispose-outer", "inner", "dispose-inner", "target"] * 2}


def test_deep_mcp_framework_snapshot_keeps_each_descendant_text_once():
    out = node("""
      const {snapshotNodes}=require('./runner/scripts/lib/l3_oracle');
      let root={id:'leaf',role:'button',name:'Execute'};
      for(let i=0;i<18;i++)root={id:'group'+i,role:'generic',name:'',children:[root]};
      const nodes=snapshotNodes(root,'mcp');
      process.stdout.write(JSON.stringify({count:nodes.length,text:nodes[0].text,
        target:nodes.find(n=>n.role==='button')}));
    """, {})
    assert out["count"] == 19
    assert out["text"].count("Execute") == 1 and len(out["text"]) < 100
    assert out["target"]["uid"] == "leaf"


def test_playwright_accepts_only_verified_expected_page_closure_after_click():
    out = node(r"""
      const {playwrightHooks}=require('./runner/scripts/lib/l3_drivers');
      async function attempt(declared,next,connected,survivor,dispatched=true){
        let closed=false,inputs=0;
        const handle={dispose:async()=>{},ownerFrame:async()=>null,isEnabled:async()=>true,scrollIntoViewIfNeeded:async()=>{},
          evaluate:async()=>({ready:'complete',enabled:true,visible:true,hit:true,box:[0,0,30,20]}),click:async o=>{inputs++;closed=true;
          throw new Error('Target page, context or browser has been closed'+(dispatched?'\nperforming click action':''));}};
        const page={goto:async()=>{},isClosed:()=>closed,locator:()=>({elementHandle:async()=>handle})};
        const other={isClosed:()=>false};
        const browser={isConnected:()=>connected,contexts:()=>[{pages:()=>survivor?[page,other]:[page]}]};
        const hooks=playwrightHooks(browser,async()=>page,'http://localhost/');const budget={remaining:()=>1000};
        await hooks.start(budget);await hooks.actionable({ref:'e1'},budget,{op:'click'});
        await hooks.actionable({ref:'e1'},budget,{op:'click'});
        try{return {outcome:await hooks.act({op:'click',allow_context_close:declared},{ref:'e1'},budget,
          {nextStep:next?{op:'switch_tab'}:null}),inputs};}
        catch(error){return {error:error.message,inputs};}
      }
      (async()=>process.stdout.write(JSON.stringify(await Promise.all([
        attempt(true,true,true,true),attempt(false,true,true,true),attempt(true,false,true,true),
        attempt(true,true,false,true),attempt(true,true,true,false),attempt(true,true,true,true,false)]))))();
    """, {})
    assert out[0] == {"outcome": {"context_closed_after_click": True}, "inputs": 1}
    assert all(row["inputs"] == 1 and "has been closed" in row["error"] for row in out[1:])


@pytest.mark.parametrize("declared,next_switch,stage,message,scope,remaining", [
    (True, True, "mouseReleased", "Target closed", "page", ["survivor"]),
    (False, True, "mouseReleased", "Target closed", "page", ["survivor"]),
    (True, False, "mouseReleased", "Target closed", "page", ["survivor"]),
    (True, True, "mouseReleased", "Target closed", "page", ["closing", "survivor"]),
    (True, True, "mouseReleased", "Target closed", "page", []),
    (True, True, "mouseMoved", "Target closed", "page", ["survivor"]),
    (True, True, "mousePressed", "Target closed", "page", ["survivor"]),
    (True, True, "mouseReleased", "unrelated command error", "page", ["survivor"]),
    (True, True, "mouseReleased", "Target closed", "iframe", ["closing", "survivor"]),
])
def test_cdp_accepts_only_declared_top_level_close_after_final_input(
        declared, next_switch, stage, message, scope, remaining):
    from types import SimpleNamespace
    from runner.scripts.adapters.l3_oracle import CdpOracle

    oracle = CdpOracle(SimpleNamespace(session_id="session"))
    oracle.frames.targets["session"] = {"id": "closing", "parent": None}
    inputs, enumerations = [], []

    async def send(method, params):
        assert method == "Input.dispatchMouseEvent"
        inputs.append(params["type"])
        if params["type"] == stage:
            raise RuntimeError(message)

    async def tabs():
        enumerations.append(True)
        return {"nodes": [{"id": target} for target in remaining]}

    oracle.send, oracle.tabs = send, tabs
    node = {"session_id": "session" if scope == "page" else "child-session",
            "target_id": "closing" if scope == "page" else "child-target",
            "action_point": {"x": 10, "y": 10}}
    call = oracle.act({"op": "click", "allow_context_close": declared}, node, {},
                      {"op": "switch_tab"} if next_switch else None)
    accepts = declared and next_switch and stage == "mouseReleased" and message == "Target closed" and scope == "page"
    if accepts and remaining == ["survivor"]:
        assert asyncio.run(call) == {"context_closed_after_click": True}
    else:
        with pytest.raises(RuntimeError, match=message):
            asyncio.run(call)
    events = ["mouseMoved", "mousePressed", "mouseReleased"]
    assert inputs == events[:events.index(stage) + 1]
    probes_expected = declared and next_switch and stage == "mouseReleased" and scope == "page"
    assert bool(enumerations) == probes_expected and len(enumerations) <= 2


def test_cdp_missing_observed_point_fails_before_input_even_for_expected_close():
    from types import SimpleNamespace
    from runner.scripts.adapters.l3_oracle import CdpOracle

    oracle = CdpOracle(SimpleNamespace(session_id="session"))
    # No send/tabs methods are supplied: malformed observed input must fail first.
    with pytest.raises(KeyError, match="action_point"):
        asyncio.run(oracle.act({"op": "click", "allow_context_close": True},
                              {"session_id": "session", "target_id": "closing"}, {},
                              {"op": "switch_tab"}))


def test_cdp_waits_for_fresh_enabled_stable_unoccluded_observation(tmp_path):
    class WaitingAdapter(FakeAdapter):
        snapshots = 0

        async def full_ax_tree(self):
            self.snapshots += 1
            nodes = await super().full_ax_tree()
            nodes[0]["properties"] = [{"name": "disabled", "value": {"value": self.snapshots <= 2}}]
            return nodes

        async def send(self, method, params=None, **kwargs):
            result = await super().send(method, params, **kwargs)
            if method == "Runtime.callFunctionOn":
                result["result"]["value"]["hit"] = self.snapshots > 4
            if method.startswith("Input."):
                assert self.snapshots > 4
            return result

    adapter = WaitingAdapter(tmp_path)
    adapter.payload["oracle"]["step_timeout_ms"] = 500
    out = asyncio.run(run_cdp_oracle(adapter))
    assert out["oracle_break"] is None
    assert out["step_results"][0]["waiting_for_actionability"]
    assert [p["type"] for m, p in adapter.calls if m == "Input.dispatchMouseEvent"] == ["mouseMoved", "mousePressed", "mouseReleased"]


def test_js_reobserves_disabled_and_pre_dispatch_blocked_targets(tmp_path):
    out = node("""
      const {runOracle}=require('./runner/scripts/lib/l3_oracle');
      const p=JSON.parse(require('fs').readFileSync(0,'utf8'));let observations=0,clicks=0,refused=0;
      runOracle({protocol:'l3_oracle/1',step_timeout_ms:500,diagnostics:{},perf:{}},
        [{op:'click',target:{role:'button',name:'Buy'}}],{start:async()=>{},
          observe:async()=>({raw:'native',nodes:[{role:'button',name:'Buy',ref:'e'+(++observations),disabled:observations<3}]}),
          actionable:async()=>observations>3,
          act:async()=>{if(++refused===1)return {input_blocked:true};clicks++;}},
        p.dir,performance.now()+1000).then(r=>process.stdout.write(JSON.stringify({r,observations,clicks,refused})));
    """, {"dir": str(tmp_path)})
    assert out["r"]["oracle_break"] is None
    assert out["observations"] == 5 and out["clicks"] == 1
    assert out["r"]["step_results"][0]["resolved"]["ref"] == "e5"


def test_cdp_never_retries_a_click_after_input_dispatch(tmp_path):
    class FailedRelease(FakeAdapter):
        async def send(self, method, params=None, **kwargs):
            result = await super().send(method, params, **kwargs)
            if method == "Input.dispatchMouseEvent" and params["type"] == "mouseReleased":
                raise RuntimeError("connection lost after click input")
            return result

    adapter = FailedRelease(tmp_path)
    out = asyncio.run(run_cdp_oracle(adapter))
    assert out["oracle_break"]["index"] == 0
    assert sum(m == "Input.dispatchMouseEvent" and p["type"] == "mousePressed" for m, p in adapter.calls) == 1


def test_cdp_same_origin_and_oopif_keep_distinct_sessions_for_colliding_backend_ids(tmp_path):
    from types import SimpleNamespace

    class FrameAdapter(FakeAdapter):
        attached = None

        def __init__(self, directory):
            super().__init__(directory)
            self.routed = []
            self.client.register.Target.attachedToTarget = lambda callback: setattr(self, "attached", callback)

        async def send(self, method, params=None, **kwargs):
            session = kwargs.get("session_id") or self.session_id
            self.routed.append((session, method, params))
            if method == "Target.setAutoAttach" and session == "root-session":
                self.attached({"sessionId": "cross-session", "targetInfo": {"targetId": "cross", "type": "iframe"}}, session)
            if method == "Page.getFrameTree":
                return {"frameTree": {"frame": {"id": "cross"}}} if session == "cross-session" else {
                    "frameTree": {"frame": {"id": "root-target"}, "childFrames": [{"frame": {"id": "same"}}, {"frame": {"id": "cross"}}]}}
            if method == "Accessibility.getFullAXTree":
                name = params["frameId"]
                return {"nodes": [] if name == "root-target" else [{"nodeId": "1", "backendDOMNodeId": 7,
                        "role": {"value": "button"}, "name": {"value": name}}]}
            if method == "DOM.getFrameOwner":
                return {"backendNodeId": 55}
            if method == "DOM.getBoxModel":
                return {"model": {"content": [300, 0, 500, 0, 500, 200, 300, 200]}}
            if method == "Page.getLayoutMetrics":
                return {"cssLayoutViewport": {"pageX": 0, "pageY": 0, "clientWidth": 200, "clientHeight": 200}}
            if method == "DOM.getNodeForLocation" and params["x"] >= 300:
                return {"backendNodeId": 55}
            return await super().send(method, params, **kwargs)

    adapter = FrameAdapter(tmp_path)
    adapter.payload["steps"] = [{"op": "click", "target": {"role": "button", "name": name}} for name in ("same", "cross")]
    out = asyncio.run(run_cdp_oracle(adapter))
    assert out["oracle_break"] is None
    resolved = [row["resolved"] for row in out["step_results"]]
    assert [(n["backendDOMNodeId"], n["session_id"], n["frame_id"]) for n in resolved] == [
        (7, "root-session", "same"), (7, "cross-session", "cross")]
    assert len({n["ax_id"] for n in resolved}) == 2
    assert [sid for sid, method, params in adapter.routed if method == "Input.dispatchMouseEvent" and params["type"] == "mousePressed"] == ["root-session", "cross-session"]
    assert {sid for sid, method, _ in adapter.routed if method == "Target.setAutoAttach"} == {"root-session", "cross-session"}


def test_cdp_scrolled_hit_test_uses_document_coordinates_but_input_uses_viewport(tmp_path):
    class ScrolledAdapter(FakeAdapter):
        async def send(self, method, params=None, **kwargs):
            if method == "Page.getLayoutMetrics":
                return {"cssLayoutViewport": {"pageX": 30, "pageY": 200}}
            if method == "DOM.getNodeForLocation":
                assert (params["x"], params["y"]) == (130, 280)
            if method == "Input.dispatchMouseEvent":
                assert (params["x"], params["y"]) == (100, 80)
            return await super().send(method, params, **kwargs)

    out = asyncio.run(run_cdp_oracle(ScrolledAdapter(tmp_path)))
    assert out["oracle_break"] is None


def test_pinned_mcp_structured_snapshot_preserves_quotes_and_native_uids():
    fixture = json.loads((ROOT / "test/fixtures/l3/mcp_snapshot.json").read_text())
    out = node("""
      const {snapshotNodes}=require('./runner/scripts/lib/l3_oracle');
      const p=JSON.parse(require('fs').readFileSync(0,'utf8'));
      process.stdout.write(JSON.stringify(p.nodes.flatMap(n=>snapshotNodes(n,'mcp')).filter(n=>n.role==='button')));
    """, fixture)
    assert [node["name"] for node in out] == ["Buy: tea", "Buy #1", 'Buy "tea"']
    assert [node["uid"] for node in out] == [node["id"] for node in fixture["nodes"]]


@pytest.mark.parametrize("page_closed", [True, False])
def test_declared_close_uses_native_targets_when_release_ack_never_arrives(page_closed):
    from types import SimpleNamespace
    oracle = CdpOracle(SimpleNamespace(session_id="session"))
    oracle.frames.targets["session"] = {"id": "closing", "parent": None}
    inputs, cancelled = [], []

    async def send(method, params):
        inputs.append(params["type"])
        if params["type"] == "mouseReleased":
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.append(True)

    async def tabs():
        return {"nodes": [{"id": value} for value in (["survivor"] if page_closed else ["closing", "survivor"])]}

    oracle.send, oracle.tabs = send, tabs
    node = {"session_id": "session", "target_id": "closing", "action_point": {"x": 10, "y": 10}}
    async def attempt():
        result = await asyncio.wait_for(oracle.act({"op": "click", "allow_context_close": True}, node, {},
                                                  {"op": "switch_tab"}), timeout=0.15)
        assert result == {"context_closed_after_click": True}
    if page_closed:
        asyncio.run(attempt())
    else:
        with pytest.raises(TimeoutError):
            asyncio.run(attempt())
    assert inputs == ["mouseMoved", "mousePressed", "mouseReleased"]
    assert cancelled == [True]


def test_deep_playwright_snapshot_text_contains_each_descendant_once():
    script = r"""
      const {snapshotNodes}=require('./runner/scripts/lib/l3_oracle');
      const raw=Array.from({length:20},(_,i)=>'  '.repeat(i)+'- group "Level '+i+'":').join('\n')+'\n'+'  '.repeat(20)+'- button "Leaf" [ref=e1]';
      const nodes=snapshotNodes(raw,'playwright');
      process.stdout.write(JSON.stringify({count:nodes.length,text:nodes[0].text,leaf:nodes.at(-1)}));
    """
    proc = subprocess.run(['node', '-e', script], cwd=ROOT, capture_output=True, text=True, timeout=20)
    assert proc.returncode == 0, proc.stderr
    result = json.loads(proc.stdout)
    assert result['count'] == 21
    assert result['text'].count('Leaf') == 1 and len(result['text']) < 1000
    assert result['leaf']['ref'] == 'e1'


def test_mcp_final_url_reads_the_native_selected_page():
    result = node('''
      const {mcpHooks}=require('./runner/scripts/lib/l3_drivers');
      const calls=[]; const read=async(name,args,budget,structured)=>{calls.push({name,args,budget,structured});
        return {pages:[{id:1,url:'about:blank',title:'',selected:false},
          {id:2,url:'https://example.test/article?q=a%20b#part',title:'Title (https://wrong.test/)',selected:true}]};};
      (async()=>{const url=await mcpHooks(read,()=>{throw Error('renderer evaluation must not be scheduled')}).url();
        const errors=[];for(const raw of [{pages:[]},{pages:[{url:'https://a.test/',selected:true},{url:'https://b.test/',selected:true}]},undefined]){
          try{await mcpHooks(async()=>raw).url();}catch(e){errors.push(e.message);}}
        process.stdout.write(JSON.stringify({url,calls,errors}));})();
    ''', {})
    assert result["url"] == "https://example.test/article?q=a%20b#part"
    assert result["calls"] == [{"name": "list_pages", "args": {}, "budget": 3000, "structured": True}]
    assert result["errors"] == ["MCP selected page URL absent or ambiguous"] * 3



def test_large_oracle_json_survives_a_slow_stdout_consumer():
    if not shutil.which("node"):
        pytest.skip("Node unavailable")
    script = '''
      const {emitL3Result}=require('./runner/scripts/lib/l3_output');
      (async()=>{await emitL3Result({observation:'中'.repeat(1024*1024)});
        setTimeout(()=>process.exit(0),10).unref();})();
    '''
    process = subprocess.Popen(["node", "-e", script], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    # Hold the read end idle longer than cleanup's exit timer. The pending
    # write must exert backpressure before cleanup can schedule that timer.
    time.sleep(0.2)
    stdout, stderr = process.communicate(timeout=10)
    assert process.returncode == 0, stderr.decode()
    assert json.loads(stdout)["observation"] == "中" * (1024 * 1024)



def test_flat_accessible_names_keep_the_current_native_identity():
    result = node(r"""
      const {snapshotNodes,resolveTarget}=require('./runner/scripts/lib/l3_oracle');
      const nodes=snapshotNodes({id:'root',role:'RootWebArea',children:[
        {id:'2_8',role:'button',name:' Buy\u00a0\u200bnow\n '},
        {id:'2_9',role:'button',name:'Buy now'}]},'mcp');
      const chosen=resolveTarget(nodes,{role:'button',name:'Buy now',nth:1});
      process.stdout.write(JSON.stringify({names:nodes.slice(1).map(n=>n.name),chosen}));
    """, {})
    assert result['names'] == ['Buy now', 'Buy now']
    assert result['chosen']['uid'] == '2_9'


def test_final_url_observation_uses_monotonic_remaining_budget_only_for_replay(tmp_path):
    result = node("""
      const {runOracle}=require('./runner/scripts/lib/l3_oracle');
      const p=JSON.parse(require('fs').readFileSync(0,'utf8'));const budgets=[];
      Date.now=()=>10000000000000;
      const hooks={surface:'test',start:async()=>{},url:async budget=>{budgets.push(budget.remaining());return 'https://example.org/a';}};
      const config={protocol:'l3_oracle/1',diagnostics:{},perf:{},step_timeout_ms:2000};
      (async()=>{const ordinary=await runOracle(config,[],hooks,p.dir,performance.now()+5000);
        const replay=await runOracle({...config,final_url:true},[],hooks,p.dir,performance.now()+5000);
        process.stdout.write(JSON.stringify({ordinary,replay,budgets}));})();
    """, {'dir':str(tmp_path)})
    assert 'final_url' not in result['ordinary']
    assert result['replay']['final_url'] == 'https://example.org/a'
    assert len(result['budgets']) == 1 and 0 < result['budgets'][0] <= 3000


def test_cdp_flat_accessible_names_are_resolved_without_replacing_backend_ids(tmp_path):
    class NamedAdapter(FakeAdapter):
        async def full_ax_tree(self):
            tree = await super().full_ax_tree()
            tree[0]['name']['value'] = ' Buy\u00a0\u200bnow\n '
            return tree
    adapter = NamedAdapter(tmp_path)
    adapter.payload['steps'][0]['target']['name'] = 'Buy now'
    result = asyncio.run(run_cdp_oracle(adapter))
    assert result['oracle_break'] is None
    assert result['step_results'][0]['resolved']['name'] == 'Buy now'
    assert result['step_results'][0]['resolved']['backendDOMNodeId'] == 7


@pytest.mark.parametrize('stale', ['frame', 'child_session'])
def test_cdp_frame_churn_refreshes_only_read_only_snapshot_work(tmp_path, stale):
    class ChurnAdapter(FakeAdapter):
        failed = False
        def __init__(self, directory):
            super().__init__(directory)
            self.payload['oracle']['step_timeout_ms'] = 1000
        async def send(self, method, params=None, **kwargs):
            sid = kwargs.get('session_id')
            if stale == 'frame' and method == 'Accessibility.getFullAXTree' and not self.failed:
                self.failed = True
                raise RuntimeError('Frame with the given frameId is not found.')
            if stale == 'child_session' and method == 'Page.getFrameTree' and sid == 'gone-child':
                self.failed = True
                raise RuntimeError('Session with given id not found.')
            return await super().send(method, params, **kwargs)
    adapter = ChurnAdapter(tmp_path)
    oracle = CdpOracle(adapter)
    async def exercise():
        await oracle.frames.start()
        if stale == 'child_session':
            oracle.frames.targets['gone-child'] = {'id': 'child', 'parent': adapter.session_id}
        observed = await oracle.observe()
        assert len(observed['nodes']) == 1
        assert not any(method.startswith('Input.') for method, _ in adapter.calls)
        assert await oracle.actionable(observed['nodes'][0], {'op': 'click'}) is True
        await oracle.act({'op': 'click'}, observed['nodes'][0], observed)
    asyncio.run(exercise())
    assert adapter.failed
    assert sum(method == 'Input.dispatchMouseEvent' and params['type'] == 'mousePressed' for method, params in adapter.calls) == 1


def test_keyboard_activation_uses_native_identity_without_pointer_geometry(tmp_path):
    result = node("""
      const {playwrightHooks,mcpHooks}=require('./runner/scripts/lib/l3_drivers');
      const calls=[];let doc='loading';const budget={remaining:()=>5000};const step={op:'press',key:'Enter'};
      const handle={isEnabled:async()=>true,press:async key=>calls.push(['pw',key]),
        dispose:async()=>{},scrollIntoViewIfNeeded:()=>{throw Error('no pointer scrolling')},
        evaluate:async fn=>fn({ownerDocument:{readyState:doc}})};
      const page={goto:async()=>{},locator:ref=>{calls.push(['ref',ref]);return {elementHandle:async()=>handle}}};
      (async()=>{const pw=playwrightHooks({},async()=>page,'http://fixture');await pw.start(budget);
        const p={ref:'e1'};if(await pw.actionable(p,budget,step))throw Error('premature input');doc='complete';
        if(await pw.actionable(p,budget,step))await pw.act(step,p,budget);
        const mcp=mcpHooks(async(name,args)=>calls.push([name,args]),async(fn,args)=>fn.includes('readyState')?doc:calls.push(['focus',args]),'http://fixture');
        const m={uid:'7_8',disabled:false};doc='loading';if(await mcp.actionable(m,budget,step))throw Error('premature input');doc='complete';
        if(await mcp.actionable(m,budget,step))await mcp.act(step,m,budget);
        process.stdout.write(JSON.stringify({calls,p,m}));})();
    """, {})
    assert result['calls'] == [['ref','aria-ref=e1'], ['ref','aria-ref=e1'], ['pw','Enter'], ['focus',['7_8']], ['press_key',{'key':'Enter'}]]
    assert result['p']['actionability']['pointer_hit_required'] is False
    assert result['m']['actionability']['pointer_hit_required'] is False

    class KeyboardAdapter(FakeAdapter):
        async def send(self, method, params=None, **kwargs):
            assert method not in {'DOM.scrollIntoViewIfNeeded', 'DOM.getContentQuads', 'DOM.getNodeForLocation'}
            if method == 'Runtime.callFunctionOn':
                assert params['functionDeclaration'] == 'function() { return this.ownerDocument.readyState; }'
            return await super().send(method, params, **kwargs)
    adapter = KeyboardAdapter(tmp_path)
    adapter.payload['steps'][0].update(op='press', key='Enter')
    output = asyncio.run(run_cdp_oracle(adapter))
    assert output['oracle_break'] is None
    assert [params['type'] for method, params in adapter.calls if method == 'Input.dispatchKeyEvent'] == ['keyDown','keyUp']
    assert not any(method == 'Input.dispatchMouseEvent' for method, _ in adapter.calls)


def test_controlled_native_select_commits_once_and_observes_server_settling(tmp_path):
    class ControlledSelect(FakeAdapter):
        def __init__(self, directory):
            super().__init__(directory)
            self.payload['oracle']['step_timeout_ms'] = 1000
            self.payload['steps'] = [{'op':'select','target':{'role':'combobox','name':'Quantity'},'value':'3'}]
            self.popup = False
            self.highlight = 1
            self.commits = []
            self.settle_reads = 0
        async def full_ax_tree(self):
            value = '2'
            if self.commits:
                self.settle_reads += 1
                if self.settle_reads >= 2:
                    value = self.commits[-1]
            def n(identity, role, name, children=None, **extra):
                return {'nodeId':str(identity),'backendDOMNodeId':identity,'role':{'value':role},'name':{'value':name},'childIds':[str(i) for i in (children or [])],**extra}
            return [n(7,'combobox','Quantity',[8],value={'value':value}), n(8,'MenuListPopup','',[9,10,11]),
                    n(9,'option','1'),n(10,'option','2'),n(11,'option','3')]
        async def send(self, method, params=None, **kwargs):
            if method == 'Input.dispatchKeyEvent' and params['type'] == 'keyDown':
                key = params['key']
                if key == ' ':
                    self.popup = True
                elif key == 'Home':
                    assert self.popup, 'closed select would commit an intermediate change'
                    self.highlight = 0
                elif key == 'ArrowDown':
                    self.highlight += 1
                elif key == 'Enter':
                    self.commits.append(str(self.highlight + 1))
                    self.popup = False
            return await super().send(method, params, **kwargs)
    adapter = ControlledSelect(tmp_path)
    result = asyncio.run(run_cdp_oracle(adapter))
    assert result['oracle_break'] is None
    assert adapter.commits == ['3'] and adapter.settle_reads == 2
    assert sum(method == 'Input.dispatchKeyEvent' and params['type'] == 'keyDown' and params['key'] == 'Enter'
               for method, params in adapter.calls) == 1


@pytest.mark.parametrize('first_state', ['loading', None])
def test_keyboard_waits_for_observed_document_initialization(tmp_path, first_state):
    class Initializing(FakeAdapter):
        states = 0
        async def send(self, method, params=None, **kwargs):
            if method == 'Runtime.callFunctionOn':
                assert params['functionDeclaration'] == 'function() { return this.ownerDocument.readyState; }'
                self.states += 1
                return {'result': {'value': first_state if self.states == 1 else 'complete'}}
            if method in {'DOM.focus', 'Input.dispatchKeyEvent'}:
                assert self.states >= 2, 'input before initialization'
            assert method not in {'DOM.getContentQuads', 'DOM.getNodeForLocation', 'Input.dispatchMouseEvent'}
            return await super().send(method, params, **kwargs)
    adapter = Initializing(tmp_path)
    adapter.payload['oracle']['step_timeout_ms'] = 500
    adapter.payload['steps'][0].update(op='press', key='Enter')
    output = asyncio.run(run_cdp_oracle(adapter))
    assert output['oracle_break'] is None and adapter.states == 2
    assert [params['type'] for method, params in adapter.calls if method == 'Input.dispatchKeyEvent'] == ['keyDown','keyUp']


def test_pointer_input_does_not_assume_missing_document_state_means_ready(tmp_path):
    class UnknownDocument(FakeAdapter):
        async def send(self, method, params=None, **kwargs):
            result = await super().send(method, params, **kwargs)
            if method == 'Runtime.callFunctionOn':
                result.get('result', {}).get('value', {}).pop('ready', None)
            return result
    adapter = UnknownDocument(tmp_path)
    output = asyncio.run(run_cdp_oracle(adapter))
    assert output['oracle_break'] and 'timeout' in output['oracle_break']['detail'].lower()
    assert not any(method == 'Input.dispatchMouseEvent' for method, _ in adapter.calls)


def test_native_navigation_invalidates_an_unanswered_snapshot_read(tmp_path):
    class Navigating(FakeAdapter):
        reads = 0
        cancelled = False
        navigated = None
        def __init__(self, directory):
            super().__init__(directory)
            self.client.register.Page.frameNavigated = lambda callback: setattr(self, 'navigated', callback)
        async def send(self, method, params=None, **kwargs):
            if method == 'Page.getFrameTree':
                self.reads += 1
                if self.reads == 1:
                    asyncio.get_running_loop().call_later(.01, self.navigated,
                        {'frame': {'id':'root-target','url':'http://fixture/new'}}, self.session_id)
                    try:
                        await asyncio.Future()
                    except asyncio.CancelledError:
                        self.cancelled = True
                        raise
            return await super().send(method, params, **kwargs)
    adapter = Navigating(tmp_path)
    adapter.payload['oracle']['step_timeout_ms'] = 1000
    output = asyncio.run(run_cdp_oracle(adapter))
    assert output['oracle_break'] is None and adapter.cancelled
    assert adapter.reads >= 2
    assert [params['type'] for method, params in adapter.calls if method == 'Input.dispatchMouseEvent'] == [
        'mouseMoved','mousePressed','mouseReleased']


def test_detached_iframe_cancels_unanswered_domain_setup_without_repeating_input(tmp_path):
    class Detaching(FakeAdapter):
        attached = None
        detached = None
        child_enables = 0
        cancelled = False
        def __init__(self, directory):
            super().__init__(directory)
            self.client.register.Target.attachedToTarget = lambda callback: setattr(self, 'attached', callback)
            self.client.register.Target.detachedFromTarget = lambda callback: setattr(self, 'detached', callback)
        async def send(self, method, params=None, **kwargs):
            session = kwargs.get('session_id') or self.session_id
            if method == 'Target.setAutoAttach' and session == self.session_id:
                self.attached({'sessionId':'child','targetInfo':{'targetId':'ad-frame','type':'iframe'}}, session)
            if method == 'Page.enable' and session == 'child':
                self.child_enables += 1
                asyncio.get_running_loop().call_later(.01, self.detached, {'sessionId':'child'}, self.session_id)
                try:
                    await asyncio.Future()
                except asyncio.CancelledError:
                    self.cancelled = True
                    raise
            return await super().send(method, params, **kwargs)
    adapter = Detaching(tmp_path)
    adapter.payload['oracle']['step_timeout_ms'] = 1000
    output = asyncio.run(run_cdp_oracle(adapter))
    assert output['oracle_break'] is None and adapter.cancelled
    assert adapter.child_enables == 1
    assert [params['type'] for method, params in adapter.calls if method == 'Input.dispatchMouseEvent'] == [
        'mouseMoved','mousePressed','mouseReleased']


def test_cdp_assertion_refreshes_dom_ax_identity_mismatch_without_waiting_for_a_target(tmp_path):
    class Hydrating(FakeAdapter):
        documents = 0
        async def full_ax_tree(self):
            return [{'nodeId':'8','backendDOMNodeId':8,'role':{'value':'button'},'name':{'value':'Buy'}}]
        async def send(self, method, params=None, **kwargs):
            if method == 'DOM.getDocument':
                self.documents += 1
                return {'root': {'backendNodeId':7 if self.documents==1 else 8,'localName':'button'}}
            return await super().send(method, params, **kwargs)
    adapter = Hydrating(tmp_path)
    adapter.payload['oracle']['step_timeout_ms'] = 1000
    adapter.payload['steps'][0]['op'] = 'assert_observed'
    output = asyncio.run(run_cdp_oracle(adapter))
    assert output['oracle_break'] is None and adapter.documents == 2
    assert output['step_results'][0]['resolved']['backendDOMNodeId'] == 8
    assert not any(method.startswith('Input.') for method, _ in adapter.calls)


def test_cdp_checks_current_native_geometry_twice_without_a_second_snapshot(tmp_path):
    adapter = FakeAdapter(tmp_path)
    result = asyncio.run(run_cdp_oracle(adapter))
    assert result['oracle_break'] is None
    assert sum(method=='DOM.getDocument' for method, _ in adapter.calls) == 1
    assert sum(method=='DOM.getContentQuads' for method, _ in adapter.calls) == 2
    assert [params['type'] for method, params in adapter.calls if method=='Input.dispatchMouseEvent'] == [
        'mouseMoved','mousePressed','mouseReleased']


def test_cdp_subtree_text_is_preserved_without_quadratic_name_reads(tmp_path):
    class Counting(FakeAdapter):
        reads = 0
        def ax_value(self, value):
            self.reads += 1
            return FakeAdapter.ax_value(value)
    count = 40
    tree=[{'nodeId':str(i),'backendDOMNodeId':i,'role':{'value':'generic'},'name':{'value':f'n{i}'},
           'childIds':[str(i+1)] if i<count else []} for i in range(1,count+1)]
    dom={'root':{'backendNodeId':1,'localName':'div','children':[
        {'backendNodeId':i,'localName':'span'} for i in range(2,count+1)]}}
    adapter=Counting(tmp_path)
    nodes=CdpOracle(adapter).serialize({'tree':tree,'dom':dom,'session_id':'s','frame_id':'f','target_id':'t'})
    assert nodes[0]['text'] == ' '.join(f'n{i}' for i in range(1,count+1))
    assert adapter.reads <= 5*count
