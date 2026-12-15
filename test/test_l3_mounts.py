"""Subset mounts and data preconditions do not change legacy fixture behavior."""
import hashlib
import importlib.util
import py_compile

from runner import l3, run


def test_fixture_digest_ignores_import_generated_bytecode(tmp_path, monkeypatch):
    module = tmp_path / "fixtures/l3/example/data.py"
    module.parent.mkdir(parents=True)
    module.write_text("VALUE = 17\n")
    monkeypatch.setattr(run, "BENCH_ROOT", tmp_path)
    before = run.fixtures_provenance()
    spec = importlib.util.spec_from_file_location("provenance_example", module)
    spec.loader.exec_module(importlib.util.module_from_spec(spec))
    assert list(module.parent.glob("__pycache__/*.pyc"))
    assert run.fixtures_provenance() == before
    py_compile.compile(str(module), cfile=str(module.with_suffix(".pyc")), doraise=True)
    assert run.fixtures_provenance() == before
    module.write_text("VALUE = 18\n")
    assert run.fixtures_provenance() != before


def test_fixture_digest_is_scoped_to_the_layers_a_run_selected(tmp_path, monkeypatch):
    # The digest is printed into every report as a harness fingerprint, so an
    # L1/L2 run must not fingerprint bytes only an L3 episode can serve: adding
    # `fixtures/l3/` would otherwise change legacy report bytes.
    legacy = tmp_path / "fixtures/l1/page.html"
    legacy.parent.mkdir(parents=True)
    legacy.write_text("legacy\n")
    monkeypatch.setattr(run, "BENCH_ROOT", tmp_path)

    legacy_only = run.fixtures_provenance({"L1", "L2"})
    assert legacy_only["file_count"] == 1
    # With no layer-exclusive root on disk, scoping is a no-op.
    assert run.fixtures_provenance() == legacy_only

    experimental = tmp_path / "fixtures/l3/apps/server.py"
    experimental.parent.mkdir(parents=True)
    experimental.write_text("MOUNT = 1\n")

    assert run.fixtures_provenance({"L1", "L2"}) == legacy_only
    assert run.fixtures_provenance({"L2"}) == legacy_only
    for selection in (None, {"L1", "L3"}, {"L3"}):
        scoped = run.fixtures_provenance(selection)
        assert scoped["tree_sha256"] != legacy_only["tree_sha256"]
        assert scoped["file_count"] == 2

    # Editing experimental fixtures cannot move a legacy run's fingerprint.
    experimental.write_text("MOUNT = 2\n")
    assert run.fixtures_provenance({"L1", "L2"}) == legacy_only
    assert run.fixtures_provenance({"L1", "L2", "L3"})["tree_sha256"] != legacy_only["tree_sha256"]
    # Editing a legacy fixture still must.
    legacy.write_text("legacy edited\n")
    assert run.fixtures_provenance({"L1", "L2"}) != legacy_only


def test_real_fixture_tree_excludes_the_experimental_root_for_legacy_runs():
    on_disk = [
        path
        for path in (run.BENCH_ROOT / "fixtures").rglob("*")
        if path.is_file() and "__pycache__" not in path.parts and path.suffix not in {".pyc", ".pyo"}
    ]
    experimental = [p for p in on_disk if "fixtures/l3/" in p.as_posix()]
    assert experimental, "this guard is meaningless without L3 fixtures on disk"
    legacy = run.fixtures_provenance({"L1", "L2"})
    assert legacy["file_count"] == len(on_disk) - len(experimental)
    assert run.fixtures_provenance({"L1", "L2", "L3"})["file_count"] == len(on_disk)
    assert run.fixtures_provenance() == run.fixtures_provenance({"L1", "L2", "L3"})
    assert run.LAYER_FIXTURE_ROOTS == {"L3": "fixtures/l3"}


def test_fixture_server_installs_subset_store_and_handler(fixture_server, tmp_path):
    root = tmp_path / "fixtures"
    mount = root / "l3/example/server.py"
    mount.parent.mkdir(parents=True)
    mount.write_text('''
def mount(registry):
    def route(http, parsed):
        http.send_response(204)
        http._finish_response()
    registry.route("GET", "/__l3__/example/mounted", route)
    registry.state("example_", lambda state, path, payload: (403, {"error": "read only"}))
''')
    server = fixture_server(root)
    server.l3.begin("session", "example_one", "frozen", subset="l3.example")
    assert server.l3.state("session")["episode_id"] == "example_one"
    import urllib.request
    for path in ("/__l3__/example/mounted", "/favicon.ico"):
        with urllib.request.urlopen(server.base_url + path, timeout=2) as response:
            assert response.status == 204


def test_missing_or_corrupt_acquired_data_is_infra_before_session_creation(tmp_path, monkeypatch):
    monkeypatch.setattr(l3, "ROOT", tmp_path)
    data = {"ref": "build_artifacts/l3_data/example/products.json", "sha256": hashlib.sha256(b"valid").hexdigest(),
            "recipe": "tools/fetch.py"}
    spec = {"episode_id": "example", "subset": "l3.example", "env": {"kind": "fixture", "seed": "frozen", "data": data}}
    store = run.EpisodeStore()
    assert l3.prepare_attempt(spec, store, "missing")["status"] == "infra"
    path = tmp_path / data["ref"]
    path.parent.mkdir(parents=True)
    path.write_bytes(b"corrupt")
    result = l3.prepare_attempt(spec, store, "corrupt")
    assert result["failure"]["origin"] == "l3_data"
    assert result["observations"]["data"]["reason"] == "local data checksum mismatch"
    assert store.state("missing") is store.state("corrupt") is None
    path.write_bytes(b"valid")
    assert l3.prepare_attempt(spec, store, "valid") is None
    assert store.state("valid")["episode_id"] == "example"


def test_data_preflight_rejects_symlink_escape(tmp_path):
    outside = tmp_path / "private"
    outside.write_bytes(b"outside")
    allowed = tmp_path / "build_artifacts/l3_data"
    allowed.mkdir(parents=True)
    (allowed / "escape").symlink_to(outside)
    status = l3.data_status({"env": {"data": {"ref": "build_artifacts/l3_data/escape", "sha256": "0" * 64, "recipe": "fetch"}}}, tmp_path)
    assert not status["available"]
    assert "escapes" in status["reason"]
