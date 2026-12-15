"""Replay correctness without browser/engine binaries or live network."""
import base64
import copy
import hashlib
import gzip
import http.client
import json
import pathlib
import shutil
import ssl

import pytest

from runner import l3
from runner.l3_fixture import EpisodeStore
from runner.l3_replay import Archive, FORMAT, ReplayProxy, ReplayService, request_key, sanitize_headers
from tools.l3_replay.record import load_recipe, tool_digest


def record(url="https://example.org/a?q=1", method="GET", body=b"", response=b"answer", status=200, headers=None):
    return {"method": method, "url": url, "request_body_sha256": hashlib.sha256(body).hexdigest(),
            "status": status, "headers": headers or {"content-type": "text/html"},
            "body": base64.b64encode(response).decode(), "resource_type": "document"}


def archive(*records):
    return Archive({"format": FORMAT, "gold": {"answer": "Observed answer"}, "records": list(records)})


def test_matching_has_no_url_or_method_fallback():
    a = archive(record(), record(method="POST", body=b"x=1", response=b"post"))
    assert a.lookup("GET", "https://example.org/a?q=1")["body"] == b"answer"
    assert a.lookup("POST", "https://example.org/a?q=1", b"x=1")["body"] == b"post"
    for method, url, body in [("get", "https://example.org/a?q=1", b""), ("GET", "https://example.org/a", b""),
        ("GET", "https://example.org/a?q=2", b""), ("PUT", "https://example.org/a?q=1", b""),
        ("POST", "https://example.org/a?q=1", b"x=2"), ("GET", "http://example.org/a?q=1", b"")]:
        assert a.lookup(method, url, body) is None


def test_header_sanitizer_decoded_body_first_line_and_charset():
    h = sanitize_headers({"Content-Encoding": "gzip", "Content-Length": "1", "Transfer-Encoding": "chunked",
        "Content-Type": "text/html", "Set-Cookie": "a=1\nb=2", "Strict-Transport-Security": "max-age=1\r\nextra",
        "Connection": "close, x-hop", "x-hop": "gone"}, "中文".encode())
    assert h == {"content-type": "text/html; charset=utf-8", "set-cookie": "a=1", "strict-transport-security": "max-age=1"}
    assert sanitize_headers({"content-type": "text/html"}, "中文".encode("gb2312")) == {"content-type": "text/html"}
    assert sanitize_headers({"content-type": "text/html; charset=gb2312"}, b"ascii")["content-type"].endswith("gb2312")
    with pytest.raises(ValueError):
        sanitize_headers({"bad\r\nname": "x"}, b"")


def test_redirects_and_duplicates_fail_closed():
    a = archive(record(status=302, response=b"", headers={"location": "/b"}))
    assert a.lookup("GET", "https://example.org/a?q=1")["headers"]["location"] == "/b"
    with pytest.raises(ValueError, match="Location"):
        archive(record(status=301))
    with pytest.raises(ValueError, match="duplicate"):
        archive(record(), record())
    with pytest.raises(ValueError):
        Archive({"format": "old-url-map", "records": []})


def test_gold_is_runtime_metadata_not_page_code():
    a = archive(record())
    assert a.resolve({"target": {"role": "heading", "name": "{{gold:answer}}"}})["target"]["name"] == "Observed answer"
    with pytest.raises(ValueError, match="gold missing"):
        a.resolve("{{gold:absent}}")


def test_proxy_abort_misses_and_preserve_redirect_transport():
    a = archive(record(url="http://example.org/a", status=302, headers={"location": "/b"}, response=b""),
                record(url="http://example.org/b", response=b"final"))
    proxy = ReplayProxy(a, ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER), "http://example.org/a")
    try:
        conn = http.client.HTTPConnection("127.0.0.1", proxy.server.server_port, timeout=2)
        conn.request("GET", "http://example.org/a")
        response = conn.getresponse()
        assert response.status == 302 and response.getheader("Location") == "/b"
        response.read()
        conn.close()
        conn = http.client.HTTPConnection("127.0.0.1", proxy.server.server_port, timeout=2)
        conn.request("GET", "http://example.org/b", headers={"Sec-Fetch-Dest": "document"})
        assert conn.getresponse().read() == b"final"
        conn.close()
        conn = http.client.HTTPConnection("127.0.0.1", proxy.server.server_port, timeout=2)
        conn.request("GET", "http://example.org/b?not-recorded=1")
        with pytest.raises(http.client.RemoteDisconnected):
            conn.getresponse()
        conn.close()
        receipt = proxy.receipt()
        assert receipt["served"] == 2 and receipt["missed"] == 1
        assert receipt["documents"][-1]["url"] == "http://example.org/b"
        store = EpisodeStore()
        store.begin("s", "replay", "fixed")
        store.bind_replay("s", proxy)
        assert store.state("s")["events"] == [{"action": "replay_document", "url": "http://example.org/b", "method": "GET",
                                             "body_sha256": hashlib.sha256(b"").hexdigest()}]
        assert store.request("POST", "events", "s", {"action": "replay_document"})[0] == 403
    finally:
        proxy.stop()


def test_missing_mismatched_and_malformed_archives_are_infra(tmp_path, monkeypatch):
    spec = {"episode_id": "missing", "env": {"kind": "replay_archive", "seed": "fixed",
        "archive": {"ref": "build_artifacts/l3_archives/missing/archive.json.gz", "sha256": "0" * 64, "recipe": "missing.json"}}}
    monkeypatch.setattr(l3, "ROOT", tmp_path)
    assert l3.prepare_attempt(spec, EpisodeStore(), "s")["status"] == "infra"
    path = tmp_path / spec["env"]["archive"]["ref"]
    path.parent.mkdir(parents=True)
    path.write_bytes(b"not a gzip archive")
    assert "checksum" in l3.prepare_attempt(spec, EpisodeStore(), "s")["failure"]["detail"]
    spec["env"]["archive"]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    assert l3.prepare_attempt(spec, EpisodeStore(), "s")["status"] == "infra"


def test_recipe_parser_and_pin(tmp_path):
    recipe = {"version": 1, "archive_id": "test_recipe", "source_chain": "cur_pydocs_library_nav",
        "site": "python_docs", "lang": "en", "entry_url": "https://docs.python.org/3/",
        "steps": [{"op": "click", "target": {"role": "link", "name": "Library Reference"}}],
        "final": {"op": "wait_for", "selector": "h1"}, "recorder_sha256": tool_digest(),
        "chrome_sha256": "1" * 64, "chrome_version": "test", "notes": "test"}
    path = tmp_path / "recipe.json"
    path.write_text(json.dumps(recipe))
    assert load_recipe(path) == recipe
    for changes in [{"recorder_sha256": "0" * 64}, {"extra": True}, {"archive_id": "../bad"},
                    {"site": "amazon"}, {"entry_url": "https://unregistered.example/"}]:
        path.write_text(json.dumps({**recipe, **changes}))
        with pytest.raises(ValueError):
            load_recipe(path)


def test_robots_wildcards_longest_allow_and_agent_groups():
    from tools.l3_replay.robots import allowed
    rules = "User-agent: *\nDisallow: /search*\nAllow: /search/help$\nUser-agent: Special\nDisallow: /\n"
    assert not allowed(rules, "https://example.org/search/?q=x")
    assert allowed(rules, "https://example.org/search/help")
    assert not allowed(rules, "https://example.org/search/help/more")
    assert allowed(rules, "https://example.org/article")
    assert not allowed(rules, "https://example.org/article", agent="Special")


def test_replay_launch_is_scoped():
    from runner.run import chrome_launch_command
    baseline = chrome_launch_command(pathlib.Path("chrome"), 9999, pathlib.Path("profile"))
    replay = chrome_launch_command(pathlib.Path("chrome"), 9999, pathlib.Path("profile"), replay_proxy=("http://127.0.0.1:1234", "pinned-spki"))
    assert "--no-proxy-server" in baseline and "--no-proxy-server" not in replay
    assert "--proxy-server=http://127.0.0.1:1234" in replay
    assert "--ignore-certificate-errors-spki-list=pinned-spki" in replay
    assert not any("spki" in arg for arg in baseline)


def test_https_connect_serves_decoded_bytes_and_exact_post_body():
    if not shutil.which("openssl"):
        pytest.skip("replay TLS requires openssl")
    service = ReplayService()
    service._certificate()
    data = "<h1>中文</h1>".encode()
    a = archive(record(url="https://example.org/post?q=1", method="POST", body=b"x=1", response=data,
                       headers={"content-type": "text/html", "content-encoding": "gzip", "content-length": "999"}))
    proxy = ReplayProxy(a, service.tls, "https://example.org/post?q=1")
    context = ssl.create_default_context(cafile=service.cert_path)
    context.check_hostname = False
    try:
        conn = http.client.HTTPSConnection("127.0.0.1", proxy.server.server_port, context=context, timeout=3)
        conn.set_tunnel("example.org", 443)
        conn.request("POST", "/post?q=1", body=b"x=1", headers={"Sec-Fetch-Dest": "document"})
        response = conn.getresponse()
        assert response.status == 200 and response.read() == data
        assert response.getheader("Content-Encoding") is None
        assert response.getheader("Content-Length") == str(len(data))
        assert response.getheader("Content-Type") == "text/html; charset=utf-8"
        conn.close()
        assert proxy.receipt()["documents"][0]["body_sha256"] == hashlib.sha256(b"x=1").hexdigest()
    finally:
        proxy.stop()
        service.stop()


def test_archive_recipe_provenance_and_atomic_digest(tmp_path):
    recipe = tmp_path / "recipe.json"
    recipe.write_text(json.dumps({"recorder_sha256": "1" * 64}))
    a = archive(record())
    a.data.update(recipe_sha256=hashlib.sha256(recipe.read_bytes()).hexdigest(), recorder_sha256="1" * 64)
    spec = {"env": {"archive": {"recipe": "recipe.json"}}}
    a.verify_recipe(spec, tmp_path)
    recipe.write_text("{}")
    with pytest.raises(ValueError, match="recipe checksum"):
        a.verify_recipe(spec, tmp_path)
    path = tmp_path / "archive.gz"
    path.write_bytes(gzip.compress(json.dumps(a.data).encode(), mtime=0))
    with pytest.raises(ValueError, match="checksum mismatch"):
        Archive.load(path, "0" * 64)


def test_replay_grade_requires_native_gold_and_server_request(tmp_path, monkeypatch):
    monkeypatch.setattr(l3, "ROOT", tmp_path)
    path = tmp_path / "archive.gz"
    steps = [{"op": "assert_observed", "target": {"role": "heading", "name": "{{gold:answer}}"}}]
    data = {"format": FORMAT, "gold": {"answer": "Answer", "final_url": "https://example.org/a"},
            "records": [record(url="https://example.org/a")], "steps": steps}
    path.write_bytes(gzip.compress(json.dumps(data).encode(), mtime=0))
    spec = {"episode_id": "test", "env": {"kind": "replay_archive", "seed": "fixed", "archive": {"ref": "archive.gz"}},
            "steps": steps, "success": [{"kind": "record_exists", "name": "document", "collection": "events",
            "where": {"action": "replay_document", "url": "{{gold:final_url}}", "method": "POST", "body_sha256": "expected"}}],
            "diagnostics": {"in_page_reward": None}}
    state = {"episode_id": "test", "seed": "fixed", "orders": [], "submissions": [], "events": [{"action": "replay_document", "url": "https://example.org/a",
                                                               "method": "POST", "body_sha256": "expected"}]}
    observations = {"final_url": "https://example.org/a", "step_results": [{"index": 0, "op": "assert_observed", "ok": True,
                                      "resolved": {"role": "heading", "name": "Answer"}}]}
    assert l3.grade(spec, state, observations)["ok"]
    bad = copy.deepcopy(observations)
    bad["step_results"][0]["resolved"]["name"] = "Different answer"
    assert not l3.grade(spec, state, bad)["ok"]
    assert not l3.grade(spec, state, {**observations, "oracle_break": {"index": 0}})["ok"]
    assert not l3.grade(spec, state, {**observations, "final_url": "https://example.org/wrong"})["ok"]
    unreadable = {**observations, "final_url": None, "final_url_error": "metadata deadline"}
    grade = l3.grade(spec, state, unreadable)
    assert l3.oracle_verdict(grade, unreadable)["status"] == "infra"
    assert grade["failure"]["origin"] == "l3_final_url"
    broken = {**unreadable, "oracle_break": {"index": 0, "op": "click", "detail": "timeout"}}
    assert l3.oracle_verdict(l3.grade(spec, state, broken), broken)["status"] == "timeout"
    state["events"][0]["body_sha256"] = "different form choices"
    assert not l3.grade(spec, state, observations)["ok"]


def test_checked_in_replay_specs_validate_and_are_recipes_only():
    for path in (l3.ROOT / "tasks/L3/real_replay").glob("*.episode.json"):
        spec = json.loads(path.read_text())
        assert l3.validate_episode(spec, path) == []
        assert spec["drivers"] == list(l3.DRIVERS) or spec["driver_skips"]
        load_recipe(l3.ROOT / spec["env"]["archive"]["recipe"])
    assert not list((l3.ROOT / "fixtures/l3/real_replay").rglob("*.html"))


@pytest.mark.parametrize("fault", [None, "status", "attempt", "archive", "state", "spec", "binary", "fallback", "partial_gate"])
def test_additional_mcp_observations_cannot_replace_or_weaken_full_gate(tmp_path, fault):
    from tools.l3_replay.qualify import mcp_observation_check
    driver = "chrome_devtools_mcp"
    spec = {"episode_id": "observed", "drivers": list(l3.DRIVERS), "env": {"archive": {"sha256": "1" * 64}}}
    path = tmp_path / "observed.episode.json"
    path.write_text(json.dumps(spec))
    full = {"drivers": {d: {"state_sha256": "2" * 64} for d in l3.DRIVERS}, "chrome": {"sha256": "3" * 64}}
    manifest = {"run_id": "native_observation", "engines": {"chrome": {"sha256": "3" * 64}},
                "resolved_tasks": [{"l3": {"episode_id": "observed", "driver": driver,
                                           "spec_sha256": hashlib.sha256(path.read_bytes()).hexdigest()}}]}
    rows = [{"engine": "chrome", "attempt": n, "status": "pass", "fallback_used": False,
             "l3": {"episode_id": "observed", "driver": driver, "archive": {"sha256": "1" * 64},
                    "state_sha256": "2" * 64}} for n in [1, 2, 3]]
    if fault == "status":
        rows[1]["status"] = "timeout"
    elif fault == "attempt":
        rows[1]["attempt"] = 1
    elif fault == "archive":
        rows[1]["l3"]["archive"]["sha256"] = "4" * 64
    elif fault == "state":
        rows[1]["l3"]["state_sha256"] = "4" * 64
    elif fault == "spec":
        path.write_text(json.dumps({**spec, "title": "changed after run"}))
    elif fault == "binary":
        manifest["engines"]["chrome"]["sha256"] = "4" * 64
    elif fault == "fallback":
        rows[1]["fallback_used"] = True
    elif fault == "partial_gate":
        full["drivers"] = {driver: full["drivers"][driver]}
    (tmp_path / "run_manifest.json").write_text(json.dumps(manifest))
    (tmp_path / "results.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    result = mcp_observation_check(path, tmp_path, full)
    if fault:
        assert result is None
    else:
        assert result == {"run_id": "native_observation", "driver": driver, "trials": 3, "passed": 3,
                          "state_sha256": "2" * 64, "matches_complete_four_driver_gate": True}


def test_qualification_uses_latest_matching_selection_without_searching_for_a_pass(tmp_path):
    from tools.l3_replay.qualify import latest_matching_run
    path = tmp_path / "episode.json"
    path.write_text(json.dumps({"episode_id": "latest", "drivers": list(l3.DRIVERS)}))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()

    def run(name, drivers, spec_digest=digest):
        directory = tmp_path / name
        directory.mkdir()
        tasks = [{"l3": {"episode_id": "latest", "driver": d, "spec_sha256": spec_digest}} for d in drivers]
        (directory / "run_manifest.json").write_text(json.dumps({"resolved_tasks": tasks}))
        return directory

    old_pass = run("old_pass", l3.DRIVERS)
    newer_failure = run("newer_failure", l3.DRIVERS)
    partial = run("partial", ["chrome_devtools_mcp"])
    stale = run("stale", l3.DRIVERS, "0" * 64)
    # Selection does not inspect pass/fail to choose a convenient old run.
    assert latest_matching_run(path, [old_pass, newer_failure, partial, stale]) == newer_failure
    assert latest_matching_run(path, [old_pass, newer_failure, partial, stale], driver="chrome_devtools_mcp") == partial
    assert latest_matching_run(path, [partial]) is None


def test_qualification_rejects_partial_changed_and_nondeterministic_triples(tmp_path, monkeypatch):
    from tools.l3_replay import qualify
    monkeypatch.setattr(qualify, "ROOT", tmp_path)
    recipe = tmp_path / "recipe.json"
    recipe.write_text("{}")
    spec = {"episode_id": "qualified", "drivers": list(l3.DRIVERS),
            "env": {"archive": {"sha256": "1" * 64, "recipe": "recipe.json"}}}
    path = tmp_path / "qualified.episode.json"
    path.write_text(json.dumps(spec))
    manifest = {"run_id": "unit", "engines": {"chrome": {"version": "test"}}, "resolved_tasks": [
        {"l3": {"episode_id": "qualified", "spec_sha256": hashlib.sha256(path.read_bytes()).hexdigest()}}]}
    (tmp_path / "run_manifest.json").write_text(json.dumps(manifest))
    (tmp_path / "l3_gate.json").write_text(json.dumps({"episodes": {"qualified": {"passed": True}}}))
    rows = [{"engine": "chrome", "attempt": k, "status": "pass", "l3": {"episode_id": "qualified", "driver": d,
        "archive": {"sha256": "1" * 64}, "state_sha256": "same", "replay": {"served": 2, "missed": 0}}}
        for d in spec["drivers"] for k in (1, 2, 3)]
    results = tmp_path / "results.jsonl"
    def save(items):
        results.write_text("\n".join(json.dumps(r) for r in items))
    save(rows)
    assert len(qualify.qualification(path, tmp_path)["drivers"]) == 4
    save(rows[:-1])
    assert qualify.qualification(path, tmp_path) is None
    save(rows)
    rows[0]["l3"]["state_sha256"] = "different"
    save(rows)
    assert qualify.qualification(path, tmp_path) is None
    path.write_text(json.dumps({**spec, "changed": True}))
    assert qualify.qualification(path, tmp_path) is None


def test_archive_load_streams_and_caches_parsing_until_file_identity_changes(tmp_path, monkeypatch):
    from runner import l3_replay
    path = tmp_path / 'archive.gz'
    data = archive(record()).data
    raw = gzip.compress(json.dumps(data).encode(), mtime=0)
    path.write_bytes(raw)
    original = l3_replay.json.load
    reads = []
    def tracked(stream):
        reads.append(stream.name)
        return original(stream)
    monkeypatch.setattr(l3_replay.json, 'load', tracked)
    def no_whole_file(self):
        raise AssertionError('archive parsing must stream')
    monkeypatch.setattr(pathlib.Path, 'read_bytes', no_whole_file)
    first = Archive.load(path, hashlib.sha256(raw).hexdigest())
    assert Archive.load(path, hashlib.sha256(raw).hexdigest()) is first
    assert len(reads) == 1
    previous_mtime = path.stat().st_mtime_ns
    data['gold']['answer'] = 'Changed answer'
    raw = gzip.compress(json.dumps(data).encode(), mtime=0)
    path.write_bytes(raw)
    import os
    os.utime(path, ns=(previous_mtime + 1000000, previous_mtime + 1000000))
    second = Archive.load(path, hashlib.sha256(raw).hexdigest())
    assert second is not first and second.data['gold']['answer'] == 'Changed answer'
    assert len(reads) == 2


def test_external_manifest_root_is_used_for_replay_input_preflight_and_grading(tmp_path):
    from types import SimpleNamespace
    url = 'https://example.org/a'
    recipe_path = tmp_path / 'config/l3_replay/recipes/external.json'
    recipe_path.parent.mkdir(parents=True)
    recipe_path.write_text(json.dumps({'recorder_sha256': '1' * 64}))
    steps = [{'op': 'assert_observed', 'target': {'role': 'heading', 'name': '{{gold:answer}}'}}]
    data = archive(record(url=url)).data
    data.update(entry_url=url, steps=steps, recipe_sha256=hashlib.sha256(recipe_path.read_bytes()).hexdigest(), recorder_sha256='1' * 64)
    data['gold'].update(final_url=url, receipt_url=url, receipt_method='GET', receipt_body_sha256=hashlib.sha256(b'').hexdigest())
    raw = gzip.compress(json.dumps(data).encode(), mtime=0)
    path = tmp_path / 'build_artifacts/l3_archives/external/archive.json.gz'
    path.parent.mkdir(parents=True)
    path.write_bytes(raw)
    spec = {'episode_id': 'external', 'subset': 'l3.real_replay',
        'env': {'kind': 'replay_archive', 'seed': 'fixed', 'archive': {'ref': path.relative_to(tmp_path).as_posix(),
            'sha256': hashlib.sha256(raw).hexdigest(), 'recipe': recipe_path.relative_to(tmp_path).as_posix()}},
        'steps': steps, 'success': [{'kind': 'record_exists', 'name': 'document', 'collection': 'events', 'where': {'action': 'replay_document'}}],
        'diagnostics': {'in_page_reward': None}}
    assert l3.archive_problem(spec, l3.archive_status(spec, tmp_path), tmp_path) is None
    task = SimpleNamespace(task={'l3_episode': spec}, driver={'steps': steps}, bench_root=tmp_path)
    assert l3.replay_driver_input(task, 'unused')[1][0]['target']['name'] == 'Observed answer'
    store = EpisodeStore(tmp_path / 'fixtures')
    frozen = Archive.load(path, spec['env']['archive']['sha256'])
    receipt = {'documents': [{'url': url, 'method': 'GET', 'body_sha256': hashlib.sha256(b'').hexdigest()}]}
    store.bind_replay('s', SimpleNamespace(archive=frozen, receipt=lambda: receipt))
    assert l3.prepare_attempt(spec, store, 's', tmp_path) is None
    observations = {'final_url': url, 'step_results': [{'index': 0, 'op': 'assert_observed', 'ok': True, 'resolved': {'role': 'heading', 'name': 'Observed answer'}}]}
    state, grader = l3.grade_after_delivery(spec, lambda remaining: store.state('s'), observations, root=tmp_path)
    assert grader['ok'] and state['events'][0]['url'] == url
    store.discard('s')
    assert not store.has_replay('s') and store.state('s') is None


def test_immutable_recording_pin_rebuilds_with_original_source_without_network(tmp_path, monkeypatch):
    import os
    import subprocess
    import sys
    from types import SimpleNamespace
    from tools.l3_replay import rebuild
    recipe = next((l3.ROOT / 'config/l3_replay/recipes').glob('*.json'))
    source_pin = json.loads(recipe.read_text())['recorder_sha256']
    pin = rebuild.recorder_pin(source_pin)
    assert source_pin != tool_digest()
    active = tmp_path / 'build_artifacts/active-set.json'
    active.parent.mkdir()
    active.write_text(json.dumps({'engines': {'chrome': {'binary': 'build_artifacts/fake/chrome'}}}))
    monkeypatch.setenv('LEXBENCH_ENGINE_SET', str(active))
    real_run = subprocess.run
    called = []
    def run(command, **kwargs):
        assert command[0] == sys.executable
        checkout = pathlib.Path(kwargs['cwd'])
        real_run([sys.executable, "-m", "tools.l3_replay.record", "--help"],
                 cwd=checkout, env=kwargs["env"], check=True, capture_output=True)
        assert rebuild.source_digest({name: (checkout / name).read_bytes() for name in rebuild.SOURCE_FILES}) == source_pin
        assert pathlib.Path(command[3]).read_bytes() == recipe.read_bytes()
        copied = json.loads(pathlib.Path(kwargs['env']['LEXBENCH_ENGINE_SET']).read_text())
        assert copied['engines']['chrome']['binary'] == str((tmp_path / 'build_artifacts/fake/chrome').resolve())
        called.append(pin['source_revision'])
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(subprocess, 'run', run)
    assert rebuild.rebuild(recipe) == 0 and called == [pin['source_revision']]
    with pytest.raises(ValueError, match='checksum mismatch'):
        rebuild.recorder_pin('0' * 64)
