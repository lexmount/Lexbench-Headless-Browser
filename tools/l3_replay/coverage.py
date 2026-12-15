"""Deterministic, content-free corpus coverage; works without local archives."""
import argparse
import collections
import json
import pathlib

from tools.l3_replay.record import ROOT

ACTIONS = {"click", "hover", "fill", "select", "press", "scroll", "switch_tab"}


def build(root=ROOT):
    directory = root / "config/l3_replay"
    recipes = {p.stem: json.loads(p.read_text()) for p in sorted((directory / "recipes").glob("*.json"))}
    excluded = json.loads((directory / "exclusions.json").read_text())["episodes"]
    originals = {s["recipe"]: s for s in json.loads((directory / "prior_sources.json").read_text())["sources"] if "recipe" in s}
    episodes = [json.loads(p.read_text()) for p in sorted((root / "tasks/L3/real_replay").glob("*.episode.json"))]
    included_ids = {s["episode_id"] for s in episodes}
    excluded_ids = {s["episode_id"] for s in excluded}
    if included_ids & excluded_ids or included_ids | excluded_ids != set(recipes) or len(excluded_ids) != len(excluded):
        raise ValueError("every recipe must be included or excluded exactly once")
    sites = {}
    languages = collections.Counter()
    histogram = collections.Counter()
    tiers = collections.Counter()
    rows = []
    bindings = 0
    for spec in episodes:
        recipe = recipes[spec["episode_id"]]
        row = sites.setdefault(recipe["site"], {"episodes": 0, "actions": 0, "dsl_steps": 0, "steps_including_entry": 0, "languages": collections.Counter()})
        actions = sum(s["op"] in ACTIONS for s in spec["steps"])
        steps = len(spec["steps"])
        ratio = actions / (steps + 1)
        bucket = "zero" if actions == 0 else "under_20_percent" if ratio < .2 else "20_to_40_percent" if ratio < .4 else "at_least_40_percent"
        histogram[bucket] += 1
        row["episodes"] += 1
        row["actions"] += actions
        row["dsl_steps"] += steps
        row["steps_including_entry"] += steps + 1
        row["languages"][recipe["lang"]] += 1
        languages[recipe["lang"]] += 1
        bindings += len(spec["drivers"])
        # A port can document a changed entry/goal with a source suffix. The
        # imported ledger's recipe identity distinguishes originals from new
        # instances without guessing from that descriptive string.
        tier = originals[spec["episode_id"]].get("prior_tier", "mirror") if spec["episode_id"] in originals else "extension"
        tiers[tier] += 1
        rows.append({"episode_id": spec["episode_id"], "site": recipe["site"], "lang": recipe["lang"],
                     "source_tier": tier, "actions": actions, "dsl_steps": steps, "steps_including_entry": steps + 1})
    actions = sum(r["actions"] for r in rows)
    steps = sum(r["steps_including_entry"] for r in rows)
    return {"version": 1, "recipes": len(recipes), "episodes": len(episodes), "excluded": len(excluded),
            "driver_bindings": bindings, "sites": len(sites), "languages": languages, "source_tiers": tiers,
            "actions": actions, "dsl_steps": steps - len(episodes), "steps_including_entry": steps,
            "interaction_share": round(actions / steps, 6) if steps else 0,
            "interaction_distribution": histogram, "by_site": sites, "by_episode": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=pathlib.Path, default=ROOT / "config/l3_replay/coverage.json")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    text = json.dumps(build(), sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    if args.check:
        if not args.output.exists() or args.output.read_text() != text:
            raise SystemExit("replay coverage receipt is stale")
    else:
        args.output.write_text(text)
    print("replay coverage: current")


if __name__ == "__main__":
    main()
