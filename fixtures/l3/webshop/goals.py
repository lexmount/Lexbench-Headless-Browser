"""Deterministic comparison goals, materialized only from the acquired catalog."""
from __future__ import annotations

import hashlib
from collections import Counter

from .catalog import Catalog, PAGE_SIZE, tokens
from .reward import calculate

QUOTAS = {"fashion": 20, "beauty": 10, "garden": 8, "electronics": 8, "grocery": 4}


def requested_choices(product: dict, goal: dict) -> dict[str, str]:
    return {name: goal["options"].get(name) if goal["options"].get(name) in values else values[0]
            for name, values in sorted(product["options"].items())}


def feature_match(product: dict, reference: dict, goal: dict) -> bool:
    return calculate(product, reference, goal, {})["attribute_matches"] == len(goal["attributes"])


def build_goals(catalog: Catalog, quotas: dict | None = None) -> dict[str, dict]:
    quotas = QUOTAS if quotas is None else quotas
    searches, candidates = {}, []
    for product in catalog.products.values():
        if (not product["attributes"] or not product["options"] or len(product["options"]) > 3
                or any(not 2 <= len(values) <= 80 for values in product["options"].values())):
            continue
        upper = ((product["price_cents"] + 999) // 1000 + 1) * 1000
        options = {name: values[int(hashlib.sha256((product["asin"] + name).encode()).hexdigest(), 16) % len(values)]
                   for name, values in sorted(product["options"].items())}
        goal = {"asin": product["asin"], "attributes": product["attributes"][:3], "options": options,
                "price_upper_cents": upper, "category": product["category"]}
        queries = dict.fromkeys([product["query"], *[t for t in tokens(product["query"]) if len(t) > 2 and t not in {"and", "for", "the"}]])
        for query in queries:
            if query not in searches:
                searches[query] = catalog.search(query)
            ranked = [a for a in searches[query] if catalog.products[a]["category"] == product["category"]
                      and catalog.products[a]["price_cents"] <= upper]
            if product["asin"] not in ranked or not PAGE_SIZE <= ranked.index(product["asin"]) < 4 * PAGE_SIZE:
                continue
            early = [a for a in ranked[:PAGE_SIZE] if len(catalog.products[a]["options"]) <= 2]
            missing = [a for a in early if not feature_match(catalog.products[a], product, goal)]
            stock = [a for a in early if catalog.products[a]["options"]]
            if not missing or not any(a != missing[0] for a in stock):
                continue
            first = next(a for a in stock if a != missing[0])
            candidates.append({**goal, "query": query, "rank": ranked.index(product["asin"]) + 1,
                               "candidates": [first, missing[0], product["asin"]], "out_of_stock": [first]})
            break
    candidates.sort(key=lambda g: (len(g["options"]) < 2, hashlib.sha256(g["asin"].encode()).hexdigest()))
    selected, counts = [], Counter()
    for goal in candidates:
        category = goal["category"]
        if counts[category] < quotas.get(category, 0):
            selected.append(goal)
            counts[category] += 1
    if dict(counts) != quotas:
        raise ValueError(f"insufficient comparison products: {dict(counts)}")
    selected.sort(key=lambda g: (g["category"], g["asin"]))
    goals = {}
    for number, goal in enumerate(selected, 1):
        goal["seed"] = f"webshop-{number:03d}-v2"
        goal["instruction"] = (
            f"Search for {goal['query']}; filter to {goal['category']} and at most ${goal['price_upper_cents'] / 100:.2f}. "
            f"Required features: {'; '.join(goal['attributes'])}. "
            f"Requested options: {'; '.join(k + ': ' + v for k, v in goal['options'].items())}. "
            f"Compare these candidates: {', '.join(goal['candidates'])}. Record their detail features and check each selected configuration's availability. "
            "Choose an eligible product from the comparison sheet and place one order. Inventory is a frozen local simulation."
        )
        goals[f"webshop_{number:03d}"] = goal
    return goals
