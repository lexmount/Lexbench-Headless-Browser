"""Development provenance index over existing normal-runner Chrome gates.

This is non-evidence and neither executes nor grades an episode. The normal
runner's complete l3_gate.json and raw attempts are authoritative. Historical
subset indexes do not qualify a later integrated source tree.
"""
import argparse
import hashlib
import json
import pathlib

from runner import l3
from tools.l3_replay.record import ROOT


def qualification(spec_path, run_dir):
    spec = json.loads(spec_path.read_text())
    manifest = json.loads((run_dir / "run_manifest.json").read_text())
    gate = json.loads((run_dir / "l3_gate.json").read_text())
    digest = hashlib.sha256(spec_path.read_bytes()).hexdigest()
    resolved = [t for t in manifest["resolved_tasks"] if t.get("l3", {}).get("episode_id") == spec["episode_id"]]
    if not resolved or any(t["l3"]["spec_sha256"] != digest for t in resolved):
        return None
    rows = [json.loads(line) for line in (run_dir / "results.jsonl").read_text().splitlines()]
    rows = [r for r in rows if r.get("l3", {}).get("episode_id") == spec["episode_id"] and r["engine"] == "chrome"]
    if not gate["episodes"].get(spec["episode_id"], {}).get("passed"):
        return None
    drivers = {}
    for driver in spec["drivers"]:
        trials = [r for r in rows if r["l3"]["driver"] == driver]
        if (len(trials) != 3 or {r["attempt"] for r in trials} != {1, 2, 3}
                or any(r["status"] != "pass" or r["l3"].get("archive", {}).get("sha256") != spec["env"]["archive"]["sha256"] for r in trials)):
            return None
        hashes = {r["l3"].get("state_sha256") for r in trials}
        if len(hashes) != 1 or None in hashes:
            return None
        drivers[driver] = {"trials": 3, "passed": 3, "state_sha256": hashes.pop(),
                           "served_min": min(r["l3"]["replay"]["served"] for r in trials),
                           "missed_max": max(r["l3"]["replay"]["missed"] for r in trials)}
    if len({d["state_sha256"] for d in drivers.values()}) != 1:
        return None
    archive = spec["env"]["archive"]
    return {"episode_id": spec["episode_id"], "spec_sha256": digest, "archive_sha256": archive["sha256"],
            "recipe_sha256": hashlib.sha256((ROOT / archive["recipe"]).read_bytes()).hexdigest(),
            "run_id": manifest["run_id"], "drivers": drivers,
            "chrome": manifest["engines"]["chrome"]}


def mcp_observation_check(spec_path, run_dir, full_gate):
    """Additional regression evidence; never substitutes for a four-driver gate."""
    spec = json.loads(spec_path.read_text())
    driver = "chrome_devtools_mcp"
    if set(full_gate["drivers"]) != set(spec["drivers"]) or driver not in full_gate["drivers"]:
        return None
    manifest = json.loads((run_dir / "run_manifest.json").read_text())
    digest = hashlib.sha256(spec_path.read_bytes()).hexdigest()
    binary = full_gate["chrome"].get("sha256")
    selected = [t for t in manifest["resolved_tasks"] if t.get("l3", {}).get("episode_id") == spec["episode_id"]
                and t["l3"].get("driver") == driver]
    if (len(selected) != 1 or selected[0]["l3"].get("spec_sha256") != digest or not binary
            or manifest["engines"]["chrome"].get("sha256") != binary):
        return None
    rows = [json.loads(line) for line in (run_dir / "results.jsonl").read_text().splitlines()]
    rows = [r for r in rows if r.get("l3", {}).get("episode_id") == spec["episode_id"]
            and r["l3"].get("driver") == driver and r["engine"] == "chrome"]
    expected = full_gate["drivers"][driver]["state_sha256"]
    if (len(rows) != 3 or {r["attempt"] for r in rows} != {1, 2, 3}
            or any(r["status"] != "pass" or r.get("fallback_used")
                   or r["l3"].get("archive", {}).get("sha256") != spec["env"]["archive"]["sha256"]
                   or r["l3"].get("state_sha256") != expected for r in rows)):
        return None
    return {"run_id": manifest["run_id"], "driver": driver, "trials": 3, "passed": 3,
            "state_sha256": expected, "matches_complete_four_driver_gate": True}


def latest_matching_run(spec_path, runs, *, driver=None):
    spec = json.loads(spec_path.read_text())
    digest = hashlib.sha256(spec_path.read_bytes()).hexdigest()
    for run in reversed(runs):
        manifest = json.loads((run / "run_manifest.json").read_text())
        selected = [t["l3"] for t in manifest["resolved_tasks"]
                    if t.get("l3", {}).get("episode_id") == spec["episode_id"]]
        if driver:
            selected = [t for t in selected if t.get("driver") == driver]
        expected = {driver} if driver else set(spec["drivers"])
        if (selected and {t.get("driver") for t in selected} == expected
                and all(t.get("spec_sha256") == digest for t in selected)):
            return run
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", nargs="+", type=pathlib.Path)
    parser.add_argument("--write", type=pathlib.Path, help="write a non-authoritative development provenance index")
    parser.add_argument("--mcp-observation-run", type=pathlib.Path, action="append",
                        help="also require three current MCP observations matching the complete gate")
    args = parser.parse_args()
    qualified, missing = [], []
    for path in sorted((ROOT / "tasks/L3/real_replay").glob("*.episode.json")):
        run = latest_matching_run(path, args.runs)
        receipt = qualification(path, run) if run and (run / "l3_gate.json").exists() else None
        if receipt is not None and args.mcp_observation_run:
            run = latest_matching_run(path, args.mcp_observation_run, driver="chrome_devtools_mcp")
            check = mcp_observation_check(path, run, receipt) if run else None
            if check is None:
                receipt = None
            else:
                receipt["mcp_observation_check"] = check
        if receipt is None:
            missing.append(path.stem)
        else:
            qualified.append(receipt)
    result = {"version": 1, "chrome_gate": "k=3 on every bound driver; identical state hashes across every trial/driver",
              "qualified": qualified, "unqualified": missing}
    if args.write:
        args.write.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
    print(json.dumps({"qualified": len(qualified), "unqualified": missing}))
    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
