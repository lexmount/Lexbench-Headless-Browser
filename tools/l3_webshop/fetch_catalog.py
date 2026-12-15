#!/usr/bin/env python3
"""Acquire checksum-pinned WebShop data outside git; never fetch during a run."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.l3_webshop_freeze import MIRROR, SOURCES, canonical_bytes, freeze

DESTINATION = ROOT / "build_artifacts/l3_data/webshop"
SELECTION = ROOT / "fixtures/l3/webshop/data/selection.json"
MAX_SOURCE_BYTES = 32 * 1024 * 1024


def sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def verify_selection(raw: bytes, selection: dict) -> None:
    if sha256(raw) != selection["catalog_sha256"]:
        raise ValueError("catalog checksum differs from committed selection")
    products = json.loads(raw)["products"]
    actual = [{"asin": p["asin"], "sha256": sha256(canonical_bytes(p))} for p in products]
    if actual != selection["products"]:
        raise ValueError("product ids/hashes differ from committed selection")


def atomic_write(path: Path, raw: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".webshop-", delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(raw)
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def acquire(output: Path = DESTINATION, *, check: bool = False) -> str:
    selection = json.loads(SELECTION.read_bytes())
    if check:
        verify_selection((output / "products.json").read_bytes(), selection)
        return selection["catalog_sha256"]
    for name, source in SOURCES.items():
        path = output / "sources" / name
        if path.exists():
            raw = path.read_bytes()
        else:
            request = urllib.request.Request(f"{MIRROR}/{name}", headers={"User-Agent": "Lexbench-WebShop-acquisition/1"})
            with urllib.request.urlopen(request, timeout=30) as response:
                raw = response.read(MAX_SOURCE_BYTES + 1)
            if len(raw) > MAX_SOURCE_BYTES:
                raise ValueError(f"source too large: {name}")
        if sha256(raw) != source["sha256"]:
            raise ValueError(f"source checksum mismatch: {name}")
        atomic_write(path, raw)
    files = freeze(output / "sources/items_shuffle_1000.json", output / "sources/items_ins_v2_1000.json")
    verify_selection(files["products.json"], selection)
    for name, raw in files.items():
        atomic_write(output / name, raw)
    atomic_write(output / "products.sha256", (selection["catalog_sha256"] + "  products.json\n").encode())
    return selection["catalog_sha256"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify local data without network access")
    args = parser.parse_args()
    try:
        digest = acquire(check=args.check)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"WebShop acquisition failed: {exc}\n")
    print(f"WebShop catalog sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
