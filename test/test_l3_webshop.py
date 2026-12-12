"""WebShop state, receipts and recipes tested with our synthetic product text only."""
from __future__ import annotations

import copy
import hashlib
import io
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest

from fixtures.l3.webshop.catalog import ROOT, Catalog
from fixtures.l3.webshop.goals import feature_match, requested_choices
from fixtures.l3.webshop.reward import calculate
from fixtures.l3.webshop.server import PREFIX, RequestError, WebShop, running_server
from runner import l3, run
from tools.l3_webshop_episodes import EPISODES, generate
from tools.l3_webshop.fetch_catalog import verify_selection
from tools.l3_webshop_freeze import canonical_bytes, normalize, read_source


@pytest.fixture
def catalog(tmp_path):
    products = [{"asin": f"T{i:09d}", "title": f"Sample widget {i:02d}", "query": "sample", "category": "fashion",
                 "product_category": "Samples › Widgets", "description": "Our synthetic sample description.",
                 "features": ["Sample information."], "attributes": ["soft" if i >= 10 else "rough"],
                 "options": {"color": ["red", "blue"], **({"size": ["small", "large"]} if i >= 10 else {})},
                 "price_cents": 1000 + i, "reviews": [], "rating": "N.A."} for i in range(31)]
    raw = canonical_bytes({"schema": "lexbench_webshop_catalog/1", "products": products})
    selection = {"catalog_sha256": hashlib.sha256(raw).hexdigest(),
                 "products": [{"asin": p["asin"], "sha256": hashlib.sha256(canonical_bytes(p)).hexdigest()} for p in products]}
    (tmp_path / "products.json").write_bytes(raw)
    manifest = tmp_path / "selection.json"
    manifest.write_bytes(canonical_bytes(selection))
    return Catalog(tmp_path, selection_path=manifest)


@pytest.fixture
def app(catalog):
    return WebShop(catalog, {"webshop_001": {
        "asin": "T000000012", "seed": "synthetic-v2", "attributes": ["soft"],
        "options": {"color": "blue", "size": "small"}, "price_upper_cents": 2000,
        "query": "sample", "category": "fashion", "rank": 13,
        "candidates": ["T000000000", "T000000001", "T000000012"], "out_of_stock": ["T000000000"],
        "instruction": "Compare the three sample widgets; buy a soft blue small widget for at most $20.",
    }})


def start(app, session="test-1"):
    goal = app.goals["webshop_001"]
    app.begin(session, "webshop_001", goal["seed"])
    return goal


def search(app, session="test-1"):
    goal = start(app, session)
    for action in [{"action": "search", "query": goal["query"]}, {"action": "category", "category": goal["category"]},
                   {"action": "ceiling", "ceiling": str(goal["price_upper_cents"])}]:
        app.action(session, action)
    return goal


def compare(app, asin, session="test-1"):
    goal = app.goals["webshop_001"]
    state = app.episodes[session]
    results = app._results(state)
    page = results.index(asin) // 10 + 1
    while state.page != page:
        app.action(session, {"action": "next" if state.page < page else "previous"})
    app.action(session, {"action": "open", "asin": asin})
    app.action(session, {"action": "tab", "tab": "Features"})
    product = app.catalog.products[asin]
    matches = feature_match(product, app.catalog.products[goal["asin"]], goal)
    assert product["attributes"][0].encode() in app.render(session)
    app.action(session, {"action": "assess", "matches": str(matches).lower()})
    for name, value in requested_choices(product, goal).items():
        app.action(session, {"action": "option", "option": name, "value": value})
    app.action(session, {"action": "check"})
    app.action(session, {"action": "compare"})


def finish(app, session="test-1"):
    goal = app.goals["webshop_001"]
    for asin in goal["candidates"]:
        compare(app, asin, session)
    for payload in [{"action": "review"}, {"action": "choose", "asin": goal["asin"]}, {"action": "buy"}]:
        app.action(session, payload)
    return app.grade(session, "webshop_001")


def test_catalog_integrity_and_deterministic_bm25(catalog, tmp_path):
    assert len(catalog.products) == 31
    assert catalog.search("SAMPLE sample") == catalog.search("ｓａｍｐｌｅ")
    assert catalog.search("sample") == sorted(catalog.products)
    assert catalog.search("!@#$") == []
    selection = json.loads((tmp_path / "selection.json").read_bytes())
    verify_selection((tmp_path / "products.json").read_bytes(), selection)
    (tmp_path / "products.json").write_text('{}')
    with pytest.raises(ValueError, match="checksum"):
        Catalog(tmp_path, selection_path=tmp_path / "selection.json")
    with pytest.raises(ValueError, match="checksum"):
        verify_selection(b'{}', selection)


def test_normalization_is_repeatable_and_source_hash_is_mandatory(tmp_path):
    source = [{"asin": "T000000000", "name": " Synthetic  widget ", "pricing": "$10 - $20",
               "query": "sample", "category": "fashion", "product_category": "Samples", "small_description": [" Our words "],
               "customization_options": {"Color": [{"value": "Blue/White"}]}}]
    products, skipped = normalize(source, {"T000000000": {"attributes": ["Soft"]}})
    assert products[0]["price_cents"] == 1500
    assert products[0]["options"] == {"color": ["blue | white"]}
    assert skipped == []
    assert canonical_bytes(products) == canonical_bytes(normalize(copy.deepcopy(source), {"T000000000": {"attributes": ["Soft"]}})[0])
    path = tmp_path / "untrusted.json"
    path.write_text(json.dumps(source))
    with pytest.raises(ValueError, match="checksum"):
        read_source(path, "items_shuffle_1000.json")


def test_acquisition_does_not_write_unverified_downloads(tmp_path, monkeypatch):
    from tools.l3_webshop import fetch_catalog
    monkeypatch.setattr(fetch_catalog.urllib.request, "urlopen", lambda *a, **kw: io.BytesIO(b"tampered"))
    with pytest.raises(ValueError, match="source checksum mismatch"):
        fetch_catalog.acquire(tmp_path)
    assert not list(tmp_path.rglob("*.json"))


def test_generated_synthetic_episodes_are_repeatable_and_core_valid(catalog):
    files = generate(catalog, {"fashion": 1})
    assert files == generate(catalog, {"fashion": 1})
    spec = json.loads(next(raw for path, raw in files.items() if path.parent == EPISODES))
    assert l3.validate_episode(spec) == []
    assert 20 <= len(spec["steps"]) <= 35
    assert spec["steps"][-1] == {"op": "wait_for", "target": {"role": "heading", "name": "Order confirmed"}}
    assert spec["drivers"] == list(l3.DRIVERS)


def test_all_fifty_specs_use_pinned_data_and_no_copied_product_fields():
    specs = sorted(EPISODES.glob("*.episode.json"))
    selection = json.loads((ROOT / "data/selection.json").read_bytes())
    assert len(specs) == len(selection["episodes"]) == 50
    assert len(selection["products"]) == 1000
    for path in specs:
        spec = json.loads(path.read_bytes())
        assert l3.validate_episode(spec, path) == []
        assert spec["env"]["data"]["sha256"] == selection["catalog_sha256"]
        assert 20 <= len(spec["steps"]) <= 35
        assert spec["drivers"] == list(l3.DRIVERS)
        assert spec["driver_skips"] == {}
        assert spec["steps"][-1]["op"] == "wait_for"
        assert not any(word in spec["title"] for word in ("Description", "Reviews"))
        assert all(set(s["target"]) == {"role", "name"} for s in spec["steps"])
        for sequence, step in enumerate((s for s in spec["steps"] if s["op"] == "click"), 1):
            assert step["ack"] == {"role": "status", "name": f"Server acknowledged action {sequence}"}


def test_reward_partial_options_price_and_type_are_server_owned(app):
    goal = app.goals["webshop_001"]
    p = app.catalog.products[goal["asin"]]
    assert calculate(p, p, goal, goal["options"])["success"]
    assert 0 < calculate(p, p, goal, {})["reward"] < 1
    assert not calculate({**p, "price_cents": 2001}, p, goal, goal["options"])["price_match"]
    assert calculate({**p, "title": "zzzz", "query": "zzzz", "product_category": "zzzz"}, p, goal, goal["options"])["reward"] == 0
    assert calculate(p, p, {**goal, "options": {"color": "small", "size": "small"}}, {"size": "small"})["option_matches"] == 1


def test_direct_purchase_cannot_bypass_comparison_workflow(app):
    goal = search(app)
    app.action("test-1", {"action": "next"})
    app.action("test-1", {"action": "open", "asin": goal["asin"]})
    for name, value in goal["options"].items():
        app.action("test-1", {"action": "option", "option": name, "value": value})
    with pytest.raises(RequestError, match="transition"):
        app.action("test-1", {"action": "buy"})
    app.action("test-1", {"action": "back"})
    with pytest.raises(RequestError, match="all three"):
        app.action("test-1", {"action": "review"})
    assert app.state("test-1")["orders"] == []


def test_missing_feature_assessment_options_and_changed_options_cannot_be_compared(app):
    goal = search(app)
    first = goal["candidates"][0]
    app.action("test-1", {"action": "open", "asin": first})
    with pytest.raises(RequestError, match="record features"):
        app.action("test-1", {"action": "check"})
    app.action("test-1", {"action": "tab", "tab": "Features"})
    with pytest.raises(RequestError, match="contradicts"):
        app.action("test-1", {"action": "assess", "matches": "true"})
    app.action("test-1", {"action": "assess", "matches": "false"})
    app.action("test-1", {"action": "option", "option": "color", "value": "red"})
    app.action("test-1", {"action": "check"})
    app.action("test-1", {"action": "option", "option": "color", "value": "blue"})
    with pytest.raises(RequestError, match="transition"):
        app.action("test-1", {"action": "compare"})


def test_comparison_rejects_out_of_stock_and_feature_mismatch(app):
    goal = search(app)
    for asin in goal["candidates"]:
        compare(app, asin)
    app.action("test-1", {"action": "review"})
    for asin in goal["candidates"][:2]:
        with pytest.raises(RequestError, match="ineligible"):
            app.action("test-1", {"action": "choose", "asin": asin})
    app.action("test-1", {"action": "choose", "asin": goal["asin"]})
    app.action("test-1", {"action": "buy"})
    state = app.state("test-1")
    assert len(state["submissions"]) == 3
    assert not state["submissions"][0]["in_stock"]
    assert not state["submissions"][1]["features_match"]
    assert len({r["page"] for r in state["submissions"]}) == 2
    assert state["orders"][0]["comparison_complete"]
    assert app.grade("test-1", "webshop_001")["success"]
    assert b"Order confirmed" in app.render("test-1")
    with pytest.raises(RequestError, match="terminal"):
        app.action("test-1", {"action": "buy"})


def test_receipts_are_copied_isolated_and_repeatable(app):
    search(app, "a")
    first = finish(app, "a")
    search(app, "b")
    second = finish(app, "b")
    assert first["state"] == second["state"]
    start(app, "c")
    assert not app.grade("c", "webshop_001")["ok"]
    first["state"]["orders"][0]["reward"] = 0
    assert app.grade("a", "webshop_001")["reward"] == 1
    with pytest.raises(RequestError, match="already exists"):
        start(app, "a")
    with pytest.raises(RequestError, match="seed mismatch"):
        app.begin("wrong", "webshop_001", "wrong")


def http(base, path, payload=None, content_type="application/json"):
    raw = json.dumps(payload).encode() if isinstance(payload, (dict, list)) else payload
    request = urllib.request.Request(base + path, data=raw, headers={"Content-Type": content_type})
    try:
        response = urllib.request.urlopen(request, timeout=5)
    except urllib.error.HTTPError as exc:
        response = exc
    with response:
        return response.status, response.headers, response.read()


def test_core_mount_grades_only_server_receipts_and_preserves_routes(app, fixture_server, tmp_path, monkeypatch):
    from fixtures.l3.webshop import server as mount_module
    monkeypatch.setattr(mount_module, "WebShop", lambda: app)
    fixtures = tmp_path / "fixtures"
    module = fixtures / "l3/webshop/server.py"
    module.parent.mkdir(parents=True)
    module.write_text("from fixtures.l3.webshop.server import mount\n")
    server = fixture_server(fixtures)
    store = server.l3
    store.begin("mounted", "webshop_001", app.goals["webshop_001"]["seed"], subset="l3.webshop")
    assert http(server.base_url, "/favicon.ico")[0] == 204
    assert http(server.base_url, "/fixtures/l3/webshop/index.html?session=mounted")[0] == 200
    assert http(server.base_url, PREFIX + "/api/reset", {"session": "x", "episode_id": "webshop_001", "seed": "synthetic-v2"})[0] == 403
    assert http(server.base_url, "/__l3__/orders?session=mounted", {"reward": 1.0})[0] == 403
    assert http(server.base_url, "/__l3__/events?session=mounted", {"action": "buy"})[0] == 403
    assert http(server.base_url, PREFIX + "/action?session=mounted", {"action": "buy", "reward": "1"})[0] == 400
    assert store.state("mounted")["orders"] == []
    form = urllib.parse.urlencode({"action": "search", "query": "soft"}).encode()
    request = urllib.request.Request(server.base_url + PREFIX + "/action?session=mounted", form,
                                     {"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(request, timeout=5) as response:
        assert response.status == 200
        assert response.url.endswith(PREFIX + "/?session=mounted")
        assert b'Server acknowledged action 1' in response.read()
    for path in (PREFIX + "/./", PREFIX + "/other/../"):
        status, _, body = http(server.base_url, path + "?session=mounted")
        assert status == 200
        assert b'Server acknowledged action 1' in body
    store.begin("other", "generic_form", "fixed")
    assert store.request("POST", "events", "other", {"value": "legacy"})[0] == 200


@pytest.mark.parametrize("corrupt", [False, True])
def test_missing_or_mismatched_data_stays_infra_through_the_scored_runner(tmp_path, fixture_server, monkeypatch, corrupt):
    server = fixture_server(tmp_path / "fixtures")
    _, tasks = run.expand_tasks(run.DEFAULT_MANIFEST, requested_tasks=["l3_webshop_001__playwright"])
    task = tasks[0]
    monkeypatch.setattr(l3, "ROOT", tmp_path)
    monkeypatch.setattr(run, "browser_page_target_ids", lambda *a: set())
    monkeypatch.setattr(run, "cleanup_new_page_targets", lambda *a: {"errors": []})
    def must_not_drive(*args):
        pytest.fail("missing data must be rejected before browser actions")
    monkeypatch.setattr(run, "run_framework_driver", must_not_drive)
    if corrupt:
        path = tmp_path / task.task["l3_episode"]["env"]["data"]["ref"]
        path.parent.mkdir(parents=True)
        path.write_bytes(b"corrupt")
    browser = run.BrowserProcess("chrome", 0, SimpleNamespace(pid=os.getpid(), poll=lambda: None), {})
    result = run.run_driver_attempt(tmp_path, tmp_path / "results.jsonl", "data-preflight", task, "chrome", 1,
                                    task.task["l3_episode"]["env"]["seed"], browser, {"required": True}, False,
                                    server.base_url, fixture_server=server)
    assert result["status"] == "infra"
    assert result["failure"]["origin"] == "l3_data"
    assert not server.l3._states


def test_http_form_encoding_and_invalid_requests(app):
    start(app, "http")
    with running_server(app) as server:
        base = f"http://127.0.0.1:{server.server_port}"
        query = '<script>alert("x")</script>'
        status, headers, body = http(base, PREFIX + "/action?session=http", urllib.parse.urlencode({"action": "search", "query": query}).encode(), "application/x-www-form-urlencoded")
        assert status == 200
        assert headers["Content-Security-Policy"].startswith("default-src 'none'")
        assert b"<script>" not in body
        app.action("http", {"action": "home"})
        assert b"&lt;script&gt;" in http(base, PREFIX + "/?session=http")[2]
        assert http(base, PREFIX + "/action?session=http", ["buy"])[0] == 400
        assert http(base, PREFIX + "/action?session=http", b"x" * 16385)[0] == 413
        assert http(base, PREFIX + "/static/../data/selection.json")[0] == 404
