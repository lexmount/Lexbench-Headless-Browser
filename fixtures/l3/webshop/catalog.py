"""Frozen WebShop catalog and deterministic, stdlib-only BM25 retrieval."""
from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT.parents[2] / "build_artifacts/l3_data/webshop"
PAGE_SIZE = 10
TOKEN_PATTERN = re.compile(r"[a-z0-9]+")


def tokens(value: str) -> list[str]:
    return TOKEN_PATTERN.findall(unicodedata.normalize("NFKC", value).casefold())


def normalized(value: str) -> str:
    return " ".join(tokens(value))


def result_name(product: dict) -> str:
    return f"Product {product['asin']}"


def choice_name(dimension_index: int, value_index: int) -> str:
    return f"Option {dimension_index + 1} choice {value_index + 1}"


class Catalog:
    def __init__(self, data_dir: Path = DATA_DIR, *, selection_path: Path = ROOT / "data/selection.json") -> None:
        raw = (data_dir / "products.json").read_bytes()
        provenance = json.loads(selection_path.read_text())
        if hashlib.sha256(raw).hexdigest() != provenance["catalog_sha256"]:
            raise ValueError("WebShop catalog checksum mismatch")
        catalog = json.loads(raw)
        if catalog.get("schema") != "lexbench_webshop_catalog/1":
            raise ValueError("unknown WebShop catalog schema")
        products = catalog["products"]
        self.products = {p["asin"]: p for p in products}
        if len(products) != len(self.products) or len(products) != len(provenance["products"]):
            raise ValueError("WebShop catalog count/ASIN mismatch")
        self.digest = provenance["catalog_sha256"]
        self.postings = defaultdict(list)
        self.lengths = {}
        for product in products:
            if not re.fullmatch(r"[A-Z0-9]{10}", product["asin"]):
                raise ValueError("invalid WebShop ASIN")
            if type(product["price_cents"]) is not int or product["price_cents"] < 0:
                raise ValueError("invalid WebShop price")
            document = " ".join([
                product["title"], product["query"], product["product_category"],
                product["description"], *product["features"], *product["attributes"],
            ])
            counts = Counter(tokens(document))
            self.lengths[product["asin"]] = sum(counts.values())
            for term, frequency in sorted(counts.items()):
                self.postings[term].append((product["asin"], frequency))
        self.average_length = sum(self.lengths.values()) / len(products)

    def search(self, query: str) -> list[str]:
        """BM25 k1=1.2, b=.75; round to 1e-9, then break ties by ASIN.

        Terms are traversed in sorted order and query term multiplicity is ignored.
        No stemmer, model, randomness, persisted index, or runtime network is used.
        """
        scores = defaultdict(float)
        for term in sorted(set(tokens(query))):
            postings = self.postings.get(term, [])
            if not postings:
                continue
            inverse_frequency = math.log1p((len(self.products) - len(postings) + 0.5) / (len(postings) + 0.5))
            for asin, frequency in postings:
                norm = 1.2 * (0.25 + 0.75 * self.lengths[asin] / self.average_length)
                scores[asin] += inverse_frequency * frequency * 2.2 / (frequency + norm)
        return sorted(scores, key=lambda asin: (-round(scores[asin] * 1_000_000_000), asin))
