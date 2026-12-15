"""The legacy step-placeholder closure in each JavaScript adapter is executed.

No test in this suite runs adapter JavaScript, and `node --check` only parses:
reading an undeclared identifier is a parse-clean `ReferenceError` that nothing
catches until an engine run. `substitute()` is on the hot path of every legacy
L1/L2 step (the `goto` op expands `{fixture_url}` through it), so a regression
there takes out whole subsets while the L3 path, which returns before the step
loop, stays green.

This lifts each adapter's real `substitute` source out of the shipped file and
runs it with only the variables its enclosing scope actually provides, so any
identifier that is not one of those raises here instead of mid-run.
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
ADAPTERS = sorted(
    path.relative_to(ROOT).as_posix()
    for path in (ROOT / "runner/scripts/adapters").glob("*.js")
    if "const substitute = " in path.read_text(encoding="utf-8")
)

FIXTURE_URL = "https://fixture.invalid:8080/page?q=1#frag"
ARTIFACT_DIR = "/tmp/artifact-dir"
TEMPLATE = "{fixture_url} {fixture_origin} {fixture_host} {artifact_dir} literal"
EXPECTED = (
    f"{FIXTURE_URL} https://fixture.invalid:8080 fixture.invalid:8080 {ARTIFACT_DIR} literal"
)

# The identifiers the adapters' enclosing scope really defines for the closure.
# Deliberately nothing else: an extra name here would hide the regression.
PRELUDE = f"""
const fixtureUrl = {json.dumps(FIXTURE_URL)};
const fixtureOrigin = new URL(fixtureUrl).origin;
const artifactDir = {json.dumps(ARTIFACT_DIR)};
"""


def extract_substitute(source: str) -> str:
    """Return the `const substitute = ...;` declaration, brace-matched."""
    start = source.index("const substitute = ")
    cursor = source.index("{", start)
    depth = 0
    for position in range(cursor, len(source)):
        if source[position] == "{":
            depth += 1
        elif source[position] == "}":
            depth -= 1
            if depth == 0:
                return source[start : position + 1] + ";"
    raise AssertionError("unbalanced braces in substitute()")


@pytest.mark.parametrize("adapter", ADAPTERS)
def test_adapter_placeholder_substitution_runs_with_its_real_scope(adapter, tmp_path):
    declaration = extract_substitute((ROOT / adapter).read_text(encoding="utf-8"))
    script = tmp_path / "substitute_probe.js"
    script.write_text(
        '"use strict";\n'
        + PRELUDE
        + declaration
        + f"\nprocess.stdout.write(substitute({json.dumps(TEMPLATE)}));\n",
        encoding="utf-8",
    )
    result = subprocess.run(
        ["node", str(script)], capture_output=True, text=True, timeout=30, cwd=tmp_path
    )
    assert result.returncode == 0, f"{adapter}: {result.stderr.strip()}"
    assert result.stdout == EXPECTED, adapter


def test_every_javascript_adapter_with_a_step_loop_is_covered():
    # A new adapter that substitutes placeholders must land in ADAPTERS, so this
    # guard cannot quietly shrink to zero cases.
    assert len(ADAPTERS) >= 4
    assert "runner/scripts/adapters/cdt_mcp_adapter.js" in ADAPTERS


def test_the_probe_would_catch_an_undeclared_identifier(tmp_path):
    # Negative control: the same harness on the shape of the regression this
    # file exists for (a `structured ? result... : text` return pasted into the
    # closure) must fail, so a green run above means something.
    script = tmp_path / "negative_probe.js"
    script.write_text(
        '"use strict";\n'
        + PRELUDE
        + "const substitute = (raw) => { let text = String(raw);"
        " return structured ? result.structuredContent : text; };\n"
        "process.stdout.write(substitute('x'));\n",
        encoding="utf-8",
    )
    result = subprocess.run(
        ["node", str(script)], capture_output=True, text=True, timeout=30, cwd=tmp_path
    )
    assert result.returncode != 0
    assert "ReferenceError" in result.stderr


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
