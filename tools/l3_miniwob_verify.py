#!/usr/bin/env python3
"""Development MiniWoB smoke check using shared hooks; never gate evidence."""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools.l3_miniwob_server import MiniwobServer, MiniwobStore, load_specs


def tree_digest(paths: list[pathlib.Path]) -> str:
    digest = hashlib.sha256()
    files = sorted({p for root in paths for p in (root.rglob("*") if root.is_dir() else [root])
                    if p.is_file() and "__pycache__" not in p.parts})
    for path in files:
        digest.update(path.relative_to(ROOT).as_posix().encode() + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def input_digests() -> dict[str, str]:
    return {"fixtures_sha256": tree_digest([ROOT / "fixtures/l3/miniwob"]),
            "episodes_sha256": tree_digest([ROOT / "tasks/L3/miniwob"]),
            "verification_code_sha256": tree_digest([ROOT / "tools/l3_miniwob_verify.py", ROOT / "tools/l3_miniwob_verify.cjs", ROOT / "tools/l3_miniwob_server.py", ROOT / "runner/scripts/lib/l3_oracle.js", ROOT / "runner/scripts/lib/l3_drivers.js"])}


def default_chrome() -> pathlib.Path:
    from runner.run import ENGINE_DEFS
    return pathlib.Path(ENGINE_DEFS["chrome"]["binary"])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chrome", type=pathlib.Path)
    parser.add_argument("--filter", default="", help="episode-id substring, for development")
    parser.add_argument("--attempts", type=int, default=1, choices=[1, 3], help="development repetitions; never a gate")
    parser.add_argument("--report", type=pathlib.Path, help="write development diagnostics")
    args = parser.parse_args()
    specs = [s for s in load_specs() if args.filter in s["episode_id"]]
    if not specs:
        parser.error("no episodes selected")
    chrome = args.chrome or default_chrome()
    inputs = input_digests()
    store = MiniwobStore(specs)
    server = MiniwobServer(store)
    base_url = server.start()
    attempts = []
    for spec in specs:
        for attempt in range(1, args.attempts + 1):
            session = f"verify_{spec['episode_id']}_{attempt}"
            store.begin(session, spec["episode_id"], spec["env"]["seed"])
            attempts.append({"spec": spec, "attempt": attempt, "session": session})
    rows = []
    try:
        with tempfile.TemporaryDirectory(prefix="lexbench-miniwob-") as artifacts:
            proc = subprocess.Popen(["node", str(ROOT / "tools/l3_miniwob_verify.cjs")],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, text=True, cwd=ROOT)
            assert proc.stdin is not None and proc.stdout is not None
            proc.stdin.write(json.dumps({"base_url": base_url, "chrome": str(chrome),
                                         "attempts": attempts, "artifact_dir": artifacts}))
            proc.stdin.close()
            for line in proc.stdout:
                row = json.loads(line)
                # Gate on the server's stored receipt as well as the browser's diagnostic.
                state = store.state(row["session"])
                receipt = (state or {}).get("submissions", [])
                row["ok"] = row["ok"] and len(receipt) == 1 and receipt[0]["server_success"] is True
                rows.append(row)
                if not row["ok"]:
                    print(f"FAIL {row['episode_id']} #{row['attempt']} step={row.get('step_index')}: {row.get('error', row.get('server_receipt', {}).get('checks'))}", flush=True)
                elif row["attempt"] == args.attempts:
                    print(f"PASS {row['episode_id']} {args.attempts}/{args.attempts}", flush=True)
            returncode = proc.wait(timeout=15)
            assert proc.stderr is not None
            verifier_stderr = proc.stderr.read()
            if verifier_stderr:
                print(verifier_stderr, file=sys.stderr)
    finally:
        server.stop()
    complete = returncode == 0 and len(rows) == len(attempts) and all(r["ok"] for r in rows)
    # Across fresh contexts, each seed must yield the same submission and goal checks.
    deterministic = all(len({json.dumps(r.get("server_receipt", {}).get("submission"), sort_keys=True)
                             for r in rows if r["episode_id"] == s["episode_id"]}) == 1 for s in specs)
    inputs_unchanged = inputs == input_digests()
    complete = complete and deterministic and inputs_unchanged
    report = {"schema_version": 1, "driver": "playwright", "chrome_version": subprocess.check_output([str(chrome), "--version"], text=True).strip(),
              "chrome_sha256": hashlib.sha256(chrome.read_bytes()).hexdigest(),
              "episodes": len(specs), "attempts_per_episode": args.attempts,
              "attempts": len(rows), "passed_attempts": sum(r["ok"] for r in rows),
              "selection_filter": args.filter, "inputs": inputs, "inputs_unchanged": inputs_unchanged,
              "identical_submissions": deterministic,
              "verifier_exit_code": returncode, "verifier_stderr": verifier_stderr,
              "chrome_gate": "not_gated", "development_check": "pass" if complete else "fail",
              "results": [{k: v for k, v in r.items() if k not in {"session"}} for r in rows]}
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(f"MiniWoB development check: {report['passed_attempts']}/{len(attempts)} attempts; {report['development_check']}; gate=not_gated; identical submissions={deterministic}")
    return 0 if complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
