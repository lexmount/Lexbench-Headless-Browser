"""Server isolation, authoritative grading and real streaming (no browser binary)."""
from __future__ import annotations

import concurrent.futures
import contextlib
import json
import shutil
import socket
import struct
import subprocess
import urllib.error
import urllib.parse
import urllib.request

import pytest

from fixtures.l3.apps import cases
from fixtures.l3.apps.server import AppsServer, RequestError, mount


def request(host, path, payload=None, control=False):
    headers = {"Content-Type": "application/json"}
    if control:
        headers["X-Lexbench-Control"] = host.router.control_token
    req = urllib.request.Request(host.base_url + path,
                                 data=None if payload is None else json.dumps(payload).encode(), headers=headers)
    with urllib.request.urlopen(req, timeout=4) as response:
        return response.status, response.read()


def read_exact(sock, size):
    body = bytearray()
    while len(body) < size:
        chunk = sock.recv(size - len(body))
        assert chunk, "unexpected WebSocket EOF"
        body.extend(chunk)
    return bytes(body)


def client_frame(body, opcode=1, final=True):
    mask = b"test"
    size = len(body)
    head = bytes(((0x80 if final else 0) | opcode, 0x80 | min(size, 126)))
    if size >= 126:
        head += struct.pack("!H", size)
    return head + mask + bytes(value ^ mask[i % 4] for i, value in enumerate(body))


def server_frame(sock):
    first, size = read_exact(sock, 2)
    assert first & 0x80 and not size & 0x80
    if size == 126:
        size = struct.unpack("!H", read_exact(sock, 2))[0]
    return first & 15, read_exact(sock, size)


@contextlib.contextmanager
def websocket(host, session="one"):
    with socket.create_connection(host.server.server_address, timeout=2) as sock:
        sock.sendall((f"GET /__l3__/apps/api/chat?session={session} HTTP/1.1\r\n"
                      f"Host: {host.server.server_address[0]}\r\n"
                      f"Origin: {host.base_url}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                      "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n"
                      "Sec-WebSocket-Version: 13\r\n\r\n").encode())
        headers = bytearray()
        while not headers.endswith(b"\r\n\r\n"):
            headers.extend(read_exact(sock, 1))
        assert bytes(headers).startswith(b"HTTP/1.1 101")
        assert json.loads(server_frame(sock)[1])["type"] == "joined"
        yield sock


def test_fragmented_websocket_message_allows_intervening_control_frames():
    with AppsServer() as host:
        host.router.reset("one", "apps_helpdesk_resolve_01")
        with websocket(host) as sock:
            raw = json.dumps({"message": "Restored ☃ service"}, ensure_ascii=False).encode()
            split = raw.index("☃".encode()) + 1  # Split inside a UTF-8 character.
            sock.sendall(client_frame(raw[:split], final=False))
            sock.sendall(client_frame(b"keepalive", opcode=9))
            assert server_frame(sock) == (10, b"keepalive")
            sock.sendall(client_frame(b"unsolicited pong", opcode=10))
            sock.sendall(client_frame(raw[split:-2], opcode=0, final=False))
            sock.sendall(client_frame(raw[-2:], opcode=0))
            opcode, body = server_frame(sock)
            assert opcode == 1 and json.loads(body)["message"] == "Restored ☃ service"
            assert host.router.state("one")["messages"] == ["Restored ☃ service"]
            sock.sendall(client_frame(struct.pack("!H", 1000), opcode=8))
            assert server_frame(sock) == (8, struct.pack("!H", 1000))


def test_websocket_lifetime_belongs_to_attempt_and_has_no_frame_count_cutoff(monkeypatch):
    from fixtures.l3.apps import server

    native_exact = server._exact
    timeouts = []

    def tracked_exact(sock, size):
        timeouts.append(sock.gettimeout())
        return native_exact(sock, size)

    monkeypatch.setattr(server, "_exact", tracked_exact)
    with AppsServer() as host:
        host.router.reset("one", "apps_helpdesk_resolve_01")
        with websocket(host) as sock:
            for i in range(70):
                ping = str(i).encode()
                sock.sendall(client_frame(ping, opcode=9))
                assert server_frame(sock) == (10, ping)
            sock.sendall(client_frame(b'{"message":"Still connected"}'))
            assert json.loads(server_frame(sock)[1])["type"] == "ack"
            assert timeouts and set(timeouts) == {None}
            host.router.discard("one")
            assert sock.recv(1) == b""


@pytest.mark.parametrize("frames,code", [
    ([client_frame(b"orphan", opcode=0)], 1002),
    ([client_frame(b"first", final=False), client_frame(b"second")], 1002),
    ([client_frame(b"ping", opcode=9, final=False)], 1002),
    ([client_frame(b"x" * 126, opcode=9)], 1002),
    ([b'\x81\x02{}'], 1002),
    ([client_frame(b"x" * 20000, final=False), client_frame(b"x" * 20000, opcode=0)], 1009),
])
def test_websocket_rejects_invalid_or_oversize_fragment_streams(frames, code):
    with AppsServer() as host:
        host.router.reset("one", "apps_helpdesk_resolve_01")
        with websocket(host) as sock:
            sock.sendall(b"".join(frames))
            assert server_frame(sock) == (8, struct.pack("!H", code))
            assert host.router.state("one")["messages"] == []


@pytest.mark.parametrize("body", [b"[]", b"null", b"true", b'{"message":0}', b"\xff"])
def test_websocket_invalid_json_payloads_cannot_write_receipts(body):
    with AppsServer() as host:
        host.router.reset("one", "apps_helpdesk_resolve_01")
        with websocket(host) as sock:
            sock.sendall(client_frame(body))
            assert sock.recv(1) == b""
            assert host.router.state("one")["messages"] == []


def test_core_length_session_id_is_preserved():
    longest = max((c["id"] for c in cases.cases()), key=len)
    task = f"l3_{longest}__chrome_devtools_mcp"
    session = f"{'r' * 64}-{task}-lightpanda-999999-{'1' * 12}"
    assert len(session) > 128
    with AppsServer() as host:
        host.router.reset(session, longest)
        _, body = request(host, f"/__l3__/apps/api/bootstrap?session={session}")
        assert json.loads(body)["state"]["case"]["id"] == longest
        assert host.router.core_state(session)["episode_id"] == longest


def test_combined_core_router_preserves_demo_and_unrelated_assets_and_owns_receipts(tmp_path):
    from runner import l3, run
    from tools.l3_apps_generate import APPS_ROOT, episode

    root = tmp_path / "fixtures"
    assets = root / "l3/apps"
    assets.mkdir(parents=True)
    for name in ("server.py", "cases.py", "demo_checkout.html", "demo_checkout.js"):
        shutil.copyfile(APPS_ROOT / name, assets / name)
    (assets / "unrelated.txt").write_text("separate fixture")
    shutil.copytree(APPS_ROOT / "calendar/production", assets / "calendar/production")
    host = run.FixtureServer(fixtures_dir=root)
    host.start()
    auxiliary = None
    try:
        for name in ("demo_checkout.html", "demo_checkout.js", "unrelated.txt"):
            assert request(host, f"/fixtures/l3/apps/{name}")[0] == 200
        for name in ("cases.py", "server.py", "unused/../cases.py", "unused/%2e%2e/server.py"):
            with pytest.raises(urllib.error.HTTPError) as denied:
                request(host, f"/fixtures/l3/apps/{name}")
            assert denied.value.code == 404
        spec = episode(cases.find_case("apps_calendar_meeting_01"))
        session = "r" * 64 + "-l3_apps_calendar_meeting_01__playwright-lightpanda-1-apps-frozen-1729"
        host.l3.begin(session, spec["episode_id"], spec["env"]["seed"])
        assert request(host, spec["env"]["url"] + f"?session={session}")[0] == 200
        _, body = request(host, f"/__l3__/apps/api/bootstrap?session={session}")
        auxiliary = urllib.parse.urlsplit(json.loads(body)["auxiliary_origin"])
        with pytest.raises(urllib.error.HTTPError) as forged:
            request(host, f"/__l3__/submissions?session={session}", {"validated": True})
        assert forged.value.code == 403
        assert not l3.grade(spec, host.l3.state(session), {})["ok"]
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            broad = pool.submit(request, host, f"/__l3__/apps/api/search?session={session}&phase=broad")
            request(host, f"/__l3__/apps/api/search?session={session}&q=Planning&phase=narrow")
            request(host, f"/__l3__/apps/api/search-applied?session={session}", {"query": "Planning"})
            broad.result()
        request(host, f"/__l3__/apps/api/events?session={session}")
        request(host, f"/__l3__/apps/api/mutate?session={session}", {
            "action": "save", "revision": 0, "record": cases.goal(cases.find_case(spec["episode_id"])),
            "pointer_hits": [{"control": "Meeting hour", "value": 13}]})
        request(host, f"/__l3__/apps/api/mutate?session={session}", {"action": "commit"})
        state = host.l3.state(session)
        assert state["seed"] == spec["env"]["seed"]
        assert l3.grade(spec, state, {})["ok"]
        assert state["events"][-1]["action"] == "commit"
    finally:
        host.stop()
    assert auxiliary is not None
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", auxiliary.port), timeout=0.2)



def test_seventy_cases_are_isolated_and_unfinished_never_passes():
    router = mount()
    assert len(cases.cases()) == len({c["id"] for c in cases.cases()}) == 70
    for c in cases.cases():
        router.reset(c["id"], c["id"])
        assert not router.grade(c["id"])["ok"]
    router.sessions[cases.cases()[0]["id"]]["draft"]["customer"] = "changed"
    assert router.sessions[cases.cases()[1]["id"]]["draft"] == {}


def test_forged_success_and_incomplete_commit_are_rejected():
    router = mount()
    router.reset("one", "apps_shop_purchase_01")
    with pytest.raises(RequestError, match="complete every"):
        router.mutate("one", {"action": "commit", "success": True, "record": cases.goal(cases.cases()[0])})
    with pytest.raises(RequestError, match="unknown business"):
        router.mutate("one", {"action": "save", "revision": 0, "record": {"success": True}})
    with pytest.raises(RequestError, match="widget origin"):
        router.mutate("one", {"action": "pay"})
    assert not router.grade("one")["ok"]


def test_revisions_refuse_lost_updates_and_invalid_types():
    router = mount()
    router.reset("one", "apps_calendar_meeting_01")
    router.mutate("one", {"action": "save", "revision": 0, "record": {"title": "first"}})
    with pytest.raises(RequestError, match="stale revision"):
        router.mutate("one", {"action": "save", "revision": 0, "record": {"title": "stale"}})
    with pytest.raises(RequestError, match="invalid field type"):
        router.mutate("one", {"action": "save", "revision": 1, "record": {"hour": True}})
    assert router.state("one")["draft"]["title"] == "first"


def test_grade_compares_server_record_and_cart_even_after_commit():
    router = mount()
    c = cases.find_case("apps_shop_purchase_01")
    router.reset("one", c["id"])
    router.state("one")["search_race"] = {"query": cases.search_query(c), "broad_count": 6, "narrow_count": 1}
    router._channel("one", "sse")
    router.mutate("one", {"action": "save", "revision": 0, "record": cases.goal(c)})
    for product, item in cases.expected_cart(c).items():
        for _ in range(item["quantity"]):
            router.mutate("one", {"action": "add", "id": product, "color": item["color"]})
    router.mutate("one", {"action": "handshake"}, auxiliary=True)
    router.mutate("one", {"action": "pay"}, auxiliary=True)
    router.mutate("one", {"action": "commit"})
    assert router.grade("one")["ok"]
    router.state("one")["outcome"]["record"]["city"] = "wrong"
    assert not router.grade("one")["ok"]
    with pytest.raises(RequestError, match="already committed"):
        router.mutate("one", {"action": "commit"})


def test_http_controls_do_not_accept_page_supplied_expectations():
    with AppsServer() as host:
        with pytest.raises(urllib.error.HTTPError) as denied:
            request(host, "/__l3__/apps/control/reset", {"session": "one", "episode_id": "apps_mail_compose_01"})
        assert denied.value.code == 403
        request(host, "/__l3__/apps/control/reset", {"session": "one", "episode_id": "apps_mail_compose_01"}, control=True)
        with pytest.raises(urllib.error.HTTPError) as forged:
            request(host, "/__l3__/apps/control/grade", {"session": "one", "expected": True}, control=True)
        assert forged.value.code == 400
        _, body = request(host, "/__l3__/apps/api/bootstrap?session=one")
        bootstrap = json.loads(body)
        assert "goal" not in bootstrap
        assert bootstrap["state"]["draft"] == {}
        assert bootstrap["auxiliary_origin"].startswith("http://localhost:")
        for path in ("/__l3__/apps/cases.py", "/__l3__/apps/shop/../../cases.py"):
            with pytest.raises(urllib.error.HTTPError) as missing:
                request(host, path)
            assert missing.value.code == 404


@pytest.mark.parametrize("app", list(cases.APPS))
def test_real_sse_and_out_of_order_http_search(app):
    with AppsServer() as host:
        c = cases.case(app, cases.APPS[app][2][0], 1)
        host.router.reset("one", c["id"])
        query = cases.search_query(c)
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            broad = pool.submit(request, host, "/__l3__/apps/api/search?session=one&q=&phase=broad")
            narrow = pool.submit(request, host, f"/__l3__/apps/api/search?session=one&q={urllib.parse.quote(query)}&phase=narrow")
            found = json.loads(narrow.result()[1])["records"]
            assert found and all(query in row["name"] for row in found)
            assert not broad.done()  # No elapsed timer can release this request.
            request(host, "/__l3__/apps/api/search-applied?session=one", {"query": query})
            old = json.loads(broad.result()[1])["records"]
            assert len(old) > len(found)
            assert host.router.state("one")["search_race"] == {
                "query": query, "broad_count": len(old), "narrow_count": len(found)}
        _, events = request(host, "/__l3__/apps/api/events?session=one")
        assert b'"state": "ready"' in events
        assert host.router.state("one")["channels"] == ["sse"]
        assert host.router.state("one")["searches"] == [query, ""]


def test_search_barriers_are_session_scoped_and_cleanup_releases_waiters():
    with AppsServer() as host:
        for session in ("one", "two"):
            host.router.reset(session, "apps_shop_purchase_01")
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            broad = pool.submit(request, host, "/__l3__/apps/api/search?session=one&q=&phase=broad")
            request(host, "/__l3__/apps/api/search?session=two&q=Trail")
            with pytest.raises(urllib.error.HTTPError):
                request(host, "/__l3__/apps/api/search-applied?session=two", {"query": "Trail"})
            assert not broad.done()
            host.router.discard("one")
            with pytest.raises(urllib.error.HTTPError) as ended:
                broad.result()
            assert ended.value.code == 404


def test_intermediate_searches_cannot_release_the_case_specific_race():
    with AppsServer() as host:
        host.router.reset("one", "apps_forum_publish_01")
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            broad = pool.submit(request, host, "/__l3__/apps/api/search?session=one&phase=broad")
            for term in ("T", "Trans"):
                request(host, f"/__l3__/apps/api/search?session=one&q={term}&phase=narrow")
                request(host, "/__l3__/apps/api/search-applied?session=one", {"query": term})
                assert not broad.done()
            request(host, "/__l3__/apps/api/search?session=one&q=Transit&phase=narrow")
            request(host, "/__l3__/apps/api/search-applied?session=one", {"query": "Transit"})
            broad.result()
            assert host.router.state("one")["search_race"]["query"] == "Transit"


def test_core_attempt_end_releases_streams_without_erasing_the_archived_receipt():
    from runner import run

    host = run.FixtureServer()
    host.start()
    try:
        host.l3.begin("one", "apps_helpdesk_resolve_01", "frozen")
        request(host, "/__l3__/apps/api/bootstrap?session=one")
        with websocket(host) as sock, concurrent.futures.ThreadPoolExecutor(1) as pool:
            broad = pool.submit(request, host, "/__l3__/apps/api/search?session=one&phase=broad")
            # This response waits for broad.started, so cleanup is guaranteed
            # to exercise an already-blocked reader, not merely a late request.
            request(host, "/__l3__/apps/api/search?session=one&q=Service&phase=narrow")
            before = host.l3.state("one")
            host.l3.mounts.end_attempt("one")
            assert sock.recv(1) == b""
            with pytest.raises(urllib.error.HTTPError) as ended:
                broad.result()
            assert ended.value.code == 404
            assert host.l3.state("one") == before
            with pytest.raises(urllib.error.HTTPError):
                request(host, "/__l3__/apps/api/bootstrap?session=one")
    finally:
        host.stop()


def test_client_keeps_narrow_results_after_the_delayed_broad_response():
    from tools.l3_apps_generate import APPS_ROOT

    script = r"""
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
globalThis.HTMLElement = class {};
globalThis.customElements = {define() {}};
globalThis.location = {href: 'http://127.0.0.1/__l3__/apps/forum/?session=one'};
globalThis.sessionStorage = {getItem() { return null; }};
globalThis.history = {replaceState(a, b, url) { location.href = String(url); }};
const source = await readFile(process.argv[1], 'utf8');
const {Model} = await import('data:text/javascript;base64,' + Buffer.from(source).toString('base64'));
let releaseBroad;
const broad = new Promise(resolve => { releaseBroad = resolve; });
const narrowRows = [{id: 'wanted', name: 'Transit proposal 037'}];
globalThis.fetch = async url => ({ok: true, json: async () =>
  url.includes('phase=broad') ? broad : {phase: 'narrow', records: narrowRows}});
const model = new Model('forum');
const pending = model.search('', true);
await model.search('Transit');
assert.equal(model.searchReady, true);
assert.equal(model.searchStable, false);
assert.deepEqual(model.rows, narrowRows);
releaseBroad({phase: 'broad', records: [...narrowRows, {id: 'stale', name: 'Archived record 000'}]});
await pending;
assert.equal(model.searchStable, true);
assert.equal(model.query, 'Transit');
assert.deepEqual(model.rows, narrowRows);
"""
    subprocess.run(["node", "--input-type=module", "-e", script, str(APPS_ROOT / "shared/model.js")],
                   check=True, capture_output=True, text=True, timeout=5)


def test_core_mount_owns_app_receipts_and_preserves_other_subsets():
    from tools.l3_apps_generate import APPS_ROOT
    from runner.l3_fixture import EpisodeStore
    store = EpisodeStore(APPS_ROOT.parents[1])
    store.begin("app", "apps_shop_purchase_01", "seed1729", subset="l3.apps")
    assert store.state("app")["seed"] == "seed1729"
    assert store.state("app")["submissions"] == []
    assert store.request("POST", "submissions", "app", {"validated": True})[0] == 403
    assert not cases.grade(store.state("app")["apps_state"])["ok"]
    with pytest.raises(ValueError, match="already exists"):
        store.begin("app", "apps_shop_purchase_01", "seed1729", subset="l3.apps")
    store.begin("other", "generic_case", "frozen", subset="l3.unregistered")
    assert store.state("other")["episode_id"] == "generic_case"
    assert store.request("POST", "events", "other", {"event": "x"})[0] == 200
    store.discard("app")
    assert store.state("app") is None
    store.mounts.close()


def test_frozen_episode_contract_fails_closed():
    from tools.l3_apps_generate import APPS_ROOT, EPISODES, validate

    paths = sorted(EPISODES / f"{c['id']}.episode.json" for c in cases.cases())
    assert len(paths) == 70
    ledger = json.loads((APPS_ROOT / "coverage.json").read_text())["episodes"]
    for path in paths:
        spec = json.loads(path.read_text())
        assert not validate(spec, path)
        assert 20 <= len(spec["steps"]) <= 50
        assert spec["episode_id"] in ledger
        assert all("role" in step["target"] and step["target"]["name"] for step in spec["steps"] if "target" in step)
        assert all(f"[difficulty.{dimension}]" in spec["description"]
                   for dimension in ledger[spec["episode_id"]]["difficulty_dimensions"])
    malformed = json.loads(paths[0].read_text())
    malformed["steps"][0]["selector"] = "#bypass"
    assert validate(malformed, paths[0])


@pytest.mark.parametrize("defect", ["missing_skip", "blank_skip", "bound_and_skipped", "episode_budget",
                                   "step_budget", "unknown_field", "not_an_object"])
def test_episode_semantics_fail_closed_through_the_core_validator(defect):
    from tools.l3_apps_generate import EPISODES, episode, validate

    spec = episode(cases.cases()[0])
    path = EPISODES / f"{spec['episode_id']}.episode.json"
    if defect == "missing_skip":
        del spec["driver_skips"]["chrome_devtools_mcp"]
    elif defect == "blank_skip":
        spec["driver_skips"]["chrome_devtools_mcp"] = " \t\n "
    elif defect == "bound_and_skipped":
        spec["driver_skips"]["playwright"] = "also skipped"
    elif defect == "episode_budget":
        spec["timeouts"]["episode_ms"] = 500
    elif defect == "step_budget":
        spec["steps"][0]["timeout_ms"] = spec["timeouts"]["step_ms"] + 1
    elif defect == "unknown_field":
        spec["steps"][0]["selector"] = "#bypass"
    else:
        spec = None
    assert validate(spec, path)


def test_slider_pointer_hit_is_required_in_addition_to_final_field_values():
    router = mount()
    c = cases.find_case("apps_calendar_meeting_01")
    router.reset("one", c["id"])
    router.state("one")["search_race"] = {"query": cases.search_query(c), "broad_count": 100, "narrow_count": 80}
    router._channel("one", "sse")
    router.mutate("one", {"action": "save", "revision": 0, "record": cases.goal(c)})
    with pytest.raises(RequestError, match="pointer input"):
        router.mutate("one", {"action": "commit"})
    with pytest.raises(RequestError, match="invalid pointer"):
        router.mutate("one", {"action": "save", "revision": 1, "record": cases.goal(c),
                              "pointer_hits": [{"control": "Meeting hour", "value": True}]})
    router.mutate("one", {"action": "save", "revision": 1, "record": cases.goal(c),
                          "pointer_hits": [{"control": "Meeting hour", "value": 13}]})
    router.mutate("one", {"action": "commit"})
    assert router.grade("one")["ok"]
    router.state("one")["pointer_hits"][0]["value"] = 8
    assert not router.grade("one")["ok"]


def test_auxiliary_widget_origin_is_reachable_over_ipv4_and_ipv6():
    with AppsServer() as host:
        host.router.reset("dual", "apps_mail_compose_01")
        port = host.router.auxiliary.server_port
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        receipts = []
        for address in ("127.0.0.1", "[::1]"):
            with opener.open(f"http://{address}:{port}/__l3__/apps/api/bootstrap?session=dual", timeout=2) as response:
                receipts.append(json.loads(response.read()))
        assert receipts[0] == receipts[1]
