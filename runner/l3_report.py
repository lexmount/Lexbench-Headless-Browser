"""L3-only k=3 aggregation and strict Chrome qualification.

Attempt pass rate and empirical pass^3 (all three repeats succeed) are separate
readings. Infra/incomplete triples never become engine pass/fail denominators.
"""
from __future__ import annotations

import collections
import json
import pathlib
import statistics
from typing import Any

from runner.l3 import K


def _triple(rows: list[dict[str, Any]]) -> bool:
    return len(rows) == K and all(type(r.get("attempt")) is int for r in rows) and {r.get("attempt") for r in rows} == {1, 2, 3}


def summarize(manifest: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any]:
    inventory = {t["task_id"]: t for t in manifest.get("resolved_tasks", []) if t.get("layer") == "L3"}
    grouped = collections.defaultdict(list)
    for row in rows:
        if row.get("layer") == "L3":
            grouped[(row.get("engine"), row.get("task_id"))].append(row)
    endpoint_owners = collections.defaultdict(list)
    for row in rows:
        if row.get("layer") == "L3" and row.get("engine") == "chrome":
            endpoint = (row.get("engine_provenance") or {}).get("browser_ws")
            if endpoint:
                endpoint_owners[endpoint].append(row.get("task_id"))
    shared_endpoints = {task for owners in endpoint_owners.values() if len(owners) > 1 for task in owners}
    episodes = collections.defaultdict(dict)
    for task_id, task in inventory.items():
        episodes[task["l3"]["episode_id"]][task["l3"]["driver"]] = task_id
    gates = {}
    for episode_id, drivers in sorted(episodes.items()):
        task = inventory[next(iter(drivers.values()))]
        bound = set(task["l3"]["bound_drivers"])
        reasons = []
        if set(drivers) != bound:
            reasons.append("incomplete bound-driver selection")
        for driver in sorted(bound):
            chrome = grouped[("chrome", drivers.get(driver))]
            if drivers.get(driver) in shared_endpoints:
                reasons.append(f"{driver}: shared Chrome endpoint violates fresh-attempt isolation")
            if not _triple(chrome) or any(r.get("status") != "pass" or r.get("fallback_used") for r in chrome):
                reasons.append(f"{driver}: Chrome must pass exactly three distinct attempts")
            if task["l3"]["env"]["kind"] == "replay_archive":
                hashes = [(r.get("l3") or {}).get("state_sha256") for r in chrome]
                if len(hashes) != K or not all(hashes) or len(set(hashes)) != 1:
                    reasons.append(f"{driver}: three Chrome replay state receipts must be identical")
        gates[episode_id] = {"passed": not reasons, "reasons": reasons,
                             "bound_drivers": sorted(bound), "task_defect": bool(reasons)}
    stats = {}
    verdicts = {}
    for task_id, task in sorted(inventory.items()):
        meta = task["l3"]
        for engine in manifest.get("selected_engines", []):
            attempts = grouped[(engine, task_id)]
            complete = _triple(attempts)
            # Historical runs marked unconfigured replay profiles unsupported.
            # Keep their raw statuses, but exclude unexercised bindings.
            transport_gap = any((r.get("failure") or {}).get("origin") == "l3_replay_transport"
                                for r in attempts)
            valid = complete and not transport_gap and all(r.get("status") in {"pass", "fail", "unsupported", "timeout", "crash"}
                                     and not r.get("fallback_used") for r in attempts)
            qualified = gates[meta["episode_id"]]["passed"]
            scored = valid and qualified and bool(manifest.get("score_eligible")) and engine != "chrome"
            all_pass = valid and all(r["status"] == "pass" for r in attempts)
            verdicts[f"{engine}:{task_id}"] = {"complete": complete, "gradable": valid,
                "pass_3": all_pass, "scored": scored, "chrome_qualified": qualified}
            key = f"{task['subset_id']}/{meta['driver']}/{engine}"
            s = stats.setdefault(key, {"subset": task["subset_id"], "driver": meta["driver"], "engine": engine,
                "episodes": 0, "gradable_episodes": 0, "passed_3": 0, "attempts": 0, "passed": 0,
                "gradable_attempts": 0,
                "missing": 0, "infra": 0, "scored_episodes": 0, "scored_passed_3": 0,
                "scored_attempts": 0, "scored_passed": 0,
                "crashes": 0, "wall_times": [], "attempt_durations": [], "harness_overheads": [],
                "memory_peaks": [], "memory_curves": 0, "failures": {}, "status_counts": {},
                "step_latencies": [], "grader_divergences": 0})
            s["episodes"] += 1
            s["gradable_episodes"] += valid
            s["passed_3"] += all_pass
            s["attempts"] += len(attempts)
            s["gradable_attempts"] += K if valid else 0
            s["passed"] += sum(r.get("status") == "pass" for r in attempts) if valid else 0
            s["missing"] += max(0, K - len({r.get("attempt") for r in attempts}))
            s["infra"] += sum(r.get("status") == "infra" for r in attempts)
            s["scored_episodes"] += scored
            s["scored_passed_3"] += scored and all_pass
            s["scored_attempts"] += K if scored else 0
            s["scored_passed"] += sum(r.get("status") == "pass" for r in attempts) if scored else 0
            for row in attempts:
                l3 = row.get("l3") or {}
                perf = l3.get("perf") or {}
                status = row.get("status", "missing")
                s["status_counts"][status] = s["status_counts"].get(status, 0) + 1
                if status != "pass":
                    failure = row.get("failure") or {}
                    key = f"{failure.get('class', 'unspecified')}/{failure.get('origin', 'unspecified')}"
                    s["failures"][key] = s["failures"].get(key, 0) + 1
                s["crashes"] += status == "crash"
                for field, values in (("attempt_duration_ms", "attempt_durations"), ("harness_overhead_ms", "harness_overheads")):
                    if isinstance(perf.get(field), (int, float)):
                        s[values].append(perf[field])
                resource = row.get("resource") or {}
                if isinstance(resource.get("pss_peak_bytes"), (int, float)):
                    s["memory_peaks"].append(resource["pss_peak_bytes"])
                s["memory_curves"] += bool(resource.get("samples_seen"))
                if isinstance(perf.get("wall_time_ms"), (int, float)):
                    s["wall_times"].append(perf["wall_time_ms"])
                s["step_latencies"].extend(v for v in perf.get("step_latency_ms", []) if isinstance(v, (int, float)))
                s["grader_divergences"] += bool(l3.get("diagnostics", {}).get("grader_divergence"))
    for s in stats.values():
        s["pass_rate"] = s["passed"] / s["gradable_attempts"] if s["gradable_attempts"] else None
        s["pass_3_rate"] = s["passed_3"] / s["gradable_episodes"] if s["gradable_episodes"] else None
        s["scored_pass_3_rate"] = s["scored_passed_3"] / s["scored_episodes"] if s["scored_episodes"] else None
        s["scored_pass_rate"] = s["scored_passed"] / s["scored_attempts"] if s["scored_attempts"] else None
        s["perf"] = {"scored": False, "crash_rate": s["crashes"] / s["attempts"] if s["attempts"] else None,
                     "wall_time_median_ms": statistics.median(s["wall_times"]) if s["wall_times"] else None,
                     "step_latency_median_ms": statistics.median(s["step_latencies"]) if s["step_latencies"] else None}
        s["perf"].update({
            "attempt_duration_median_ms": statistics.median(s["attempt_durations"]) if s["attempt_durations"] else None,
            "harness_overhead_median_ms": statistics.median(s["harness_overheads"]) if s["harness_overheads"] else None,
            "pss_peak_median_bytes": statistics.median(s["memory_peaks"]) if s["memory_peaks"] else None,
            "memory_curves": s["memory_curves"],
            "memory_comparison_eligible": False,
            "memory_note": "Concurrent attempt curves are diagnostics; use calibrated serial A/B rounds for resource comparisons.",
        })
        for field in ("wall_times", "step_latencies", "attempt_durations", "harness_overheads", "memory_peaks"):
            del s[field]
    by_lane = {}
    for cell in stats.values():
        lane = "L3-b" if cell["subset"] == "l3.real_replay" else "L3-a"
        total = by_lane.setdefault(lane, {}).setdefault(cell["engine"], {
            "episodes": 0, "gradable_episodes": 0, "passed_3": 0, "scored_episodes": 0, "scored_passed_3": 0,
        })
        for field in total:
            total[field] += cell[field]
    return {"unit": "episode", "k": K, "by_lane": by_lane, "aggregation": "pass^3 = fraction of gradable episodes passing all three attempts",
            "chrome_gate": {"required": True, "passed": bool(gates) and all(g["passed"] for g in gates.values()), "episodes": gates},
            "by_subset_driver_engine": stats, "verdicts": verdicts}


def finalize_run(run_dir: pathlib.Path, manifest: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any]:
    summary = summarize(manifest, rows)
    for row in rows:
        if row.get("layer") != "L3":
            continue
        verdict = summary["verdicts"].get(f"{row['engine']}:{row['task_id']}", {})
        row["score_included"] = bool(verdict.get("scored"))
        row["chrome_gate"] = {"required": True, "status": "pass" if verdict.get("chrome_qualified") else "task_defect",
                              "chrome_attempt_ref": f"chrome:{row['task_id']}:1-3"}
        artifact = run_dir / row["artifact_dir"] / "run.json"
        if artifact.exists():
            artifact.write_text(json.dumps(row, indent=2, sort_keys=True) + "\n")
    temporary = run_dir / ".l3_results.tmp"
    temporary.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in rows))
    temporary.replace(run_dir / "results.jsonl")
    (run_dir / "l3_summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    (run_dir / "l3_gate.json").write_text(json.dumps(summary["chrome_gate"], indent=2, sort_keys=True) + "\n")
    return summary


def append_scorecard(lines: list[str], summary: dict[str, Any]) -> None:
    lines.extend(["## L3 frozen interactive environments", "", "Unit: episode. k=3. Chrome must pass 3/3 on every bound driver; a miss is a task defect.",
                  "L3-a covers Apps, MiniWoB and WebShop. L3-b requires replay receipts, native steps and the terminal URL.",
                  "Incomplete triples, infrastructure faults and unavailable replay profiles are excluded. Performance is diagnostic.", "",
                  "| Lane | Engine | Observed 3/3 | Observed rate | Excluded triples | Scored 3/3 |",
                  "|---|---|---:|---:|---:|---:|"])
    for lane, engines in sorted(summary["by_lane"].items()):
        for engine, counts in engines.items():
            eligible = counts["gradable_episodes"]
            passed = counts["passed_3"]
            observed = f"{passed}/{eligible}" if eligible else "N/A"
            percent = f"{passed / eligible:.2%}" if eligible else "N/A"
            scored = f"{counts['scored_passed_3']}/{counts['scored_episodes']}" if counts["scored_episodes"] else "N/A"
            excluded = counts["episodes"] - eligible
            lines.append(f"| {lane} | {engine} | {observed} | {percent} | {excluded} | {scored} |")
    lines.extend(["", "### Results by subset and driver", "",
                  "| subset | driver | engine | observed attempts passed | observed pass rate | observed episodes 3/3 | observed pass^3 | scored episodes | scored pass rate | scored pass^3 | infra / missing | oracle wall median ms | step median ms | attempt median ms | harness overhead median ms | peak PSS median MiB | memory curves | crash rate | reward divergences |",
                  "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"])

    def rate(value):
        return f"{value:.2%}" if value is not None else "—"

    def number(value):
        return f"{value:.1f}" if value is not None else "—"

    for s in summary["by_subset_driver_engine"].values():
        perf = s["perf"]
        lines.append(f"| {s['subset']} | {s['driver']} | {s['engine']} | {s['passed']}/{s['gradable_attempts']} | {rate(s['pass_rate'])} | {s['passed_3']}/{s['gradable_episodes']} | {rate(s['pass_3_rate'])} | {s['scored_episodes']} | {rate(s['scored_pass_rate'])} | {rate(s['scored_pass_3_rate'])} | {s['infra']} / {s['missing']} | {number(perf['wall_time_median_ms'])} | {number(perf['step_latency_median_ms'])} | {number(perf['attempt_duration_median_ms'])} | {number(perf['harness_overhead_median_ms'])} | {number(perf['pss_peak_median_bytes'] / 1048576 if perf['pss_peak_median_bytes'] is not None else None)} | {perf['memory_curves']} | {rate(perf['crash_rate'])} | {s['grader_divergences']} |")
    lines.extend(["", "Oracle wall time covers native navigation and DSL execution. Attempt time also includes adapter/binding/grading work.",
                  "Memory curves and peak PSS are unscored, concurrent diagnostics; no calibrated resource comparison is claimed.",
                  "", "### L3 failure class and origin", "",
                  "| subset | engine | driver | failure class | origin | attempts |",
                  "|---|---|---|---|---|---:|"])
    for s in summary["by_subset_driver_engine"].values():
        for key, count in sorted(s["failures"].items()):
            klass, origin = key.split("/", 1)
            lines.append(f"| {s['subset']} | {s['engine']} | {s['driver']} | {klass} | {origin} | {count} |")
    lines.extend(["", "### L3 Chrome qualification", ""])
    for episode_id, gate in summary["chrome_gate"]["episodes"].items():
        lines.append(f"- `{episode_id}`: {'pass' if gate['passed'] else 'TASK DEFECT'}" + (f" ({'; '.join(gate['reasons'])})" if gate["reasons"] else ""))
    lines.append("")
