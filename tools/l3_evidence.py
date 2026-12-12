"""Export a content-free five-engine L3 report from a complete runner directory."""
from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
from pathlib import Path

from runner import l3_report

ROOT = Path(__file__).resolve().parents[1]


def export(run: Path, out: Path) -> None:
    manifest = json.loads((run / "run_manifest.json").read_text())
    rows = [json.loads(line) for line in (run / "results.jsonl").read_text().splitlines()]
    engines = json.loads((ROOT / "config/l3_engines.json").read_text())["engines"]
    tasks = {task["task_id"]: task for task in manifest["resolved_tasks"]}
    if set(engines) != set(manifest["selected_engines"]) or not manifest["score_eligible"]:
        raise ValueError("Expected a score-eligible five-engine run")
    for engine, pin in engines.items():
        recorded = manifest["engines"][engine]
        if (recorded["sha256"], recorded["version"]) != (pin["sha256"], pin["version"]):
            raise ValueError(f"Engine pin mismatch for {engine}")
    for task in tasks.values():
        path = ROOT / task["path"]
        if task["layer"] != "L3" or hashlib.sha256(path.read_bytes()).hexdigest() != task["sha256"]:
            raise ValueError(f"Task pin mismatch for {task['task_id']}")

    attempts = {}
    endpoints = set()
    profiles = set()
    for row in rows:
        engine = row["engine"]
        key = (row["task_id"], engine, row["attempt"])
        if key in attempts or row["fallback_used"] or row["layer"] != "L3":
            raise ValueError(f"Duplicate, fallback or foreign row {key}")
        provenance = row["engine_provenance"]
        if provenance["binary_sha256"] != engines[engine]["sha256"]:
            raise ValueError(f"Unexpected binary for {key}")
        storage = provenance["l3_storage"]
        if not all(storage.get(name) for name in ("fresh_process", "fresh_home_xdg_tmp", "exclusive_port_lease", "supported")):
            raise ValueError(f"Missing isolation evidence for {key}")
        profiles.add(storage["root"])
        if engine == "chrome":
            endpoints.add(provenance["browser_ws"])
            if row["l3"].get("oracle_break"):
                raise ValueError(f"Chrome oracle break for {key}")
        attempts[key] = row
    if set(attempts) != set(itertools.product(tasks, engines, (1, 2, 3))):
        raise ValueError("Expected three distinct attempts for every engine and task")
    if len(profiles) != len(rows) or len(endpoints) != 3 * len(tasks):
        raise ValueError("Reused storage root or Chrome endpoint")
    summary = l3_report.summarize(manifest, rows)
    if not summary["chrome_gate"]["passed"]:
        raise ValueError("Chrome qualification failed")

    out.mkdir(parents=True, exist_ok=True)
    lines = ["# Five-engine L3 results", "", f"Run `{manifest['run_id']}`, {len(rows):,} attempts.", ""]
    l3_report.append_scorecard(lines, summary)
    (out / "report.md").write_text("\n".join(lines))
    with (out / "attempts.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["subset", "task", "engine", "attempt_1", "attempt_2", "attempt_3", "gradable", "passed_all"])
        for task_id, engine in itertools.product(sorted(tasks), engines):
            verdict = summary["verdicts"][f"{engine}:{task_id}"]
            statuses = []
            for attempt in (1, 2, 3):
                row = attempts[task_id, engine, attempt]
                origin = (row.get("failure") or {}).get("origin")
                statuses.append(row["status"] + ("/" + origin if origin else ""))
            writer.writerow([tasks[task_id]["subset_id"], task_id, engine, *statuses,
                             verdict["gradable"], verdict["pass_3"] if verdict["gradable"] else ""])
    receipt = {
        "run": manifest["run_id"],
        "attempts": len(rows),
        "bindings": len(tasks),
        "chrome_qualified_episodes": len(summary["chrome_gate"]["episodes"]),
        "unique_storage_roots": len(profiles),
        "unique_chrome_websockets": len(endpoints),
        "by_lane": summary["by_lane"],
        "engine_sha256": {engine: pin["sha256"] for engine, pin in engines.items()},
        "runner_sha256": manifest["runner"]["source"]["tree_sha256"],
        "fixtures_sha256": manifest["runner"]["fixtures"]["tree_sha256"],
        "input_sha256": {name: hashlib.sha256((run / name).read_bytes()).hexdigest()
                         for name in ("results.jsonl", "run_manifest.json")},
    }
    (out / "evidence.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    export(args.run, args.out)
