"""Deterministic adaptation of WebShop's server-side type/attribute/option reward.

See LICENSE.MIT and THIRD_PARTY_NOTICES.md for the upstream attribution.
"""
from __future__ import annotations

import unicodedata

from .catalog import normalized, tokens


def option_value(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def calculate(product: dict, reference: dict, goal: dict, options: dict[str, str]) -> dict:
    """Keep upstream's weighted formula; replace NLP/fuzzy models with fixed rules.

    Attribute matching uses token-set containment or a normalized phrase in the
    title/features/description. Options match by dimension and normalized value,
    preventing one selected value from satisfying two different dimensions.
    Price is always read from the frozen catalog, never from a client payload.
    """
    wanted_title = set(tokens(reference["title"]))
    overlap = len(wanted_title & set(tokens(product["title"]))) / len(wanted_title) if wanted_title else 0.2
    query_match = product["query"] == reference["query"]
    categories = {v.strip() for v in product["product_category"].split("›")}
    reference_categories = {v.strip() for v in reference["product_category"].split("›")}
    type_reward = 1.0 if query_match or len(categories & reference_categories) >= 2 or overlap > 0.2 else 0.5
    if overlap < 0.1:
        type_reward = 0.1
    if overlap == 0:
        type_reward = 0.0
    text = " " + normalized(" ".join([product["title"], *product["features"], product["description"]])) + " "
    attributes = [set(tokens(value)) for value in product["attributes"]]
    attribute_matches = sum(
        any(set(tokens(value)) <= available for available in attributes)
        or " " + normalized(value) + " " in text
        for value in goal["attributes"]
    )
    option_matches = sum(
        name in options and option_value(options[name]) == option_value(value)
        for name, value in goal["options"].items()
    )
    price_match = product["price_cents"] <= goal["price_upper_cents"]
    denominator = len(goal["attributes"]) + len(goal["options"]) + 1
    reward = type_reward * (attribute_matches + option_matches + int(price_match)) / denominator
    return {
        "reward": reward,
        "success": reward == 1.0,
        "type_reward": type_reward,
        "attribute_matches": attribute_matches,
        "attribute_count": len(goal["attributes"]),
        "option_matches": option_matches,
        "option_count": len(goal["options"]),
        "price_match": price_match,
    }
