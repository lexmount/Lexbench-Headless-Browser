#!/usr/bin/env python3
"""Compare every legacy task and deterministic report output to a git baseline.

This uses synthetic status rows to cover all legacy report branches without
engine binaries. It is a compatibility regression, never benchmark evidence.

The baseline defaults to `main`, so the receipt covers this branch's edits to
pre-existing files and not just the commits after an intermediate tip.

Covered on both sides, for the default (no `--layer`) selection and for an
explicit `--layer L1 --layer L2` selection:

  * every resolved legacy task record,
  * synthetic `results.jsonl` / `scores.json` / `scorecard.md` / `report.md`
    under both `--score-mode independent` and the default `baseline_checked`,
  * `validate --layer L1 --layer L2` stdout,
  * `run_manifest_payload()`, compared field by field against an explicit list
    of paths allowed to differ. The fixture-tree digest is *not* on that list,
    so adding a layer's fixtures to a legacy run's fingerprint fails here.

Each side reads its own `bench_version` from its own manifest rather than a
pinned literal, so the contracted `0.5.0-exp` bump is exercised. That one string
is the only declared difference in otherwise byte-identical report output; the
receipt records it explicitly and reports both the raw and the version-
normalized comparison.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import pathlib
import subprocess
import sys
import tarfile
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]

# Run-manifest paths that may legitimately differ between the two trees:
# per-run values, the host environment, and the provenance digests of the very
# code and build outputs under test. Everything else must match, including
# `runner.fixtures` — a legacy run must not fingerprint another layer's bytes.
MANIFEST_DIFF_ALLOWED = (
    ("argv",),
    # The manifest file itself gains the L3 layer block and the version bump;
    # `manifest.v0.4.2.json` is the byte-identity receipt for its legacy content,
    # and `resolved_tasks`/`enabled_subsets`/`validate` below prove the legacy
    # selection it produces is unchanged.
    ("bench_manifest", "sha256"),
    ("bench_version",),              # contracted 0.4.2 -> 0.5.0-exp bump
    ("engine_set",),
    ("host",),
    ("run_id",),
    ("runner", "compiled_adapters"),  # built artifacts, absent from a git archive
    ("runner", "harness_pins"),
    ("runner", "node"),
    ("runner", "python"),
    ("runner", "source"),             # digest of the runner tree under test
    ("started_at",),
)

WORKER = r'''
import argparse,hashlib,json,pathlib,sys
root,out,layers=pathlib.Path(sys.argv[1]),pathlib.Path(sys.argv[2]),json.loads(sys.argv[3])
sys.path.insert(0,str(root))
from runner import run,semantics
from tools import report_four_engine
out.mkdir(parents=True,exist_ok=True)
manifest_path=root/'manifest.json'
bench_version=json.loads(manifest_path.read_text(encoding='utf-8'))['bench_version']
(out/'bench_version.txt').write_text(bench_version+'\n')
suite,tasks=run.expand_tasks(manifest_path,requested_layers=layers or None)
assert len(tasks)==1928,f'legacy selection resolved {len(tasks)} tasks'
assert {t.layer for t in tasks}=={'L1','L2'},sorted({t.layer for t in tasks})
map_path,capmap,index=run.semantic_task_index(manifest_path,suite)
snapshot=semantics.capability_map_snapshot(capmap,[t.task_id for t in tasks],path=run.rel_to_repo(map_path),sha256=semantics.sha256_file(map_path))
(out/'resolved_tasks.json').write_text(json.dumps([t.to_run_manifest(index.get(t.task_id)) for t in tasks],sort_keys=True,indent=2)+'\n')
# The real provenance payload, so a legacy run manifest is compared and not
# merely the task list. Engines/k/seed/jobs mirror the published configuration.
args=argparse.Namespace(chrome_gate=None,score_mode='independent',jobs=24,k=3,seed='legacy-frozen',
 host_telemetry='on',resource_profile='off',provenance_level='minimal')
payload=run.run_manifest_payload(args,suite,manifest_path,tasks,list(run.ENGINE_ORDER),
 'legacy-compatibility',True,[],None)
(out/'run_manifest.json').write_text(json.dumps(payload,sort_keys=True,indent=2,default=str)+'\n')
statuses=('pass','pass','fail','timeout','unsupported','crash','infra')
scorecards={}
for score_mode in ('independent','baseline_checked'):
 manifest={'run_id':'legacy-compatibility','bench_id':'agent_browser_bench','bench_version':bench_version,
  'started_at':'2026-12-10T00:00:00Z','selected_engines':list(run.ENGINE_ORDER),'k_runs':3,'seed':'legacy-frozen',
  'enabled_subsets':sorted({t.subset_id for t in tasks}),'score_mode':score_mode,'score_eligible':True,
  'resolved_tasks':[t.to_run_manifest(index.get(t.task_id)) for t in tasks],
  'l2_semantic_capability_map':snapshot,
  'engines':{e:{k:str(v) for k,v in run.ENGINE_DEFS[e].items() if k in {'version','sha256','sha256_12'}} for e in run.ENGINE_ORDER}}
 rows=[]
 for i,task in enumerate(tasks):
  for e,engine in enumerate(run.ENGINE_ORDER):
   for attempt in (1,2,3):
    row=run.attempt_base_result(manifest['run_id'],task,engine,attempt,run.seed_for_attempt('legacy-frozen',task,attempt),
        {'required':True,'status':'pass','chrome_attempt_ref':None},f'{engine}/{task.task_id}/{attempt}')
    status='pass' if engine=='chrome' else statuses[(i+e+attempt)%len(statuses)]
    row.update(status=status,duration_ms=10+i%101,
        failure=None if status=='pass' else run.failure_obj('infra' if status=='infra' else 'cdp_semantic','synthetic compatibility row',origin='legacy_probe'))
    row['score_included']=run.should_include_score(row,task,engine,True,score_mode)
    rows.append(row)
 tag='' if score_mode=='independent' else '.baseline_checked'
 (out/f'results{tag}.jsonl').write_text(''.join(json.dumps(r,sort_keys=True)+'\n' for r in rows))
 scores=run.summarize_results(manifest,rows)
 (out/f'scores{tag}.json').write_text(json.dumps(scores,sort_keys=True,indent=2)+'\n')
 run.write_scorecard(out,manifest,rows,scores)
 scorecards[score_mode]=(out/'scorecard.md').read_text()
 (out/f'report{tag}.md').write_text(report_four_engine.build_report(manifest,rows,scores))
(out/'scorecard.md').write_text(scorecards['independent'])
(out/'scorecard.baseline_checked.md').write_text(scorecards['baseline_checked'])
'''

# Deterministic outputs compared byte for byte on both sides.
COMPARED_FILES = (
    'resolved_tasks.json',
    'results.jsonl',
    'scores.json',
    'scorecard.md',
    'report.md',
    'results.baseline_checked.jsonl',
    'scores.baseline_checked.json',
    'scorecard.baseline_checked.md',
    'report.baseline_checked.md',
)


def flatten(value, prefix=()):  # noqa: ANN001
    """Flatten nested mappings to {path_tuple: leaf} so diffs name a field."""
    if isinstance(value, dict):
        out = {}
        for key in value:
            out.update(flatten(value[key], prefix + (str(key),)))
        return out
    return {prefix: value}


def manifest_differences(before: dict, after: dict) -> list[str]:
    """Paths where two run manifests differ, minus the declared allowlist."""
    left, right = flatten(before), flatten(after)
    paths = sorted(set(left) | set(right))
    differing = [path for path in paths if left.get(path, KeyError) != right.get(path, KeyError)]
    return [
        '.'.join(path)
        for path in differing
        if not any(path[: len(allowed)] == allowed for allowed in MANIFEST_DIFF_ALLOWED)
    ]


def run_side(tree: pathlib.Path, out: pathlib.Path, layers: list[str], env: dict) -> None:
    out.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, '-c', WORKER, str(tree), str(out), json.dumps(layers)],
                   cwd=tree, env=env, check=True)
    validate = subprocess.run(
        [sys.executable, '-m', 'runner.run', 'validate', '--layer', 'L1', '--layer', 'L2'],
                              cwd=tree, env={**env, 'PYTHONPATH': str(tree)},
                              capture_output=True, text=True, check=True)
    (out / 'validate.txt').write_text(validate.stdout)


def compare_selection(out: pathlib.Path, label: str) -> dict:
    comparisons = {}
    for name in (*COMPARED_FILES, 'validate.txt'):
        before = (out / 'baseline' / name).read_bytes()
        after = (out / 'integration' / name).read_bytes()
        base_version = (out / 'baseline' / 'bench_version.txt').read_text().strip()
        head_version = (out / 'integration' / 'bench_version.txt').read_text().strip()
        # The dataset-version bump is the one contracted difference; normalize
        # only that string, so any other byte change still fails.
        normalized = after.replace(head_version.encode(), base_version.encode())
        comparisons[name] = {
            'identical': before == after,
            'identical_modulo_bench_version': before == normalized,
            'bytes': len(after),
            'baseline_sha256': hashlib.sha256(before).hexdigest(),
            'integration_sha256': hashlib.sha256(after).hexdigest(),
        }
    manifests = [json.loads((out / side / 'run_manifest.json').read_text())
                 for side in ('baseline', 'integration')]
    unexpected = manifest_differences(*manifests)
    return {
        'selection': label,
        'bench_version': {'baseline': (out / 'baseline' / 'bench_version.txt').read_text().strip(),
                          'integration': (out / 'integration' / 'bench_version.txt').read_text().strip()},
        'comparisons': comparisons,
        'run_manifest': {
            'allowed_to_differ': ['.'.join(path) for path in MANIFEST_DIFF_ALLOWED],
            'unexpected_differences': unexpected,
            'identical_outside_allowlist': not unexpected,
            'fixtures': {side: manifest.get('runner', {}).get('fixtures')
                         for side, manifest in zip(('baseline', 'integration'), manifests)},
        },
        'passed': not unexpected and all(
            entry['identical_modulo_bench_version'] for entry in comparisons.values()
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', default='main',
                        help='git revision the legacy outputs must still reproduce')
    parser.add_argument('--out', type=pathlib.Path, default=ROOT / 'runs/l3_legacy_regression')
    args = parser.parse_args()
    baseline = subprocess.check_output(['git', 'rev-parse', args.baseline], cwd=ROOT, text=True).strip()
    args.out.mkdir(parents=True, exist_ok=True)
    archive = subprocess.check_output(['git', 'archive', baseline], cwd=ROOT)
    env = dict(os.environ)
    env.pop('LEXBENCH_ENGINE_SET', None)
    env.pop('PYTHONPATH', None)
    selections = {'default': [], 'explicit_l1_l2': ['L1', 'L2']}
    results = {}
    with tempfile.TemporaryDirectory(prefix='l3-legacy-base-') as temporary:
        base = pathlib.Path(temporary)
        with tarfile.open(fileobj=io.BytesIO(archive)) as stream:
            stream.extractall(base, filter='data')
        for label, layers in selections.items():
            out = args.out.resolve() / label
            for tree, side in ((base, 'baseline'), (ROOT, 'integration')):
                run_side(tree, out / side, layers, env)
            results[label] = compare_selection(out, label)
    changed = subprocess.check_output(['git', 'diff', baseline, '--', 'tasks/L1', 'tasks/L2'], cwd=ROOT)
    frozen = subprocess.check_output(['git', 'show', f'{baseline}:manifest.json'], cwd=ROOT)
    historical = (ROOT / 'manifest.v0.4.2.json').read_bytes()
    receipt = {'baseline': baseline, 'baseline_ref': args.baseline,
               'baseline_is_ancestor_of_head': subprocess.run(
                   ['git', 'merge-base', '--is-ancestor', baseline, 'HEAD'], cwd=ROOT).returncode == 0,
               'legacy_tasks': 1928, 'synthetic_attempts': 1928 * 4 * 3,
               'score_modes': ['independent', 'baseline_checked'],
               'task_files_identical': not changed, 'historical_manifest_identical': frozen == historical,
               'selections': results,
               'purpose': 'compatibility regression with synthetic rows; not engine performance evidence'}
    receipt['passed'] = bool(not changed and frozen == historical
                             and all(entry['passed'] for entry in results.values()))
    (args.out / 'comparison.json').write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n')
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
