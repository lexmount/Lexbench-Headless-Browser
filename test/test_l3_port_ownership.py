"""A free-port race must never bind two attempts to one engine endpoint."""
import json
import os
import pathlib
import subprocess
import sys

import pytest

from runner import l3_isolation, l3_report, run
from test_l3_integration import manifest_and_rows


def test_port_lease_is_exclusive_across_processes_and_releases():
    port = run.find_free_port()
    code = f"from runner.l3_isolation import acquire_port; lease=acquire_port({port})"
    lease = l3_isolation.acquire_port(port)
    try:
        child = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True)
        assert child.returncode != 0
    finally:
        lease.close()
    child = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True)
    assert child.returncode == 0, child.stderr


def test_listener_ownership_distinguishes_an_unrelated_process(fake_cdp):
    if not pathlib.Path('/proc/net/tcp').is_file():
        pytest.skip('Linux listener-inode verification')
    server = fake_cdp()
    port = server.port
    assert l3_isolation.owns_listener(os.getpid(), port)
    child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
    try:
        assert not l3_isolation.owns_listener(child.pid, port)
    finally:
        child.terminate()
        child.wait(timeout=5)


def test_occupied_endpoint_response_cannot_qualify_a_new_engine(tmp_path, monkeypatch):
    if not pathlib.Path('/proc/net/tcp').is_file():
        pytest.skip('Linux listener-inode verification')
    binary = tmp_path / 'engine'
    binary.write_text('#!' + sys.executable + '\nimport time\ntime.sleep(60)\n')
    binary.chmod(0o755)
    monkeypatch.setitem(run.ENGINE_DEFS['chrome'], 'binary', binary)
    monkeypatch.setattr(run, 'port_is_open', lambda port: False)
    monkeypatch.setattr(run, 'wait_for_json_version', lambda *a, **k: {'Browser': 'Chrome/other-process'})
    manager = run.BrowserManager(dynamic_ports=True)
    warmed = []
    monkeypatch.setattr(manager, '_warm_up', lambda browser: warmed.append(browser))
    try:
        with pytest.raises(run.BenchError, match='endpoint ownership mismatch'):
            manager.launch('chrome', fresh=True)
        assert not warmed and not manager.processes
    finally:
        manager.close_all()


def test_duplicate_chrome_endpoint_invalidates_gate_even_if_both_rows_pass():
    manifest, rows = manifest_and_rows()
    chrome = [row for row in rows if row['engine'] == 'chrome']
    for row in chrome[:2]:
        row['engine_provenance'] = {'browser_ws': 'ws://127.0.0.1:12345/devtools/browser/shared'}
    summary = l3_report.summarize(manifest, rows)
    assert not summary['chrome_gate']['passed']
    assert any('shared Chrome endpoint' in reason for gate in summary['chrome_gate']['episodes'].values() for reason in gate['reasons'])
