#!/usr/bin/env python3
"""Generate comparison episodes without committing merchant product text."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fixtures.l3.webshop.catalog import Catalog, PAGE_SIZE, choice_name, result_name
from fixtures.l3.webshop.goals import build_goals, feature_match, requested_choices
from tools.l3_webshop_freeze import canonical_bytes

EPISODES = ROOT / "tasks/L3/webshop"
SELECTION = ROOT / "fixtures/l3/webshop/data/selection.json"
DRIVERS = ["cdp_use", "agent_browser", "chrome_devtools_mcp", "playwright"]


def target(op: str, role: str, name: str, **fields) -> dict:
    return {"op": op, "target": {"role": role, "name": name}, **fields}


def generate(catalog: Catalog | None = None, quotas: dict | None = None) -> dict[Path, bytes]:
    catalog = catalog or Catalog()
    goals = build_goals(catalog, quotas)
    selection = {"schema": "lexbench_webshop_selection/1", "catalog_sha256": catalog.digest,
                 "products": [{"asin": p["asin"], "sha256": hashlib.sha256(canonical_bytes(p)).hexdigest()}
                              for p in catalog.products.values()], "episodes": {}}
    files = {}
    for episode_id, goal in goals.items():
        click = lambda role, name: target("click", role, name)
        steps = [target("fill", "textbox", "Search", value=goal["query"]), click("button", "Search"),
                 target("select", "combobox", "Category", value=goal["category"]), click("button", "Apply category"),
                 target("fill", "textbox", "Maximum price in cents", value=str(goal["price_upper_cents"])),
                 click("button", "Apply price ceiling")]
        for index, asin in enumerate(goal["candidates"]):
            if index == 2:
                steps.extend(click("button", "Next >") for _ in range((goal["rank"] - 1) // PAGE_SIZE))
            product = catalog.products[asin]
            steps.extend([click("link", result_name(product)), click("button", "Features"),
                          click("button", "Record matching features" if feature_match(product, catalog.products[goal["asin"]], goal)
                                else "Record missing features")])
            choices = requested_choices(product, goal)
            for dimension_index, (name, values) in enumerate(sorted(product["options"].items())):
                steps.append(click("button", choice_name(dimension_index, values.index(choices[name]))))
            steps.extend([click("button", "Check availability"), click("button", "Add to comparison")])
        steps.extend([click("button", "Review comparison"), click("button", f"Choose {goal['asin']}"),
                      click("button", "Place order"), target("wait_for", "heading", "Order confirmed")])
        if not 20 <= len(steps) <= 35:
            raise ValueError(f"invalid comparison horizon: {episode_id}: {len(steps)}")
        sequence = 0
        for step in steps:
            if step["op"] == "click":
                sequence += 1
                step["ack"] = {"role": "status", "name": f"Server acknowledged action {sequence}"}
        spec = {
            "schema_version": 1, "episode_id": episode_id, "subset": "l3.webshop",
            "title": f"Compare three {goal['category']} candidates ({episode_id})",
            "description": "Use the fixture's frozen shopping instruction. Filter by category and price, compare the three candidates' detail features and selected configurations, then order an eligible item.",
            "env": {"kind": "fixture", "url": "/fixtures/l3/webshop/index.html", "seed": goal["seed"],
                    "data": {"ref": "build_artifacts/l3_data/webshop/products.json", "sha256": catalog.digest,
                             "recipe": "tools/l3_webshop/fetch_catalog.py"}},
            "drivers": DRIVERS, "driver_skips": {}, "steps": steps,
            "success": [{"kind": "record_count", "name": "three_server_comparisons", "collection": "submissions", "where": {}, "equals": 3},
                        {"kind": "record_count", "name": "one_server_order", "collection": "orders", "where": {}, "equals": 1},
                        {"kind": "record_exists", "name": "eligible_order", "collection": "orders",
                         "where": {"reward": 1.0, "success": True, "comparison_complete": True, "in_stock": True}}],
            "diagnostics": {"in_page_reward": None},
            "timeouts": {"step_ms": 8000, "episode_ms": 120000, "hard_kill_ms": 135000},
            "perf": {"step_latency": True, "wall_time": True, "memory": True},
        }
        files[EPISODES / f"{episode_id}.episode.json"] = canonical_bytes(spec)
        selection["episodes"][episode_id] = {
            "goal_sha256": hashlib.sha256(canonical_bytes(goal)).hexdigest(),
            "candidates": [{"asin": asin, "sha256": hashlib.sha256(canonical_bytes(catalog.products[asin])).hexdigest()}
                           for asin in goal["candidates"]],
        }
    files[SELECTION] = canonical_bytes(selection)
    return files


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    files = generate()
    expected = {path for path in files if path.parent == EPISODES}
    if set(EPISODES.glob("*.json")) - expected:
        parser.error("orphan WebShop episode files")
    for path, raw in files.items():
        if args.check:
            if not path.is_file() or path.read_bytes() != raw:
                parser.error(f"stale output: {path.relative_to(ROOT)}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
    print(f"{'Checked' if args.check else 'Wrote'} {len(expected)} WebShop comparison episodes and selection hashes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
