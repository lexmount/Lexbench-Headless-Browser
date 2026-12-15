#!/usr/bin/env python3
"""Development wrapper around the normal L3 runner; extra summaries are non-evidence."""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fixtures.l3.apps import cases
from tools.l3_apps_generate import APPS_ROOT, EPISODES, core_episode_paths, products, validate


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree_hash(paths):
    return hashlib.sha256("".join(f"{p.relative_to(ROOT)}:{sha256(p)}\n" for p in sorted(paths)).encode()).hexdigest()


def content_hashes():
    files = [p for p in APPS_ROOT.rglob("*") if p.is_file()
             and not {"node_modules", "__pycache__"}.intersection(p.parts)]
    return {"production_sha256": tree_hash(p for p in files if "production" in p.parts),
            "source_sha256": tree_hash(p for p in files if "production" not in p.parts),
            "specs_sha256": tree_hash(EPISODES.glob("*.episode.json"))}


def checked_results(run_dir, specs):
    expected = {(f"l3_{spec['episode_id']}__{driver}", attempt)
                for spec in specs for driver in spec["drivers"] for attempt in (1, 2, 3)}
    rows = [json.loads(line) for line in (run_dir / "results.jsonl").read_text().splitlines()]
    actual = {(row["task_id"], row["attempt"]) for row in rows}
    gate = json.loads((run_dir / "l3_gate.json").read_text())
    if (len(rows) != len(expected) or actual != expected or not gate["passed"]
            or any(row["engine"] != "chrome" or row["status"] != "pass" or row.get("fallback_used")
                   or row.get("l3", {}).get("oracle_break")
                   or row.get("l3", {}).get("diagnostics", {}).get("oracle_break") for row in rows)):
        raise ValueError("incomplete or failing integrated Chrome qualification")
    return sorted(rows, key=lambda row: (row["task_id"], row["attempt"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", choices=tuple(cases.APPS))
    parser.add_argument("--episode", action="append", help="exact app episode id; repeat to select several")
    parser.add_argument("--k", type=int, choices=(3,), default=3)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--output", type=pathlib.Path, default=ROOT / "runs/l3-apps-review-chrome")
    parser.add_argument("--summary", type=pathlib.Path, help="write a non-evidence development summary for the full passing corpus")
    args = parser.parse_args()
    if not 1 <= args.jobs <= 8:
        parser.error("--jobs must be in 1..8")
    for path, body in products().items():
        if not path.is_file() or path.read_bytes() != body:
            parser.error(f"stale/missing generated content: {path.relative_to(ROOT)}")
    specs = []
    for c in cases.cases():
        path = EPISODES / f"{c['id']}.episode.json"
        spec = json.loads(path.read_text())
        errors = validate(spec, path)
        if errors:
            parser.error("\n".join(errors))
        if args.app and c["app"] != args.app:
            continue
        if args.episode and c["id"] not in args.episode:
            continue
        specs.append(spec)
    if not specs or (args.episode and set(args.episode) != {s["episode_id"] for s in specs}):
        parser.error("empty selection or unknown episode id")
    if args.summary and len(specs) != 70:
        parser.error("development summary requires all 70 app episodes")
    # Retain and exercise core's four-driver demo in a full qualification run.
    if len(specs) == 70:
        for path in core_episode_paths():
            specs.append(json.loads(path.read_text()))
    subprocess.run(["npm", "run", "check-build", "--prefix", str(APPS_ROOT)],
                   cwd=ROOT, check=True, timeout=60)
    before = content_hashes()
    output = args.output.resolve()
    from runner import run
    output = output.with_name(run.compact_run_id(output.name))
    command = ["run", "--subset", "l3.apps",
               "--engines", "chrome", "--k", "3", "--jobs", str(args.jobs),
               "--out", str(output.parent), "--run-id", output.name, "--run-id-conflict", "error",
               "--seed", "apps-review", "--no-progress"]
    for spec in specs:
        for driver in spec["drivers"]:
            command += ["--task", f"l3_{spec['episode_id']}__{driver}"]
    # Keep orchestration in core. Its per-attempt hard deadline also bounds
    # process-session cleanup; no extra parent can orphan detached engines.
    if run.main(command) != 0:
        raise SystemExit(f"Integrated Chrome gate failed; diagnostics: {output}")
    rows = checked_results(output, specs)
    if before != content_hashes():
        raise SystemExit("App content changed during qualification; rerun the gate")
    manifest = json.loads((output / "run_manifest.json").read_text())
    if manifest["runner"]["source"]["tree_sha256"] != run.runner_source_provenance()["tree_sha256"]:
        raise SystemExit("Shared runner source changed during qualification; rerun the gate")
    if args.summary:
        evidence = {"schema_version": 2, "gate": "not_authoritative", "development_summary": True,
                    "scored": False, "runner_gate_passed": True, "qualification_path": "runner.run",
                    "k": 3, "episodes": 70, "core_demo_included": True,
                    "core_episodes": [json.loads(path.read_text())["episode_id"] for path in core_episode_paths()],
                    "attempts": len(rows), "passed": len(rows), "engines": manifest["engines"],
                    **before, "runner_source_sha256": manifest["runner"]["source"]["tree_sha256"],
                    "run_manifest_sha256": sha256(output / "run_manifest.json"),
                    "gate_sha256": sha256(output / "l3_gate.json"),
                    "results_sha256": sha256(output / "results.jsonl"),
                    "results": [{"episode_id": row["l3"]["episode_id"], "driver": row["l3"]["driver"],
                                 "attempt": row["attempt"], "status": row["status"],
                                 "state_sha256": row["l3"]["state_sha256"]} for row in rows]}
        args.summary.parent.mkdir(parents=True, exist_ok=True)
        args.summary.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n")
    print(f"Integrated Chrome gate: {len(rows)}/{len(rows)} attempts passed; {output}")


if __name__ == "__main__":
    main()
