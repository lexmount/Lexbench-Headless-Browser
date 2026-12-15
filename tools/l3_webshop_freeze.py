#!/usr/bin/env python3
"""Normalize the checksum-pinned WebShop small dataset; never fetch at runtime."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import unicodedata
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DESTINATION = ROOT / "build_artifacts/l3_data/webshop"
UPSTREAM_COMMIT = "64fa2a5c15c7daa698b9ac93f5bb5437b634c9bd"
MIRROR_COMMIT = "0129d4a81dbdb827e76afd20a1e2c38b61098613"
MIRROR = f"https://huggingface.co/datasets/HongbangYuan/webshop/resolve/{MIRROR_COMMIT}"
SOURCES = {
    "items_shuffle_1000.json": {
        "sha256": "30a4765c3a327af72d9a9a95a6b2486d516f0fa1d3ecd83681901ce82a21b269",
        "original_url": "https://drive.google.com/uc?id=1EgHdxQ_YxqIQlvvq5iKlCrkEKR6-j0Ib",
    },
    "items_ins_v2_1000.json": {
        "sha256": "f88a36314a397b53b3d9c3fa5878e5f7b26d35019a51ec83fbedeca61a948f6f",
        "original_url": "https://drive.google.com/uc?id=1IduG0xl544V_A_jv3tHXC0kyFi7PnyBu",
    },
}


def text(value: object) -> str:
    return " ".join(unicodedata.normalize("NFKC", str(value or "")).split())


def canonical_bytes(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def read_source(path: Path, name: str) -> object:
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCES[name]["sha256"]:
        raise ValueError(f"checksum mismatch: {name}")
    return json.loads(raw)


def normalize(products: list[dict], attributes: dict) -> tuple[list[dict], list[dict]]:
    result = {}
    skipped = []
    for index, product in enumerate(products):
        asin = text(product.get("asin"))
        if not re.fullmatch(r"[A-Z0-9]{10}", asin) or asin in result:
            skipped.append({"index": index, "asin": asin, "reason": "invalid or duplicate ASIN"})
            continue
        prices = [Decimal(p.replace(",", "")) for p in re.findall(r"\$\s*([\d,]+(?:\.\d+)?)", product.get("pricing") or "")]
        # Upstream samples uniformly in a price range. Freeze its midpoint instead.
        price = sum(prices[:2]) / len(prices[:2]) if prices else Decimal("100")
        options = {}
        for name, entries in (product.get("customization_options") or {}).items():
            values = list(dict.fromkeys(text(e["value"]).replace("/", " | ").lower() for e in entries or [] if text(e.get("value"))))
            if values:
                options[text(name).lower()] = values
        features = product.get("small_description") or []
        if isinstance(features, str):
            features = [features]
        result[asin] = {
            "asin": asin,
            "title": text(product["name"]),
            "description": text(product.get("full_description")),
            "features": [text(f) for f in features if text(f)],
            "attributes": sorted(set(text(a).lower() for a in attributes.get(asin, {}).get("attributes", []) if text(a))),
            "options": options,
            "price_cents": int((price * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP)),
            "category": text(product["category"]),
            "query": text(product["query"]).lower(),
            "product_category": text(product["product_category"]),
            # The upstream small environment disables review loading and ratings.
            "rating": "N.A.",
            "reviews": [],
        }
    return [result[key] for key in sorted(result)], skipped


def freeze(products_path: Path, attributes_path: Path) -> dict[str, bytes]:
    raw_products = read_source(products_path, "items_shuffle_1000.json")
    raw_attributes = read_source(attributes_path, "items_ins_v2_1000.json")
    products, skipped = normalize(raw_products, raw_attributes)
    catalog = canonical_bytes({"schema": "lexbench_webshop_catalog/1", "products": products})
    provenance = {
        "schema": "lexbench_webshop_provenance/1",
        "upstream": "https://github.com/princeton-nlp/WebShop",
        "upstream_commit": UPSTREAM_COMMIT,
        "upstream_license": "MIT",
        "sources": [{"file": name, "url": f"{MIRROR}/{name}", **source} for name, source in SOURCES.items()],
        "source_count": len(raw_products),
        "product_count": len(products),
        "skipped": skipped,
        "catalog_sha256": hashlib.sha256(catalog).hexdigest(),
        "transform": "tools/l3_webshop_freeze.py; NFKC/whitespace normalization, sorted ASINs, range-midpoint cents, local placeholder images, no reviews (upstream default)",
        "data_rights": "Public WebShop research product metadata from the upstream small-data release; underlying merchant text is third-party content. The upstream MIT license covers its software, not a separate grant for merchant content.",
    }
    return {"products.json": catalog, "provenance.json": canonical_bytes(provenance)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--products", required=True, type=Path)
    parser.add_argument("--attributes", required=True, type=Path)
    parser.add_argument("--output", type=Path, default=DESTINATION)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    files = freeze(args.products, args.attributes)
    if args.check:
        for name, raw in files.items():
            if not (args.output / name).is_file() or (args.output / name).read_bytes() != raw:
                parser.error(f"stale output: {name}")
    else:
        args.output.mkdir(parents=True, exist_ok=True)
        for name, raw in files.items():
            (args.output / name).write_bytes(raw)
    print(f"{'Checked' if args.check else 'Wrote'} frozen WebShop catalog ({len(files)} files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
