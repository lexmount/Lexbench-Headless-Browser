from __future__ import annotations

import pytest

from runner import run


@pytest.mark.parametrize("manifest", ["build_artifacts/active-set.json", "build_artifacts/sets/pinned/set.json"])
def test_external_artifact_set_paths_use_owning_checkout(monkeypatch, tmp_path, manifest):
    monkeypatch.setattr(run, "ACTIVE_ENGINE_SET_PATH", tmp_path / "external" / manifest)
    assert run.active_engine_set_root() == tmp_path / "external"


def test_adhoc_engine_set_keeps_repository_relative_paths(monkeypatch, tmp_path):
    monkeypatch.setattr(run, "ACTIVE_ENGINE_SET_PATH", tmp_path / "local.json")
    assert run.active_engine_set_root() == run.REPO_ROOT
