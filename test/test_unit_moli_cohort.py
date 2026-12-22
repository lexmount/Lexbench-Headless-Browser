"""The historical failure cohort is selected solely from Moli outcomes."""
import json

import pytest

from tools import run_moli_cohort as cohort


def write_cohort(tmp_path, monkeypatch, selected):
    manifest = json.dumps({
        "engines": {"moli": {"role": "native_candidate"}},
        "layers": [{"subsets": [{"task_glob": "tasks/*.json"}]}],
    })
    (tmp_path / "manifest.json").write_text(manifest)
    baseline = tmp_path / "baseline.json"
    baseline.write_text(manifest)
    monkeypatch.setattr(cohort, "BASELINE_MANIFEST", baseline)
    task_file = tmp_path / "task-ids.txt"
    task_file.write_text("\n".join(selected) + "\n")
    source = tmp_path / "runs" / "historical" / "results.jsonl"
    source.parent.mkdir(parents=True)
    rows = []
    for task, statuses in {
        "failed": ["fail", "fail", "fail"],
        "mixed": ["pass", "fail", "pass"],
        "passed": ["pass", "pass", "pass"],
    }.items():
        rows.extend({"engine": "moli", "task_id": task, "status": status} for status in statuses)
    rows.extend({"engine": "chrome", "task_id": "failed", "status": "fail"} for _ in range(3))
    source.write_text("".join(json.dumps(row) + "\n" for row in rows))
    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps({
        "task_ids_file": task_file.name,
        "task_ids_sha256": cohort.file_sha256(task_file),
        "task_count": len(selected),
        "bench_manifest_sha256": cohort.file_sha256(baseline),
        "selected_engines": ["moli"],
        "source_run_id": "historical",
        "source_results_sha256": cohort.file_sha256(source),
        "source_attempts_per_task": 3,
    }))
    monkeypatch.setattr(cohort, "ROOT", tmp_path)
    monkeypatch.setattr(cohort, "PROFILE", profile)


def test_cohort_includes_mixed_moli_outcomes_and_chrome_failures(tmp_path, monkeypatch):
    write_cohort(tmp_path, monkeypatch, ["failed", "mixed"])
    assert cohort.frozen_tasks()[1] == ["failed", "mixed"]


def test_unselected_engine_does_not_change_frozen_tasks(tmp_path, monkeypatch):
    write_cohort(tmp_path, monkeypatch, ["failed", "mixed"])
    path = tmp_path / "manifest.json"
    manifest = json.loads(path.read_text())
    manifest["engines"]["diting"] = {"role": "native_candidate"}
    path.write_text(json.dumps(manifest, indent=2, sort_keys=True))

    profile, tasks = cohort.frozen_tasks()
    assert tasks == ["failed", "mixed"]
    assert profile["bench_manifest_sha256"] == cohort.file_sha256(cohort.BASELINE_MANIFEST)
    assert profile["current_manifest_sha256"] == cohort.file_sha256(path)


@pytest.mark.parametrize("change", ["task_glob", "moli", "missing_moli", "baseline"])
def test_cohort_rejects_changes_to_frozen_inputs(tmp_path, monkeypatch, change):
    write_cohort(tmp_path, monkeypatch, ["failed", "mixed"])
    path = tmp_path / "manifest.json"
    manifest = json.loads(path.read_text())
    if change == "task_glob":
        manifest["layers"][0]["subsets"][0]["task_glob"] = "other/*.json"
    elif change == "moli":
        manifest["engines"]["moli"]["role"] = "other"
    elif change == "missing_moli":
        del manifest["engines"]["moli"]
    else:
        cohort.BASELINE_MANIFEST.write_text("{}")
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="benchmark"):
        cohort.frozen_tasks()


@pytest.mark.parametrize("selected", [["mixed"], ["failed"], ["failed", "mixed", "passed"]])
def test_cohort_rejects_missing_failures_and_added_passes(tmp_path, monkeypatch, selected):
    write_cohort(tmp_path, monkeypatch, selected)
    with pytest.raises(ValueError, match="all historical Moli cases"):
        cohort.frozen_tasks()


def test_checked_in_cohort_keeps_all_372_failures():
    profile, task_ids = cohort.frozen_tasks()
    assert profile["chrome_baseline"] == "off"
    assert profile["task_count"] == 372
    assert "pw_raw_browser_getbrowsercommandline" in task_ids
    assert "pw_raw_schema_getdomains" in task_ids


@pytest.mark.parametrize('child_failure', [False, True])
@pytest.mark.parametrize('requested', ['release-1_1_9', 'Release__119', 'x' * 80])
@pytest.mark.parametrize('mode', [None, 'off', 'on', 'realtime'])
def test_run_paths_and_receipts_use_the_runner_id(tmp_path, monkeypatch, requested, child_failure, mode):
    from runner.run import compact_run_id
    binary = tmp_path / 'moli'
    binary.write_text('binary')
    binary.chmod(0o755)
    driver = tmp_path / 'build_artifacts/chromedriver/bin/chromedriver'
    driver.parent.mkdir(parents=True)
    driver.write_text('driver')
    driver.chmod(0o755)
    profile_file = tmp_path / 'profile.json'
    profile_file.write_text('{}')
    profile = dict(task_ids_sha256='tasks', bench_manifest_sha256='bench', current_manifest_sha256='current',
                   score_mode='independent', chrome_baseline='off', seed='test',
                   attempts_per_task=3, jobs=1, host_telemetry='off',
                   resource_profile='off', provenance_level='minimal')
    monkeypatch.setattr(cohort, 'ROOT', tmp_path)
    monkeypatch.setattr(cohort, 'PROFILE', profile_file)
    monkeypatch.setattr(cohort, 'frozen_tasks', lambda: (profile, ['one']))
    monkeypatch.setattr(cohort.subprocess, 'check_output',
                        lambda cmd, **kw: 'ChromeDriver 153.0' if cmd[0] == str(driver) else 'moli 1.1.9')
    original = tmp_path / 'original-moli'
    original.write_text('original binary')
    link = tmp_path / 'build_artifacts/moli/bin/moli'
    link.parent.mkdir(parents=True)
    link.symlink_to(original)
    active = tmp_path / 'build_artifacts/active-set.json'
    active.write_text('{"name": "original", "engines": {}}')
    original_active = active.read_bytes()
    monkeypatch.setenv('GEM_HOME', '/configured/gems')
    monkeypatch.setenv('PATH', '/configured/bin')
    invoked = []
    expected_mode = mode or 'realtime'

    def execute(command, **kwargs):
        requested_id = command[command.index('--run-id') + 1]
        invoked.append(requested_id)
        assert command[command.index('--moli-layout') + 1] == expected_mode
        assert link.is_symlink() and link.resolve() == original
        assert active.read_bytes() == original_active
        assert kwargs['env']['GEM_HOME'] == '/configured/gems'
        assert kwargs['env']['PATH'] == '/configured/bin'
        selection = json.loads(cohort.Path(kwargs['env']['LEXBENCH_ENGINE_SET']).read_text())
        assert selection['engines']['moli']['binary'] == str(binary)
        if child_failure:
            raise cohort.subprocess.CalledProcessError(1, command)
        run_dir = tmp_path / 'runs' / compact_run_id(requested_id)
        run_dir.mkdir()
        manifest = dict(completion_status='completed', completed_result_rows=3,
                        bench_manifest={'sha256': 'current'},
                        engines={'moli': dict(sha256=cohort.file_sha256(binary),
                                              layout_mode=expected_mode,
                                              serve_args={'off': [], 'on': ['--layout'],
                                                          'realtime': ['--realtime']}[expected_mode])})
        (run_dir / 'run_manifest.json').write_text(json.dumps(manifest))

    monkeypatch.setattr(cohort.subprocess, 'run', execute)
    argv = ['run_moli_cohort.py', str(binary), requested]
    if mode is not None:
        argv += ['--moli-layout', mode]
    monkeypatch.setattr(cohort.sys, 'argv', argv)
    if child_failure:
        with pytest.raises(cohort.subprocess.CalledProcessError):
            cohort.main()
    else:
        cohort.main()
    assert link.is_symlink() and link.resolve() == original
    assert active.read_bytes() == original_active
    assert original.read_text() == 'original binary'
    canonical = compact_run_id(requested)
    assert invoked == [canonical]
    conditions = json.loads((tmp_path / 'runs' / f'{canonical}.conditions.json').read_text())
    assert conditions['run_id'] == canonical
    assert conditions['bench_manifest_sha256'] == 'current'
    assert conditions['moli_layout'] == expected_mode
    with pytest.raises(ValueError, match='run already exists'):
        cohort.main()
    assert invoked == [canonical]
