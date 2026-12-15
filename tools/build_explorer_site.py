"""Build the offline benchmark explorer from repository evidence (stdlib only)."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ASSETS = Path(__file__).resolve().parent / "explorer_site"
REPOSITORY_URL = "https://github.com/lexmount/Lexbench-Headless-Browser"
SCORES = "docs/evidence/four_engine_full_20260812/scores.json"
RESOURCES = "docs/evidence/resource_engine_20260812/resource_summary.json"
AUGUST_REPORT = "docs/reports/four-engine-report-20260812.md"
AUGUST_MANIFEST = "docs/evidence/four_engine_full_20260812/run_manifest.json"
RESULTS = "docs/evidence/readme-results.json"
BINDINGS = "config/browser_driver_bindings.json"
ENGINES = ("chrome", "moli", "lightpanda", "obscura")
STATIC_ASSETS = ("favicon.png", "lexmount-mark.png", "chrome.png", "moli.png",
                 "lightpanda.png", "obscura.png", "kitesurf.png")
SUMMARY_LIMIT = 128
PREVIEW_LIMIT = 3


def read_json(root: Path, name: str) -> dict:
    return json.loads((root / name).read_text(encoding="utf-8"))


def compact_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def shorten(value: object, limit: int = SUMMARY_LIMIT) -> str:
    text = " ".join(str(value).split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def preview_label(item: object) -> str:
    if not isinstance(item, dict):
        return shorten(item, 80)
    if "ab" in item:
        return "agent-browser " + shorten(" ".join(map(str, item["ab"])), 64)
    action = item.get("method") or item.get("op") or item.get("kind")
    if not action:
        action = "evaluate" if "eval" in item else compact_json(item)
    detail = item.get("selector") or item.get("label") or item.get("name") or item.get("url")
    return shorten(f"{action}: {detail}" if detail else action, 80)


def task_preview(task: dict) -> tuple[list[str], list[str], list[int]]:
    driver = task["driver"]
    env = driver.get("env", {})
    steps = driver.get("steps", env.get("AB_STEPS", []))
    if not steps and "PROBE_SPEC" in env:
        probe = env["PROBE_SPEC"]
        steps = [f"{key}: {probe[key]}" for key in ("selector", "read", "settle", "wait_ms") if key in probe]
    checks = driver.get("checks", []) + env.get("AB_CHECKS", []) + task["grader"].get("checks", [])
    return ([preview_label(step) for step in steps[:PREVIEW_LIMIT]],
            [preview_label(check) for check in checks[:PREVIEW_LIMIT]],
            [len(steps), len(checks)])


def report_rows(text: str, heading: str) -> list[list[str]]:
    section = text.split(heading + "\n", 1)[1].split("\n## ", 1)[0]
    rows = []
    for line in section.splitlines():
        if line.startswith("|"):
            rows.append([cell.strip().strip("`") for cell in line.strip().strip("|").split("|")])
        elif rows:
            break
    return rows


def august_task_results(root: Path) -> tuple[list[dict], dict]:
    """The scores file pools subsets across engines; task k/k counts live in the report."""
    report = (root / AUGUST_REPORT).read_text(encoding="utf-8")
    headline = report_rows(report, "## 1. Overview")[2:]
    by_engine = []
    for engine, row in zip(ENGINES, headline, strict=True):
        passed, total = (int(n.replace(",", "")) for n in row[1].split(" / "))
        by_engine.append({"engine": engine, "passed": passed, "tasks": total})
    subsets = {}
    for row in report_rows(report, "## 3. Per-subset breakdown")[2:]:
        subsets[row[0]] = {"tasks": int(row[1]),
                           "by_engine": dict(zip(ENGINES, map(int, row[2:]), strict=True))}
    return by_engine, subsets


def pinned_drivers(pins: dict, bindings: dict) -> list[dict]:
    references = {ref["ref_id"]: ref["key"] for ref in bindings["references"]
                  if ref["source"] == "harness_pins.json.drivers"}
    routes = {route["route_id"]: route for route in bindings["routes"]}
    drivers = []
    packages = {"npm_package": "Node", "pip_package": "Python", "go_module": "Go",
                "cargo_package": "Rust", "gem_package": "Ruby"}
    for driver_id in bindings["driver_ids"]:
        binding = next(b for b in bindings["bindings"] if b["driver_id"] == driver_id)
        name = references[binding["driver_pin_ref"]]
        pin = pins["drivers"][name]
        route = routes[binding["route_ref"]]
        ecosystem = next(language for key, language in packages.items() if key in pin)
        drivers.append({"driver_id": driver_id, "name": name, "version": pin["version"],
                        "ecosystem": ecosystem, "protocol": route["client_protocol"],
                        "control_path": pin["used_by"], "hops": route["ordered_hops"]})
    return sorted(drivers, key=lambda driver: (driver["ecosystem"], driver["name"]))


def build_data(root: Path = ROOT) -> dict:
    # The published L1/L2 measurements use the frozen v0.4.2 task manifest.
    manifest = read_json(root, "manifest.v0.4.2.json")
    pins = read_json(root, "harness_pins.json")
    results = read_json(root, RESULTS)
    scores = read_json(root, SCORES)
    resources = read_json(root, RESOURCES)
    august_manifest = read_json(root, AUGUST_MANIFEST)
    semantic = scores["evaluation_axes"]["web_platform_workflow_semantic_correctness"]
    august_engines, august_subsets = august_task_results(root)
    subsets, tasks, contracts = [], [], []
    contract_ids: dict[str, int] = {}
    task_ids: set[str] = set()
    task_paths: set[Path] = set()
    corpus_digest = hashlib.sha256()
    for layer in manifest["layers"]:
        for subset in layer["subsets"]:
            paths = sorted(root.glob(subset["task_glob"]))
            subsets.append({**subset, "layer": layer["layer_id"], "tasks": len(paths)})
            for path in paths:
                relative = path.relative_to(root).as_posix()
                raw = path.read_bytes()
                task = json.loads(raw)
                if (task["task_id"] in task_ids or path.stem != task["task_id"]
                        or task["subset_id"] != subset["subset_id"] or task["layer"] != layer["layer_id"]):
                    raise ValueError(f"Task identity/subset mismatch: {relative}")
                task_ids.add(task["task_id"])
                task_paths.add(path)
                corpus_digest.update(relative.encode("utf-8") + b"\0" + raw + b"\0")
                driver = task["driver"]
                contract = {"fixture": task["scene"],
                            "grader": {key: value for key, value in task["grader"].items() if key != "checks"},
                            "script": driver.get("script"),
                            "transport_policy": driver.get("transport_policy", "engine_native")}
                contract_key = compact_json(contract)
                if contract_key not in contract_ids:
                    contract_ids[contract_key] = len(contracts)
                    contracts.append(contract)
                steps, checks, counts = task_preview(task)
                tasks.append({"task_id": task["task_id"], "layer": task["layer"],
                              "subset": task["subset_id"], "driver": driver["kind"],
                              "summary": shorten(task.get("description") or task.get("title", "")),
                              "tags": task.get("tags", []), "contract": contract_ids[contract_key],
                              "steps": steps, "checks": checks, "preview_counts": counts,
                              "sha256": hashlib.sha256(raw).hexdigest()})
    all_paths = set(root.glob("tasks/L1/**/*.json")) | set(root.glob("tasks/L2/**/*.json"))
    if task_paths != all_paths or len(tasks) != results["tasks"]:
        raise ValueError("Manifest corpus does not match the task tree or published results")
    if manifest["bench_version"] != results["dataset_version"]:
        raise ValueError("Manifest and result dataset versions differ")
    comparable_count = sum(s["tasks"] for s in subsets
                           if s["subset_id"] not in results["comparable_subset"]["excluded_subsets"])
    if comparable_count != results["comparable_subset"]["tasks"]:
        raise ValueError("Comparable subset does not match the published denominator")
    for capability in semantic["capabilities"].values():
        for role in ("semantic_probe_task_ids", "diagnostic_task_ids", "driver_cross_check_task_ids"):
            if set(capability[role]) - task_ids:
                raise ValueError("Capability references an unknown task")
    sources = ["manifest.v0.4.2.json", "harness_pins.json", BINDINGS, RESULTS, SCORES, RESOURCES, "docs/EVIDENCE.md",
               AUGUST_REPORT, AUGUST_MANIFEST, "docs/reports/benchmark-results-20261127.md"]
    return {
        "schema_version": 1, "repository_url": REPOSITORY_URL,
        "bench": {key: manifest[key] for key in ("bench_id", "bench_version", "default_k_runs", "fallback_allowed")},
        "subsets": subsets, "drivers": pinned_drivers(pins, read_json(root, BINDINGS)),
        "support_binaries": {name: pin for name, pin in pins["drivers"].items() if "binary_path" in pin},
        "language_runtimes": {key: value for key, value in pins["language_runtimes"].items() if not key.startswith("_")},
        "run_seed": august_manifest["seed"],
        "results": results,
        "august": {"bench_version": scores["bench_version"], "run_id": scores["run_id"],
                   "engines": august_engines, "engine_pins": august_manifest["engines"],
                   "subsets": august_subsets,
                   "attempt_subsets": {**scores["layers"]["L1"]["by_subset"], **scores["layers"]["L2"]["by_subset"]},
                   "axes": {key: value["by_engine"] for key, value in scores["evaluation_axes"].items()},
                   "failure_classes": scores["failure_classes"], "failure_origins": scores["failure_origins"]},
        "semantic": {key: semantic[key] for key in ("aggregation", "unit", "semantic_capabilities", "by_engine", "capabilities")},
        "resources": {key: resources[key] for key in (
            "run_id", "resource_comparison_eligible", "ineligibility_reasons", "comparison_contract",
            "observer_effect", "host_quality", "quality_flags_by_engine", "provenance")}
            | {"intersection_attempts": resources["all_pass_intersection"]["attempts"],
               "by_engine": {engine: {"metrics": values["metrics"], "intersection_attempts": values["intersection_attempts"]}
                             for engine, values in resources["by_engine"].items()},
               "cold_start": resources["cold_start"]["by_engine"]},
        "contracts": contracts, "tasks": tasks,
        "corpus_sha256": corpus_digest.hexdigest(),
        "corpus_digest_recipe": "Manifest subset order, then sorted paths: UTF-8 path + NUL + file bytes + NUL.",
        "release_assets": dict((name, digest) for digest, name in re.findall(
            r"^([0-9a-f]{64})  ([\w.-]+\.tar\.gz)$", (root / "docs/EVIDENCE.md").read_text(encoding="utf-8"), re.M)),
        "sources": [{"path": name, "sha256": hashlib.sha256((root / name).read_bytes()).hexdigest()}
                    for name in sources],
    }


def build_site(out: Path, root: Path = ROOT) -> dict:
    data = build_data(root)
    payload = compact_json(data) + "\n"
    # Embedding also supports file:// and disconnected use. Escape HTML delimiters
    # so a task description can never terminate the inert JSON script element.
    embedded = payload.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    template = (ASSETS / "index.html").read_text(encoding="utf-8")
    if template.count("@@EXPLORER_DATA@@") != 1:
        raise ValueError("Explorer template must contain exactly one data placeholder")
    out.mkdir(parents=True, exist_ok=True)
    files = {"data.json": payload, "index.html": template.replace("@@EXPLORER_DATA@@", embedded)}
    files.update({name: (ASSETS / name).read_text(encoding="utf-8") for name in ("app.js", "styles.css")})
    emitted: dict[str, bytes] = {name: content.encode("utf-8") for name, content in files.items()}
    asset_dir = ASSETS / "assets"
    for asset_name in STATIC_ASSETS:
        emitted[f"assets/{asset_name}"] = (asset_dir / asset_name).read_bytes()
    for rel_path, raw in sorted(emitted.items()):
        target = out / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
    checksums = "".join(f"{hashlib.sha256(raw).hexdigest()}  {rel_path}\n"
                        for rel_path, raw in sorted(emitted.items()))
    (out / "SHA256SUMS").write_bytes(checksums.encode("utf-8"))
    return data


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("build/site"), help="output directory (default: build/site)")
    args = parser.parse_args()
    data = build_site(args.out)
    print(f"Built {args.out}: {len(data['tasks'])} tasks, {len(data['semantic']['capabilities'])} capabilities")


if __name__ == "__main__":
    main()
