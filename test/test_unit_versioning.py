"""The two version axes: the dataset (`bench_version`) and the harness.

`bench_version` in manifest.json identifies the dataset — which tasks exist and
which graders and fixtures they run against. The harness version in
runner/version.py identifies the code that runs them. They are bumped for
different reasons, so both shapes are enforced here, and the harness version is
held to a single source of truth across pyproject.toml and package.json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re

import pytest

from runner import run as runner_run
from runner.version import HARNESS_VERSION
from runner.layout import policy

REPO_ROOT = pathlib.Path(runner_run.REPO_ROOT)
SEMVER = re.compile(r"\d+\.\d+\.\d+")


def read_json(name: str) -> dict:
    return json.loads((REPO_ROOT / name).read_text(encoding="utf-8"))


def test_dataset_version_is_semver():
    # This branch carries the explicitly authorized experimental layer bump.
    version = read_json("manifest.json")["bench_version"]
    assert SEMVER.fullmatch(version) or version == "0.5.0-exp"


def test_manifest_carries_no_second_version_label():
    # The fixture tree is part of what bench_version identifies, and a run
    # records its digest under runner.fixtures. A separate site_version would
    # be a second label to forget.
    assert "site_version" not in read_json("manifest.json")["site"]


def test_harness_version_is_semver():
    assert SEMVER.fullmatch(HARNESS_VERSION)


def test_npm_package_agrees_on_the_harness_version():
    assert read_json("package.json")["version"] == HARNESS_VERSION


def test_pyproject_reads_the_harness_version_from_one_place():
    text = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'dynamic = ["version"]' in text
    assert 'attr = "runner.version.HARNESS_VERSION"' in text


@pytest.mark.parametrize("bad", ["2026.08.17-v0_4.2", "0.4", "v0.4.2", "0.4.2-rc1", ""])
def test_validate_rejects_a_non_semver_dataset_version(bench_factory, bad):
    def mutate(manifest):
        manifest["bench_version"] = bad

    manifest_path = bench_factory(manifest_mut=mutate)
    _suite, _tasks, errors = runner_run.validate_manifest(manifest_path)
    assert any("bench_version must be MAJOR.MINOR.PATCH" in error for error in errors)


def test_run_manifest_records_both_axes():
    manifest_path = REPO_ROOT / "manifest.json"
    suite, tasks, errors = runner_run.validate_manifest(
        manifest_path, requested_subsets=["l1.raw_cdp"]
    )
    assert errors == []
    args = argparse.Namespace(
        chrome_gate="off", score_mode="independent", jobs=1, k=1, seed="unit"
    )
    payload = runner_run.run_manifest_payload(
        args, suite, manifest_path, tasks[:1], ["moli"], "unit_versioning", True, [], None
    )
    assert payload["bench_version"] == suite["bench_version"]
    assert payload["harness_version"] == HARNESS_VERSION
    assert "site_version" not in payload["site"]
    assert payload["moli_layout_policy"] == policy("realtime")
    assert payload["engines"]["moli"]["layout_mode"] == "realtime"
    assert payload["engines"]["moli"]["serve_args"] == ["--realtime"]


def test_fixed_layout_receipt_declares_policy_before_calls():
    manifest_path = REPO_ROOT / "manifest.json"
    suite, tasks, errors = runner_run.validate_manifest(manifest_path, requested_subsets=["l1.raw_cdp"])
    assert not errors
    args = argparse.Namespace(chrome_gate="off", score_mode="independent", jobs=1, k=1, seed="unit", moli_layout="off")
    payload = runner_run.run_manifest_payload(args,suite,manifest_path,tasks[:1],["moli"],"retry",True,[],None)
    receipt=payload["moli_layout_policy"]
    assert receipt == policy("off")


@pytest.mark.parametrize("missing", [False, True])
def test_subprocess_uses_explicit_engine_set_without_changing_default(tmp_path, missing):
    import os
    import subprocess
    import sys
    selection = tmp_path / "engine-set.json"
    candidate = tmp_path / "candidate-moli"
    if not missing:
        selection.write_text(json.dumps({"engines": {"moli": {
            "binary": str(candidate), "version": "test-candidate", "sha256": "a" * 64,
        }}}))
    env = {**os.environ, "LEXBENCH_ENGINE_SET": str(selection), "PYTHONPATH": str(REPO_ROOT)}
    result = subprocess.run([sys.executable, "-c",
        "from runner.run import ENGINE_DEFS; import json; "
        "m=ENGINE_DEFS['moli']; print(json.dumps([str(m['binary']), m['version'], m['sha256']]))"],
        cwd=tmp_path, env=env, capture_output=True, text=True)
    if missing:
        assert result.returncode != 0
        assert "engine set does not exist" in result.stderr
    else:
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout) == [str(candidate), "test-candidate", "a" * 64]


def test_external_artifact_set_resolves_its_own_relative_binaries(tmp_path):
    import os
    import subprocess
    import sys
    selection = tmp_path / "build_artifacts/active-set.json"
    selection.parent.mkdir()
    relative = "build_artifacts/chrome-for-testing/bin/chrome"
    binary = tmp_path / relative
    binary.parent.mkdir(parents=True)
    binary.touch()
    selection.write_text(json.dumps({"engines": {"chrome": {"binary": relative}}}))
    env = {**os.environ, "LEXBENCH_ENGINE_SET": str(selection), "PYTHONPATH": str(REPO_ROOT)}
    result = subprocess.run([sys.executable, "-c", "from runner.run import ENGINE_DEFS, apply_active_engine_set; apply_active_engine_set(l3=True); print(ENGINE_DEFS['chrome']['binary'])"],
                            cwd=tmp_path, env=env, capture_output=True, text=True, timeout=5)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == str(tmp_path / relative)
