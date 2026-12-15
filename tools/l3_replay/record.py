"""Record a recipe with pinned Chrome; publish only recipes/specs/checksums.

Historical pins: python -m tools.l3_replay.rebuild config/l3_replay/recipes/<id>.json
Direct recording accepts only the current source digest.
Recapture changes bytes on dynamic sites. A new digest requires requalification;
this command never silently accepts replacement bytes as an existing freeze.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import pathlib
import re
import subprocess
import tempfile
from typing import Any

from runner import l3
from runner.l3_replay import Archive, FORMAT

ROOT = pathlib.Path(__file__).resolve().parents[2]


def tool_digest() -> str:
    digest = hashlib.sha256()
    for name in ("record.py", "record.js", "robots.py"):
        digest.update(name.encode() + b"\0" + pathlib.Path(__file__).with_name(name).read_bytes())
    digest.update((ROOT / "runner/scripts/lib/l3_oracle.js").read_bytes())
    return digest.hexdigest()


def load_recipe(path: pathlib.Path, *, verify_pin: bool = True) -> dict[str, Any]:
    recipe = json.loads(path.read_text())
    allowed = {"version", "archive_id", "source_chain", "site", "lang", "entry_url", "steps",
               "final", "recorder_sha256", "chrome_sha256", "chrome_version", "notes"}
    if not isinstance(recipe, dict) or set(recipe) != allowed or recipe["version"] != 1:
        raise ValueError("unknown/missing recipe fields or version")
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,80}", recipe["archive_id"]):
        raise ValueError("invalid archive_id")
    if verify_pin and recipe["recorder_sha256"] != tool_digest():
        from tools.l3_replay.rebuild import recorder_pin
        recorder_pin(recipe["recorder_sha256"])
    if not re.fullmatch("[0-9a-f]{64}", recipe["chrome_sha256"]):
        raise ValueError("recipe requires pinned Chrome SHA-256")
    registry = json.loads((ROOT / "config/l3_replay/sites.json").read_text())
    site = next((s for s in registry["sites"] if s["site_id"] == recipe["site"]), None)
    if site is None or site["status"] == "excluded":
        raise ValueError("unregistered/excluded capture site")
    from urllib.parse import urlsplit
    hosts = [urlsplit(site["origin"]).hostname, *site.get("hosts", [])]
    if urlsplit(recipe["entry_url"]).hostname not in hosts:
        raise ValueError("recipe entry host is not registered")
    if not recipe["steps"] or not isinstance(recipe["steps"], list):
        raise ValueError("recipe must have steps")
    for step in [*recipe["steps"], recipe["final"]]:
        if set(step) - {"op", "selector", "target", "value", "key", "nth"}:
            raise ValueError("unknown recipe step fields")
        if step.get("op") not in {"click", "hover", "fill", "select", "press", "wait_for", "assert_observed"}:
            raise ValueError("unsupported recording op")
        if ("selector" in step) == ("target" in step):
            raise ValueError("recording needs exactly one locator")
        if "target" in step and (set(step["target"]) != {"role", "name"} or
                                  not all(isinstance(v, str) for v in step["target"].values())):
            raise ValueError("invalid recipe role/name target")
    return recipe


def episode(recipe: dict[str, Any], archive: Archive, digest: str) -> dict[str, Any]:
    aid = recipe["archive_id"]
    return {"schema_version": 1, "episode_id": aid, "subset": "l3.real_replay",
        "title": f"Frozen {recipe['site']} workflow: {aid}",
        "description": f"Replay the native interactions derived from {recipe['source_chain']}; verify the archived terminal document and recorded accessible answer.",
        "env": {"kind": "replay_archive", "url": f"/fixtures/l3/real_replay/{aid}", "seed": "replay-1",
                "archive": {"archive_id": aid, "ref": f"build_artifacts/l3_archives/{aid}/archive.json.gz", "sha256": digest,
                            "recipe": f"config/l3_replay/recipes/{aid}.json"}},
        "drivers": list(l3.DRIVERS), "driver_skips": {}, "steps": archive.data["steps"],
        "success": [{"kind": "record_exists", "name": "archived_terminal_document", "collection": "events",
                     "where": {"action": "replay_document", "url": "{{gold:receipt_url}}",
                               "method": "{{gold:receipt_method}}", "body_sha256": "{{gold:receipt_body_sha256}}"}}],
        "diagnostics": {"in_page_reward": None},
        "timeouts": {"step_ms": 15000, "episode_ms": 90000, "hard_kill_ms": 110000},
        "perf": {"step_latency": True, "wall_time": True, "memory": False}}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recipe", type=pathlib.Path)
    parser.add_argument("--freeze", action="store_true", help="write the episode's new checksum (then run its Chrome gate)")
    parser.add_argument("--replace", action="store_true", help="replace an existing local archive")
    args = parser.parse_args()
    recipe = load_recipe(args.recipe)
    if recipe["recorder_sha256"] != tool_digest():
        raise ValueError("recipe pins immutable recording source; use python -m tools.l3_replay.rebuild with the same arguments")
    recipe_sha256 = hashlib.sha256(args.recipe.read_bytes()).hexdigest()
    engine_set = json.loads(pathlib.Path(os.environ["LEXBENCH_ENGINE_SET"]).read_text())
    chrome = engine_set["engines"]["chrome"]
    binary = pathlib.Path(chrome["binary"])
    if hashlib.sha256(binary.read_bytes()).hexdigest() != recipe["chrome_sha256"] or chrome["version"] != recipe["chrome_version"]:
        raise ValueError("capture Chrome does not match recipe pin")
    directory = ROOT / "build_artifacts/l3_archives" / recipe["archive_id"]
    path = directory / "archive.json.gz"
    if path.exists() and not args.replace:
        raise ValueError("archive already exists; use --replace for a deliberate recapture")
    directory.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    for name in list(env):
        if name.upper() in {"HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "WS_PROXY", "WSS_PROXY"}:
            del env[name]
    env["DBUS_SESSION_BUS_ADDRESS"] = env["DBUS_SYSTEM_BUS_ADDRESS"] = "unix:path=/dev/null"
    with tempfile.TemporaryDirectory(prefix="l3-record-") as temp:
        output = pathlib.Path(temp) / "capture.json"
        proc = subprocess.run(["node", str(pathlib.Path(__file__).with_name("record.js")),
                              str(args.recipe.resolve()), str(binary), str(output)],
                             env=env, cwd=ROOT, capture_output=True, text=True, timeout=240)
        (directory / "capture.log").write_text(proc.stdout + proc.stderr)
        if proc.returncode:
            raise ValueError(f"capture failed (see {directory}/capture.log): {proc.stderr[-500:]}")
        data = json.loads(output.read_text())
    data.update(format=FORMAT, recipe_sha256=recipe_sha256,
                recorder_sha256=recipe["recorder_sha256"], chrome_sha256=recipe["chrome_sha256"])
    archive = Archive(data)
    compressed = gzip.compress(l3.canonical(data).encode(), mtime=0)
    temporary = path.with_suffix(".tmp")
    temporary.write_bytes(compressed)
    temporary.replace(path)
    digest = hashlib.sha256(compressed).hexdigest()
    if args.freeze:
        spec = episode(recipe, archive, digest)
        target = ROOT / "tasks/L3/real_replay" / (recipe["archive_id"] + ".episode.json")
        errors = l3.validate_episode(spec, target)
        if errors:
            raise ValueError(errors)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(".tmp")
        temporary.write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n")
        temporary.replace(target)
    print(json.dumps({"archive_id": recipe["archive_id"], "sha256": digest, "responses": len(data["records"]),
                      "steps": len(data["steps"]), "frozen": args.freeze}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
