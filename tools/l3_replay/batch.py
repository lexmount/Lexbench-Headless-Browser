"""Record independent sites concurrently, each site's recipes serially.

Receipts and failures go under ignored runs/. This never bypasses a failed
capture and never freezes a partial capture as a scored episode.
"""
import argparse
import concurrent.futures
import json
import os
import pathlib
import subprocess
import sys
import time

from tools.l3_replay.record import ROOT, load_recipe, tool_digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", type=pathlib.Path, required=True)
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--recapture", action="store_true")
    parser.add_argument("recipes", nargs="*", type=pathlib.Path)
    args = parser.parse_args()
    recipes = args.recipes or sorted((ROOT / "config/l3_replay/recipes").glob("*.json"))
    groups = {}
    for path in recipes:
        recipe = load_recipe(path)
        groups.setdefault(recipe["site"], []).append((path, recipe))
    args.receipt.parent.mkdir(parents=True, exist_ok=True)

    def capture_site(items):
        rows = []
        blocked = None
        for path, recipe in items:
            aid = recipe["archive_id"]
            if blocked:
                row = {"archive_id": aid, "status": "excluded_capture", "detail": blocked}
            elif (ROOT / f"tasks/L3/real_replay/{aid}.episode.json").exists() and not args.recapture:
                row = {"archive_id": aid, "status": "already_frozen"}
            else:
                recorder = "tools.l3_replay.record" if recipe["recorder_sha256"] == tool_digest() else "tools.l3_replay.rebuild"
                proc = subprocess.run([sys.executable, "-m", recorder, str(path), "--freeze", "--replace"],
                                      cwd=ROOT, capture_output=True, text=True)
                row = {"archive_id": aid, "status": "captured" if proc.returncode == 0 else "excluded_capture",
                       "detail": (proc.stdout if proc.returncode == 0 else proc.stderr)[-1500:]}
                if proc.returncode and any(s in proc.stderr for s in ("blocked by site", "robots unavailable:")):
                    blocked = "Site capture stopped after a challenge/rate limit/robots transport failure; see " + aid
            rows.append(row)
            print(json.dumps(row), flush=True)
            time.sleep(15 if recipe["site"] == "arxiv" else 2)
        return rows

    rows = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = [pool.submit(capture_site, items) for items in groups.values()]
        for future in concurrent.futures.as_completed(futures):
            rows.extend(future.result())
            args.receipt.write_text(json.dumps(sorted(rows, key=lambda r: r["archive_id"]), indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
