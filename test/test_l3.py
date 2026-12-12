"""L3 core contracts; no engine binaries or external services required."""
from __future__ import annotations

import copy
import hashlib
import json
import pathlib

import pytest

from runner import l3
from runner.l3_fixture import EpisodeStore


@pytest.fixture
def episode(tmp_path):
    fixture = tmp_path / "fixtures/l3/apps/demo.html"
    fixture.parent.mkdir(parents=True)
    fixture.write_text("<h1>Demo</h1>")
    return {"schema_version": 1, "episode_id": "apps_demo_checkout", "subset": "l3.apps",
            "title": "Demo", "description": "Complete a checkout",
            "env": {"kind": "fixture", "url": "/fixtures/l3/apps/demo.html", "seed": "fixed-1"},
            "drivers": list(l3.DRIVERS), "driver_skips": {},
            "steps": [{"op": "click", "target": {"role": "button", "name": "Buy"}}],
            "success": [{"kind": "record_count", "name": "order", "collection": "orders", "where": {"sku": "tea-001", "quantity": 1}, "equals": 1}],
            "diagnostics": {"in_page_reward": "demo.reward", "success_value": 1},
            "timeouts": {"step_ms": 2000, "episode_ms": 15000, "hard_kill_ms": 20000},
            "perf": {"step_latency": True, "wall_time": True, "memory": False}}


def test_schema_and_expansion(episode, tmp_path):
    assert l3.validate_episode(episode, root=tmp_path) == []
    tasks = l3.expand_episode(episode)
    assert [t["l3_driver"] for t in tasks] == list(l3.DRIVERS)
    assert len({t["task_id"] for t in tasks}) == 4
    assert all(t["layer"] == "L3" and t["chrome_gate"] == "required" for t in tasks)
    assert l3.canonical(tasks) == l3.canonical(l3.expand_episode(episode))
    tasks[0]["driver"]["steps"][0]["op"] = "broken"
    assert tasks[1]["driver"]["steps"][0]["op"] == episode["steps"][0]["op"] == "click"


@pytest.mark.parametrize("mutate", [
    lambda s: s.update(judge={"model": "anything"}),
    lambda s: s.update(chrome_gate="off"),
    lambda s: s["env"].update(url="https://example.org/"),
    lambda s: s["env"].update(url="//example.org/fixtures/l3/a"),
    lambda s: s["env"].update(url="/fixtures/l3/%2e%2e/a"),
    lambda s: s["env"].update(url="/fixtures/l3/missing.html"),
    lambda s: s["env"].update(seed=4),
    lambda s: s.update(drivers=["puppeteer"]),
    lambda s: s["drivers"].pop(),
    lambda s: s["drivers"].append("playwright"),
    lambda s: s["driver_skips"].update(playwright="redundant"),
    lambda s: s["steps"][0].update(selector="#buy"),
    lambda s: s["steps"][0]["target"].update(css="button"),
    lambda s: s["steps"][0]["target"].update(nth=-1),
    lambda s: s["steps"][0].update(ack={"role": "status", "name": "Accepted", "nth": -1}),
    lambda s: s["steps"][0].update(ack={"role": "status", "name": "Accepted", "selector": "#receipt"}),
    lambda s: s["steps"][0].update(op="evaluate", expression="doWork()"),
    lambda s: s["steps"][0].update(timeout_ms=0),
    lambda s: s["steps"][0].update(timeout_ms=3000),
    lambda s: s["timeouts"].update(step_ms=True),
    lambda s: s["timeouts"].update(episode_ms=1),
    lambda s: s.update(success=[]),
    lambda s: s["success"][0].update(collection="client_reward"),
    lambda s: s["success"][0].update(equals=0),
    lambda s: s["diagnostics"].update(in_page_reward="window.reward()"),
])
def test_validation_fails_closed(episode, tmp_path, mutate):
    mutate(episode)
    assert l3.validate_episode(episode, root=tmp_path)


@pytest.mark.parametrize("bad", [None, [], 2, "episode", {"episode_id": "bad"}])
def test_malformed_episode_is_readable(bad):
    assert l3.validate_episode(bad)


def test_skips_require_reasons(episode, tmp_path):
    episode["drivers"].remove("playwright")
    episode["driver_skips"]["playwright"] = " ".strip()
    assert l3.validate_episode(episode, root=tmp_path)
    episode["driver_skips"]["playwright"] = "No observation support for this upstream environment"
    assert l3.validate_episode(episode, root=tmp_path) == []
    assert len(l3.expand_episode(episode)) == 3


def test_expected_context_close_requires_click_and_following_tab_switch(episode, tmp_path):
    closing = {"op": "click", "target": {"role": "button", "name": "Close"},
               "allow_context_close": True}
    episode["steps"] = [closing, {"op": "switch_tab", "title": "Workspace"}]
    assert l3.validate_episode(episode, root=tmp_path) == []
    episode["steps"].pop()
    assert l3.validate_episode(episode, root=tmp_path)
    episode["steps"].append({"op": "observe"})
    assert l3.validate_episode(episode, root=tmp_path)
    episode["steps"] = [{"op": "wait_for", "target": closing["target"], "allow_context_close": True}]
    assert l3.validate_episode(episode, root=tmp_path)
    episode["steps"] = [{**closing, "allow_context_close": False}, {"op": "switch_tab", "title": "Workspace"}]
    assert l3.validate_episode(episode, root=tmp_path)


def test_archive_absence_and_checksum_are_infra_preconditions(episode, tmp_path):
    ref = "build_artifacts/l3_archives/demo/archive.json.gz"
    episode["env"].update(kind="replay_archive", archive={"ref": ref, "sha256": "0" * 64, "recipe": "recipes/demo.json"})
    assert l3.validate_episode(episode, root=tmp_path) == []
    assert l3.archive_status(episode, tmp_path)["reason"] == "replay archive absent"
    archive = tmp_path / ref
    archive.parent.mkdir(parents=True)
    archive.write_bytes(b"archive")
    assert not l3.archive_status(episode, tmp_path)["available"]
    episode["env"]["archive"]["sha256"] = hashlib.sha256(b"archive").hexdigest()
    assert l3.archive_status(episode, tmp_path)["available"]


def checkout(store, session):
    for path, payload in [("events", {"action": "login", "user": "demo"}),
                          ("events", {"action": "search", "query": "tea"}),
                          ("events", {"action": "add", "sku": "tea-001"}),
                          ("orders", {"action": "checkout"})]:
        status, _ = store.request("POST", path, session, payload)
        assert status == 200


def test_server_grade_and_reward_divergence(episode):
    store = EpisodeStore()
    store.begin("a", episode["episode_id"], "fixed-1")
    assert not l3.grade(episode, store.state("a"), {"in_page_reward": 1})["ok"]
    assert l3.grade(episode, store.state("a"), {"in_page_reward": 1})["diagnostics"]["grader_divergence"]
    checkout(store, "a")
    graded = l3.grade(episode, store.state("a"), {"in_page_reward": 1})
    assert graded["ok"]
    assert not graded["diagnostics"]["grader_divergence"]
    assert l3.grade(episode, store.state("a"), {"in_page_reward": 0})["ok"]
    assert l3.grade(episode, store.state("a"), {"in_page_reward": 0})["diagnostics"]["grader_divergence"]
    assert l3.grade(episode, None, {})["failure"]["class"] == "infra"
    wrong = store.state("a")
    wrong["seed"] = "other"
    assert l3.grade(episode, wrong, {})["failure"]["class"] == "infra"
    wrong = store.state("a")
    wrong["orders"][0]["quantity"] = True
    assert not l3.grade(episode, wrong, {})["ok"]


def test_store_isolation_and_deterministic_receipts(episode):
    store = EpisodeStore()
    for session in ("a", "b"):
        store.begin(session, episode["episode_id"], "fixed-1")
    assert store.request("POST", "orders", "a", {"action": "checkout"})[0] == 409
    assert store.request("POST", "events", "missing", {"action": "login"})[0] == 404
    checkout(store, "a")
    assert store.state("b")["orders"] == []
    checkout(store, "b")
    assert store.state("a") == store.state("b")
    assert store.request("POST", "orders", "a", {"action": "checkout"})[0] == 409
    with pytest.raises(ValueError, match="already exists"):
        store.begin("a", "changed", "fixed-1")
    detached = store.state("a")
    detached["orders"].clear()
    assert len(store.state("a")["orders"]) == 1


def test_generic_append_only_records():
    store = EpisodeStore()
    store.begin("a", "miniwob_form", "1")
    assert store.request("POST", "submissions", "a", {"answer": "tea"}) == (200, {"answer": "tea", "sequence": 1})
    assert store.request("POST", "reset", "a", {})[0] == 404


def test_delivery_grace_waits_for_late_receipts_and_preserves_exact_snapshot(episode):
    import time
    store = EpisodeStore()
    store.begin("late", "apps_demo_checkout", "fixed-1")
    started = time.monotonic()
    reads = []

    def fetch(remaining):
        assert 0 < remaining <= 0.3
        if time.monotonic() - started > 0.04 and not store.state("late")["orders"]:
            checkout(store, "late")
        reads.append(store.state("late"))
        return reads[-1]

    state, grader = l3.grade_after_delivery(episode, fetch, {}, grace_s=0.3)
    assert grader["ok"] and len(reads) >= 2
    assert grader["state_sha256"] == hashlib.sha256(l3.canonical(state).encode()).hexdigest()
    missing = copy.deepcopy(state)
    del missing["orders"]
    assert l3.grade_after_delivery(episode, lambda _: missing, {}, grace_s=0.01)[1]["failure"]["class"] == "infra"


def test_delivery_grace_does_not_turn_missing_outcomes_into_success(episode):
    import time
    store = EpisodeStore()
    store.begin("empty", episode["episode_id"], "fixed-1")
    started = time.monotonic()
    _, grader = l3.grade_after_delivery(episode, lambda _: store.state("empty"), {}, grace_s=0.06)
    assert not grader["ok"] and grader["failure"]["class"] != "infra"
    assert 0.03 <= time.monotonic() - started < 0.3


def test_controls_pilot_rejects_wrong_native_identity_or_out_of_order_action():
    store = EpisodeStore()
    store.begin("controls", "apps_core_controls", "1")
    assert store.request("POST", "events", "controls", {"action": "owns-first"})[0] == 409
    assert store.state("controls")["events"] == []
    assert store.request("POST", "events", "controls", {"action": "colon"})[0] == 200
    assert store.request("POST", "events", "controls", {"action": "colon"})[0] == 409
    assert len(store.state("controls")["events"]) == 1


def test_accepted_short_spec_keeps_executable_adapter_budgets(episode, tmp_path):
    episode["timeouts"] = {"step_ms": 100, "episode_ms": 200, "hard_kill_ms": 300}
    assert l3.validate_episode(episode, root=tmp_path) == []
    assert {task["timeouts"]["task_ms"] for task in l3.expand_episode(episode)} == {200}


def test_delivery_grace_never_fetches_again_with_a_tiny_transport_budget(episode):
    store = EpisodeStore()
    store.begin("empty", episode["episode_id"], "fixed-1")

    def fetch(remaining):
        assert remaining > 0.02
        return store.state("empty")

    _, grader = l3.grade_after_delivery(episode, fetch, {}, grace_s=0.05)
    assert not grader["ok"] and grader["failure"]["class"] == "cdp_semantic"
