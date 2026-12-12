"""The scored runner bounds adapter startup, action, pipe draining and cleanup."""
import os
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest

from runner import run


@pytest.mark.parametrize("phase", ["startup", "cleanup", "inherited_pipe"])
def test_l3_parent_watchdog_covers_stalled_adapter_and_descendants(tmp_path, phase):
    script = tmp_path / "stalled.py"
    script.write_text(
        "import os, pathlib, signal, subprocess, sys, time\n"
        "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
        + ("print('completed attempt receipt', flush=True)\n" if phase == "cleanup" else "")
        + ("if len(sys.argv) == 1:\n"
           "    subprocess.Popen([sys.executable, __file__, 'child'])\n"
           "    while not pathlib.Path(__file__).with_suffix('.pid').exists(): time.sleep(0.002)\n"
           "    sys.exit(0)\n"
           "pathlib.Path(__file__).with_suffix('.pid').write_text(str(os.getpid()))\n"
           if phase == "inherited_pipe" else "")
        + "time.sleep(60)\n"
    )
    # Allow the real Python interpreter to start even on a loaded host. The
    # assertion still checks this configured hard deadline, including cleanup.
    task = SimpleNamespace(layer="L3", task={"timeouts": {"task_ms": 1000, "hard_kill_ms": 2000}},
                           driver={"kind": "thin_cdp_use"})
    started = time.monotonic()
    arguments = (task, [sys.executable, str(script)], os.environ.copy(),
                 tmp_path, "http://127.0.0.1", "test", "chrome", 1, "seed", "session")
    if phase == "inherited_pipe":
        # The contained parent can finish and kill a pipe-holding descendant
        # immediately; it need not spend the entire timeout before reporting
        # the adapter's missing JSON as infra.
        result = run.run_driver_subprocess(*arguments)
        assert result["status"] == "infra" and not result["ok"]
    else:
        with pytest.raises(subprocess.TimeoutExpired) as exc:
            run.run_driver_subprocess(*arguments)
    assert time.monotonic() - started < 2
    if phase == "cleanup":
        assert "completed attempt receipt" in str(exc.value.output)
    if phase == "inherited_pipe":
        from pathlib import Path
        pid = script.with_suffix(".pid").read_text()
        status = Path(f"/proc/{pid}/stat")
        # SIGKILL can close pipes before the kernel completes the child's
        # exit. Wait for that transition without extending the outer bound.
        def terminated():
            try:
                return status.read_text().split(") ", 1)[1].startswith("Z ")
            except (FileNotFoundError, ProcessLookupError):
                return True
        deadline = min(started + 2, time.monotonic() + 0.3)
        while not terminated() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert terminated()
        assert time.monotonic() - started < 2
