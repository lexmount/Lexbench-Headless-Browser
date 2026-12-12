"""Content integrity and server grading; no engine binaries are required."""
from __future__ import annotations

import copy
import hashlib
import io
import json
import pathlib
import shutil
import subprocess
import urllib.error
import urllib.request

import pytest

from tools import l3_miniwob_generate as generate
from tools import l3_miniwob_verify as verify
from tools.l3_miniwob_server import (
    CONTENT, MiniwobServer, MiniwobStore, grade_submission, load_specs, reference_goals,
)


def test_vendor_checksums_and_inventory_cover_all_sources():
    metadata = json.loads((CONTENT / "UPSTREAM.json").read_text())
    assert metadata["tag"] == "v1.1"
    assert metadata["commit"] == "a7658beb68e1d3572329e06734c5822bd284ddc8"
    actual = {p.relative_to(CONTENT / "upstream").as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in (CONTENT / "upstream").rglob("*") if p.is_file()}
    assert actual == metadata["files_sha256"]
    inventory = json.loads((CONTENT / "INVENTORY.json").read_text())
    environments = inventory["environments"]
    standalone = {p.stem for p in (CONTENT / "upstream/miniwob").glob("*.html")}
    assert standalone <= {e["env"] for e in environments}
    assert len(environments) == inventory["environment_count"]
    for env in environments:
        assert env["status"] in {"included", "excluded"}
        assert len(env["reason"]) > 30
        assert (env["episode_count"] > 0) == (env["status"] == "included")


def test_frozen_specs_have_only_role_name_actions_and_unique_seeds():
    specs = load_specs()
    assert len(specs) == sum(generate.COUNTS.values())
    assert len({s["env"]["seed"] for s in specs}) == len(specs)
    for spec in specs:
        seed = str(int(hashlib.sha256(spec["episode_id"].encode()).hexdigest()[:8], 16))
        assert spec["env"]["seed"] == seed
        assert spec["env"]["url"].startswith("/fixtures/l3/miniwob/envs/")
        assert (generate.ROOT / spec["env"]["url"].lstrip("/")).is_file()
        assert set(spec["drivers"]) | set(spec["driver_skips"]) == {"playwright", "agent_browser", "cdp_use", "chrome_devtools_mcp"}
        assert spec["steps"][-1] == {"op": "wait_for", "target": {"role": "status", "name": "Outcome recorded"}}
        for step in spec["steps"]:
            assert step["op"] in {"click", "fill", "press", "select", "wait_for", "assert_observed"}
            assert step["target"]["role"] and step["target"]["name"]
            assert set(step["target"]) <= {"role", "name", "nth", "text"}
        assert spec["success"][0]["where"] == {"kind": "miniwob_outcome", "server_success": True}


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is required to regenerate MiniWoB content")
def test_generator_is_byte_reproducible():
    for path, body in generate.products().items():
        assert path.read_text() == body, path


def test_goal_grader_rejects_wrong_radio_even_when_upstream_would_accept_it():
    goal = {"kind": "form-radio", "radio": 2, "value": 7, "textbox": 1}
    submission = {"clicked": {"name": "Submit"}, "checked": ["radio-1"],
                  "fields": {"input-1": "7", "input-2": "", "input-3": ""}}
    result = grade_submission(goal, submission)
    assert result["server_success"] is False and result["checks"]["radio"] is False
    submission["checked"] = ["radio-2"]
    assert grade_submission(goal, submission)["server_success"] is True


def test_forward_grader_checks_recipient_and_original_body():
    goal = {"kind": "email", "sender": "Alice", "body": "Original message.", "action": "forward", "to": "Bob"}
    submission = {"clicked": {"kind": "email", "action": "forward"},
                  "email": {"sender": "Alice", "body": "Original message."},
                  "fields": {"forward-sender": "Bob", "forward-text": "Original message."}}
    assert grade_submission(goal, submission)["server_success"]
    for key, value in [("forward-sender", "Mallory"), ("forward-text", "Replaced body.")]:
        bad = copy.deepcopy(submission)
        bad["fields"][key] = value
        assert not grade_submission(goal, bad)["server_success"]


def test_social_grader_accepts_alternative_posts_but_rejects_extra_actions():
    goal = {"kind": "social", "toggle": True, "posts": [{"username": "@a"}] * 3,
            "action": "like", "user": "@a", "amount": 2}
    action = lambda i: {"kind": "social", "action": "like", "user": "@a", "index": i}
    assert grade_submission(goal, {"social": [action(1), action(2)]})["server_success"]
    assert not grade_submission(goal, {"social": [action(0), action(0)]})["server_success"]
    assert not grade_submission(goal, {"social": [action(0), action(1), action(2)]})["server_success"]
    assert not grade_submission(goal, {"social": [action(0), {**action(1), "action": "share"}]})["server_success"]


def test_flight_grader_recomputes_optimum_from_seed_facts():
    goal = {"kind": "flight", "origin": "A (AAA)", "destination": "B (BBB)",
            "date": "12/20/2016", "criterion": "shortest",
            "flights": [{"price": 100, "duration": 500}, {"price": 300, "duration": 200}]}
    submission = {"fields": {"flight-from": "A (AAA)", "flight-to": "B (BBB)", "datepicker": "12/20/2016"},
                  "clicked": {"kind": "flight", "index": 0, "price": 100, "duration": 500}}
    assert not grade_submission(goal, submission)["server_success"]
    submission["clicked"] = {"kind": "flight", "index": 1, "price": 300, "duration": 200}
    assert grade_submission(goal, submission)["server_success"]
    submission["clicked"]["duration"] = 1  # A client's claimed duration is not authoritative.
    assert not grade_submission(goal, submission)["server_success"]


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is required for seed reference")
def test_rng_and_clock_do_not_depend_on_timezone_or_wall_time():
    source = """
const f = require('./fixtures/l3/miniwob/harness/determinism.js');
const D = f.freezeDate(Date), r = f.random(123);
console.log(JSON.stringify([D.now(), new D().toString(), new D(2016, 10, 4).toISOString(),
  new D(D.parse('11/04/2016')).getDate(), [r(), r(), r()]]));
"""
    import os
    outputs = []
    for zone in ["UTC", "America/Los_Angeles", "Asia/Tokyo"]:
        outputs.append(subprocess.check_output(["node", "-e", source], cwd=generate.ROOT,
                                              env={**os.environ, "TZ": zone}, text=True))
    assert len(set(outputs)) == 1
    values = json.loads(outputs[0])
    assert values[0] == 1480550400000 and values[2] == "2016-11-04T00:00:00.000Z"
    assert values[-1] == [0.7872516233474016, 0.1785435655619949, 0.49531551403924823]


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is required for generator isolation")
def test_task_generators_ignore_interleaved_library_random_draws():
    # Exercise shared helpers and a direct Math.random draw from a real env.
    source = r"""
const fs = require('node:fs'), vm = require('node:vm');
const freeze = require('./fixtures/l3/miniwob/harness/determinism.js');
const base = './fixtures/l3/miniwob/';
function generate(interleave) {
  const context = vm.createContext({window:{location:{search:''}}, LexbenchFreeze:{taskRandom:freeze.random(123)}});
  for (const file of ['harness/task/core.js','harness/task/ui_utils.js']) {
    vm.runInContext(fs.readFileSync(base+file,'utf8'),context);
  }
  // Source initialization can consume randomness. Each episode resets it.
  context.LexbenchFreeze.taskRandom = freeze.random(123);
  if (interleave) vm.runInContext(`
    const random = Math.random;
    Math.random = () => { for(let i=0;i<37;i++) random(); return random(); };
    const sample = core.randi;
    core.randi = (...args) => { Math.random(); return sample(...args); };
  `, context);
  const html = fs.readFileSync(base+'envs/social-media-all.html','utf8');
  for(const script of html.matchAll(/<script>([\s\S]*?)<\/script>/g)) vm.runInContext(script[1],context);
  return vm.runInContext('JSON.stringify((totalResults=10,generateMedia()))',context);
}
if (generate(false) !== generate(true)) throw Error('Library draws changed generated posts');
"""
    result = subprocess.run(["node", "-e", source], cwd=generate.ROOT, text=True, capture_output=True)
    assert result.returncode == 0, result.stderr


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is required for seed reference")
def test_store_uses_fresh_scopes_and_ignores_reward_for_success():
    spec = next(s for s in load_specs() if s["episode_id"] == "miniwob_form_sequence_2_01")
    store = MiniwobStore([spec])
    goal = store.goals[spec["episode_id"]]
    store.begin("a", spec["episode_id"], spec["env"]["seed"])
    store.begin("b", spec["episode_id"], spec["env"]["seed"])
    with pytest.raises(ValueError):
        store.begin("a", spec["episode_id"], spec["env"]["seed"])
    with pytest.raises(ValueError):
        store.begin("c", spec["episode_id"], "wrong-seed")
    payload = {"session": "a", "seed": spec["env"]["seed"], "env": "form-sequence-2",
               "submission": {"clicked": {"name": "Submit"}, "checked": [], "fields": {}},
               "miniwob_reward": {"raw": 1}, "success": True}
    assert store.outcome({**payload, "seed": "wrong-seed"})[0] == 409
    assert store.outcome({**payload, "session": "unknown"})[0] == 404
    code, result = store.outcome(payload)
    assert code == 200 and not result["server_success"] and result["grader_divergence"]
    assert store.outcome(payload)[0] == 409
    assert store.state("b")["submissions"] == []
    fields = {f"input-{i}": str(goal["value"]) if i == goal["textbox"] else "" for i in range(1, 4)}
    payload.update(session="b", submission={"clicked": {"name": "Submit"}, "checked": [f"radio-{goal['radio']}"], "fields": fields},
                   miniwob_reward={"raw": -1})
    assert store.request("POST", "miniwob/outcome", "b", payload)[1]["server_success"]
    assert store.request("POST", "submissions", "b", {"server_success": True})[0] == 404
    state = store.state("b")
    state["submissions"].clear()
    assert len(store.state("b")["submissions"]) == 1


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is required for seed reference")
def test_standalone_fixture_server_uses_routes_and_content_state():
    spec = next(s for s in load_specs() if s["episode_id"] == "miniwob_enter_date_01")
    store = MiniwobStore([spec])
    store.begin("http", spec["episode_id"], spec["env"]["seed"])
    server = MiniwobServer(store)
    base = server.start()
    try:
        for path in [spec["env"]["url"], "/l3/miniwob/enter-date.html"]:
            with urllib.request.urlopen(base + path) as response:
                assert response.status == 200
                assert b"harness/determinism.js" in response.read()
        with urllib.request.urlopen(base + "/fixtures/l3/miniwob/harness/bridge.js") as response:
            assert response.headers["Content-Type"].startswith("application/javascript")
        with urllib.request.urlopen(base + "/__l3__/miniwob/state?session=http") as response:
            assert json.load(response)["submissions"] == []
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(base + "/fixtures/../../etc/passwd")
        assert exc.value.code == 404
    finally:
        server.stop()


def test_verifier_crash_after_last_successful_row_fails_and_keeps_error(monkeypatch, tmp_path):
    spec = next(s for s in load_specs() if s["episode_id"] == "miniwob_enter_date_01")
    rows = [{"episode_id": spec["episode_id"], "attempt": i, "session": f"attempt-{i}",
             "ok": True, "server_receipt": {"submission": {}}} for i in range(1, 4)]

    class CrashedChild:
        stdin = io.StringIO()
        stdout = io.StringIO("".join(json.dumps(row) + "\n" for row in rows))
        stderr = io.StringIO("browser cleanup crashed\n")

        def wait(self, timeout):
            return 1

    class Store:
        def __init__(self, specs):
            pass

        def begin(self, *args):
            pass

        def state(self, session):
            return {"submissions": [{"server_success": True}]}

    class Server:
        def __init__(self, store):
            pass

        def start(self):
            return "http://127.0.0.1"

        def stop(self):
            pass

    chrome = tmp_path / "chrome"
    chrome.write_bytes(b"test binary")
    report = tmp_path / "report.json"
    monkeypatch.setattr(verify, "load_specs", lambda: [spec])
    monkeypatch.setattr(verify, "input_digests", lambda: {})
    monkeypatch.setattr(verify, "MiniwobStore", Store)
    monkeypatch.setattr(verify, "MiniwobServer", Server)
    monkeypatch.setattr(verify.subprocess, "Popen", lambda *args, **kwargs: CrashedChild())
    monkeypatch.setattr(verify.subprocess, "check_output", lambda *args, **kwargs: "Chrome 159")
    monkeypatch.setattr(verify.sys, "argv", ["verify", "--chrome", str(chrome), "--attempts", "3", "--report", str(report)])
    assert verify.main() == 1
    evidence = json.loads(report.read_text())
    assert evidence["chrome_gate"] == "not_gated"
    assert evidence["development_check"] == "fail"
    assert evidence["passed_attempts"] == 3
    assert evidence["verifier_exit_code"] == 1
    assert evidence["verifier_stderr"] == "browser cleanup crashed\n"


def test_normal_runner_discovers_active_miniwob_episodes():
    from runner import run
    suite, tasks, errors = run.validate_manifest(run.DEFAULT_MANIFEST, requested_subsets=["l3.miniwob"])
    assert not errors
    specs = load_specs()
    assert suite["bench_version"] == "0.5.0-exp"
    assert len(tasks) == sum(len(spec["drivers"]) for spec in specs)
    assert {task.task["l3_episode"]["episode_id"] for task in tasks} == {s["episode_id"] for s in specs}
    assert not list((generate.ROOT / "tasks_staging/L3/miniwob").glob("*.episode.json"))


def test_core_mount_owns_scope_outcome_and_http_grading():
    from runner import l3, run
    spec = next(s for s in load_specs() if s["episode_id"] == "miniwob_enter_date_01")
    goal = reference_goals([spec])[0]
    month, day, year = goal["date"].split("/")
    server = run.FixtureServer()
    base = server.start()
    try:
        for session in ["core-a", "core-b"]:
            assert l3.prepare_attempt(spec, server.l3, session) is None
        with pytest.raises(ValueError, match="seed"):
            server.l3.begin("wrong-seed", spec["episode_id"], "wrong-seed")
        payload = {"session": "core-a", "env": "enter-date", "seed": spec["env"]["seed"],
                   "submission": {"clicked": {"name": "Submit"}, "fields": {"tt": f"{year}-{month}-{day}"}},
                   "miniwob_reward": {"raw": -1}}

        def post(path, data, expected):
            url = base + "/__l3__/" + path
            if expected == 200:
                return run.http_json(url, method="POST", data=data)
            with pytest.raises(urllib.error.HTTPError) as exc:
                run.http_json(url, method="POST", data=data)
            assert exc.value.code == expected

        forged = {"kind": "miniwob_outcome", "server_success": True}
        for endpoint in ["events", "orders", "submissions"]:
            post(endpoint + "?session=core-a", forged, 404)
            post(endpoint + "?session=core-a", payload, 404)
        post("miniwob/outcome?session=core-b", payload, 409)
        post("miniwob/outcome?session=missing", {**payload, "session": "missing"}, 404)
        post("miniwob/outcome?session=core-a", {**payload, "seed": "wrong"}, 409)
        post("miniwob/outcome?session=core-a", [], 400)
        receipt = post("miniwob/outcome?session=core-a", payload, 200)
        assert receipt["server_success"] is True and receipt["grader_divergence"] is True
        post("miniwob/outcome?session=core-a", payload, 409)
        state = run.http_json(base + "/__l3__/state?session=core-a")
        assert state == run.http_json(base + "/__l3__/miniwob/state?session=core-a")
        assert l3.grade(spec, state, {"in_page_reward": -1})["ok"]
        assert run.http_json(base + "/__l3__/state?session=core-b")["submissions"] == []
        assert len(state["submissions"]) == 1
    finally:
        server.stop()
