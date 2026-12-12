"""Opt-in regressions on the pinned browser and the shared L3 oracle hooks."""
from __future__ import annotations

import json
import os
import pathlib
import subprocess

import pytest

from tools.l3_miniwob_server import load_specs

pytestmark = pytest.mark.skipif(
    os.environ.get("LEXBENCH_MINIWOB_BROWSER_TESTS") != "1",
    reason="set LEXBENCH_MINIWOB_BROWSER_TESTS=1 to run pinned-browser regressions",
)


def test_native_selectors_and_sizzle_have_identical_goals_and_receipts():
    check_browser("randomness", "miniwob_click_tab_2_hard_06")


def test_autocomplete_choices_have_native_ax_option_roles():
    check_browser("autocomplete", "miniwob_book_flight_01")


@pytest.mark.parametrize("mode", ["terminal", "terminal_typing"])
def test_terminal_native_input_occupies_the_visible_command_row(mode):
    check_browser(mode, "miniwob_terminal_01")


@pytest.mark.parametrize("delivery", ["delayed", "failed"])
def test_shared_oracle_waits_for_server_delivery(delivery):
    check_browser(delivery, "miniwob_enter_date_01")


def check_browser(mode, episode_id):
    from runner import run
    root = pathlib.Path(__file__).resolve().parents[1]
    spec = next(s for s in load_specs() if s["episode_id"] == episode_id)
    server = run.FixtureServer()
    base = server.start()
    try:
        for suffix in ["native", "sizzle", "delivery"]:
            server.l3.begin("regression-" + suffix, episode_id, spec["env"]["seed"])
        proc = subprocess.run(["node", str(root / "test/fixtures/miniwob_regressions.cjs")],
                              input=json.dumps({"mode": mode, "spec": spec, "base": base,
                                                "chrome": str(run.ENGINE_DEFS["chrome"]["binary"])}),
                              cwd=root, text=True, capture_output=True, timeout=45)
        assert proc.returncode == 0, proc.stdout + proc.stderr
    finally:
        server.stop()
