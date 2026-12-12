#!/usr/bin/env python3
"""Verify or restore the pinned MiniWoB vendor files from an upstream checkout."""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import subprocess

CONTENT = pathlib.Path(__file__).resolve().parents[1] / "fixtures/l3/miniwob"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=pathlib.Path, help="upstream repository checkout at the recorded commit")
    args = parser.parse_args()
    metadata = json.loads((CONTENT / "UPSTREAM.json").read_text())
    expected = metadata["files_sha256"]
    if args.source:
        commit = subprocess.check_output(["git", "-C", str(args.source), "rev-parse", "HEAD"], text=True).strip()
        tag_commit = subprocess.check_output(["git", "-C", str(args.source), "rev-parse", metadata["tag"] + "^{commit}"], text=True).strip()
        if commit != metadata["commit"] or tag_commit != commit:
            raise SystemExit("Upstream HEAD and release tag must match the recorded MiniWoB commit")
        source = args.source / metadata["source_directory"]
        # Verify all source bytes before replacing anything in the vendor tree.
        for name, digest in expected.items():
            if hashlib.sha256((source / name).read_bytes()).hexdigest() != digest:
                raise SystemExit(f"Pinned source differs: {name}")
        for name in expected:
            destination = CONTENT / "upstream" / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / name, destination)
        shutil.copyfile(args.source / "LICENSE", CONTENT / "LICENSE")
    actual = {p.relative_to(CONTENT / "upstream").as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in (CONTENT / "upstream").rglob("*") if p.is_file()}
    if actual != expected:
        raise SystemExit("MiniWoB vendor files differ from UPSTREAM.json")
    for name, digest in metadata["additional_license_files_sha256"].items():
        if hashlib.sha256((CONTENT / "licenses" / name).read_bytes()).hexdigest() != digest:
            raise SystemExit(f"MiniWoB additional license differs: {name}")
    print(f"MiniWoB {metadata['tag']} @ {metadata['commit']}: {len(expected)} source files verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
