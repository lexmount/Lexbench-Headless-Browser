"""Rebuild a recipe using checksum-pinned source shipped with the benchmark."""
from __future__ import annotations

import argparse
import functools
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
SOURCE_FILES = tuple('tools/l3_replay/' + name for name in ('record.py', 'record.js', 'robots.py')) + ('runner/scripts/lib/l3_oracle.js',)


def source_digest(blobs):
    digest = hashlib.sha256()
    for name in SOURCE_FILES[:3]:
        digest.update(pathlib.PurePosixPath(name).name.encode() + b'\0' + blobs[name])
    digest.update(blobs[SOURCE_FILES[3]])
    return digest.hexdigest()


@functools.lru_cache(maxsize=8)
def recorder_source(digest):
    document = json.loads((ROOT / 'config/l3_replay/recorder_pins.json').read_text())
    if document.get('version') != 1 or not isinstance(document.get('pins'), list):
        raise ValueError('invalid recorder pin registry')
    matches = [pin for pin in document['pins'] if pin.get('recorder_sha256') == digest]
    if len(matches) != 1:
        raise ValueError('recorder source checksum mismatch: unknown immutable recorder pin')
    pin = matches[0]
    revision = pin.get('source_revision', '')
    if not re.fullmatch('[0-9a-f]{40}', revision) or set(pin.get('files', {})) != set(SOURCE_FILES):
        raise ValueError('invalid immutable recorder source revision/files')
    # Only sources that differ from the active recorder need a frozen copy.
    blobs = {}
    for name in SOURCE_FILES:
        frozen = ROOT / "tools/l3_replay/pinned" / pathlib.Path(name).name
        source = frozen if frozen.is_file() else ROOT / name
        blobs[name] = source.read_bytes()
    if source_digest(blobs) != digest or any(hashlib.sha256(blobs[name]).hexdigest() != pin['files'][name] for name in SOURCE_FILES):
        raise ValueError('immutable recorder source checksum mismatch')
    return pin, blobs


def recorder_pin(digest):
    return recorder_source(digest)[0]


def rebuild(recipe_path, *, freeze=False, replace=False):
    from tools.l3_replay.record import load_recipe
    recipe_path = recipe_path.resolve()
    recipe = load_recipe(recipe_path)
    _, blobs = recorder_source(recipe['recorder_sha256'])
    # Resolve relative artifact paths against the active set's owning checkout.
    active_path = pathlib.Path(os.environ['LEXBENCH_ENGINE_SET']).resolve()
    active = json.loads(active_path.read_text())
    owner = next((parent.parent for parent in active_path.parents if parent.name == 'build_artifacts'), ROOT)
    for engine in active['engines'].values():
        binary = pathlib.Path(engine['binary'])
        if not binary.is_absolute():
            engine['binary'] = str((owner / binary).resolve())
    with tempfile.TemporaryDirectory(prefix='l3-pinned-recorder-') as temporary:
        checkout = pathlib.Path(temporary)
        for name, data in blobs.items():
            target = checkout / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        # The recorder imports the benchmark schema and Python grading helpers.
        for path in (ROOT / "runner").glob("*.py"):
            shutil.copyfile(path, checkout / "runner" / path.name)
        for name in ("tools/__init__.py", "tools/l3_replay/__init__.py", "harness_pins.json",
                     "config/l3_episode.schema.json"):
            dest = checkout / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            if name.endswith("__init__.py"):
                dest.touch()
            else:
                shutil.copyfile(ROOT / name, dest)
        for name in ("node_modules", "build_artifacts"):
            (checkout / name).symlink_to((ROOT / name).resolve(), target_is_directory=True)
        target_recipe = checkout / 'config/l3_replay/recipes' / (recipe['archive_id'] + '.json')
        target_recipe.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(recipe_path, target_recipe)
        shutil.copyfile(ROOT / 'config/l3_replay/sites.json', checkout / 'config/l3_replay/sites.json')
        active_copy = checkout / 'pinned-recording-engine-set.json'
        active_copy.write_text(json.dumps(active))
        env = os.environ.copy()
        env['LEXBENCH_ENGINE_SET'] = str(active_copy)
        command = [sys.executable, '-m', 'tools.l3_replay.record', str(target_recipe)]
        if freeze:
            command.append('--freeze')
        if replace:
            command.append('--replace')
        status = subprocess.run(command, cwd=checkout, env=env, check=False).returncode
        if status == 0 and freeze:
            from runner import l3
            generated = checkout / 'tasks/L3/real_replay' / (recipe['archive_id'] + '.episode.json')
            target = ROOT / 'tasks/L3/real_replay' / generated.name
            spec = json.loads(generated.read_text())
            errors = l3.validate_episode(spec, target, ROOT)
            if errors:
                raise ValueError('pinned capture does not satisfy the current episode contract: ' + '; '.join(errors))
            target.parent.mkdir(parents=True, exist_ok=True)
            pending = target.with_suffix('.tmp')
            pending.write_bytes(generated.read_bytes())
            pending.replace(target)
        return status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('recipe', type=pathlib.Path)
    parser.add_argument('--freeze', action='store_true')
    parser.add_argument('--replace', action='store_true')
    args = parser.parse_args()
    return rebuild(args.recipe, freeze=args.freeze, replace=args.replace)


if __name__ == '__main__':
    raise SystemExit(main())
