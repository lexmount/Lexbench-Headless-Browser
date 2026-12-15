"""Frozen L3 episodes: strict specs, driver expansion and server-state grading.

No browser or model is involved in loading, validating or grading an episode.
The same spec is interpreted through each bound driver's observation surface.
"""
from __future__ import annotations

import copy
import functools
import hashlib
import json
import pathlib
import re
import time
import urllib.parse
from typing import Any

from runner import bindings
from runner.scenario import DRIVER_REGISTRY

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "config/l3_episode.schema.json"
DRIVERS = ("cdp_use", "agent_browser", "chrome_devtools_mcp", "playwright")
SUBSETS = ("l3.real_replay", "l3.miniwob", "l3.webshop", "l3.apps")
K = 3


def validate_registry(suite: dict[str, Any]) -> list[str]:
    if not isinstance(suite.get("layers"), list):
        return []
    layers = [layer for layer in suite.get("layers", []) if isinstance(layer, dict) and layer.get("layer_id") == "L3"]
    if not layers:
        return ["bench_version 0.5.0-exp requires the L3 layer"] if suite.get("bench_version") == "0.5.0-exp" else []
    errors = []
    for layer in suite["layers"]:
        if not isinstance(layer, dict) or layer.get("layer_id") == "L3":
            continue
        for subset in layer.get("subsets", []) or []:
            if isinstance(subset, dict) and str(subset.get("subset_id", "")).startswith("l3."):
                errors.append("L3 subset ids are reserved to the L3 layer")
    if len(layers) != 1 or suite.get("bench_version") != "0.5.0-exp":
        errors.append("L3 requires one layer registration and bench_version 0.5.0-exp")
    for layer in layers:
        if layer.get("name") != "frozen_interactive_environments" or layer.get("enabled") is not True:
            errors.append("L3 must be enabled and named frozen_interactive_environments")
        # L3 is experimental: enabled, but never part of the default selection,
        # so a published L1/L2 command keeps resolving the task set it names.
        if layer.get("default_selected") is not False:
            errors.append("L3 must set default_selected false; select it with --layer L3")
        subsets = layer.get("subsets")
        if not isinstance(subsets, list) or not all(isinstance(s, dict) for s in subsets):
            errors.append("L3 subsets must be a list of objects")
            continue
        ids = [s.get("subset_id") for s in subsets]
        if not all(isinstance(sid, str) for sid in ids) or len(ids) != len(SUBSETS) or set(ids) != set(SUBSETS):
            errors.append("L3 must register all four subsets exactly once")
        for subset in subsets:
            sid = subset.get("subset_id", "")
            if subset.get("chrome_gate") != "required" or subset.get("enabled", True) is not True:
                errors.append(f"L3 subset {sid} must be enabled with chrome_gate required")
            expected_glob = f"tasks/L3/{str(sid).removeprefix('l3.')}/*.episode.json"
            if subset.get("task_glob") != expected_glob or "driver" in subset:
                errors.append(f"L3 subset {sid} must use {expected_glob} and episode driver bindings")
            if sid == "l3.apps" and subset.get("allow_empty"):
                errors.append("L3 apps must contain the core demo; allow_empty is not permitted")
    return errors


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def reject_json_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON number: {value}")


def validate_episode(spec: Any, path: pathlib.Path | None = None,
                     root: pathlib.Path = ROOT) -> list[str]:
    """Enforce the committed schema plus cross-field and filesystem invariants.

    Reuse the catalog's strict stdlib JSON Schema evaluator. Unsupported schema
    keywords fail closed rather than being silently ignored.
    """
    where = str(path or "episode")
    try:
        canonical(spec)
        schema = bindings._load_schema(SCHEMA)
        errors = bindings._schema_errors(spec, schema, schema, where)
    except Exception as exc:
        return [f"{where}: L3 schema unavailable: {exc}"]
    if errors:
        return errors
    if path is not None and path.name != spec["episode_id"] + ".episode.json":
        errors.append(f"{where}: filename must match episode_id")
    bound, skipped = set(spec["drivers"]), set(spec["driver_skips"])
    if len(bound) != len(spec["drivers"]):
        errors.append(f"{where}: duplicate drivers")
    if bound & skipped or bound | skipped != set(DRIVERS):
        errors.append(f"{where}: every driver must be bound or skipped with a reason, never both")
    if any(not reason.strip() for reason in spec["driver_skips"].values()):
        errors.append(f"{where}: driver skip reasons must not be blank")
    env = spec["env"]
    if spec["subset"] == "l3.real_replay" and env["kind"] != "replay_archive":
        errors.append(f"{where}: real_replay requires a checksummed archive")
    parsed = urllib.parse.urlsplit(env["url"])
    if (parsed.scheme or parsed.netloc or not parsed.path.startswith("/fixtures/l3/")
            or ".." in pathlib.PurePosixPath(urllib.parse.unquote(parsed.path)).parts
            or parsed.query or parsed.fragment or "{" in env["url"]):
        errors.append(f"{where}: env.url must be a local /fixtures/l3/ path without query or traversal")
    elif env["kind"] == "fixture" and not (root / parsed.path.lstrip("/")).is_file():
        errors.append(f"{where}: fixture file missing: {env['url']}")
    if env["kind"] == "replay_archive":
        ref = pathlib.PurePosixPath(env["archive"]["ref"])
        if not str(ref).startswith("build_artifacts/l3_archives/") or ".." in ref.parts:
            errors.append(f"{where}: archive.ref must stay under build_artifacts/l3_archives/")
        if spec["subset"] == "l3.real_replay":
            archive_id = env["archive"].get("archive_id")
            if not archive_id or str(ref) != f"build_artifacts/l3_archives/{archive_id}/archive.json.gz":
                errors.append(f"{where}: archive_id must match its archive directory")
            recipe = env["archive"]["recipe"]
            if recipe != f"config/l3_replay/recipes/{archive_id}.json":
                errors.append(f"{where}: recipe must match archive_id under config/l3_replay/recipes/")
            else:
                try:
                    from tools.l3_replay.record import load_recipe
                    if load_recipe(root / recipe)["archive_id"] != archive_id:
                        raise ValueError("recipe archive_id mismatch")
                except (ValueError, KeyError, OSError) as exc:
                    errors.append(f"{where}: invalid replay recipe: {exc}")
        # Absence is deliberately a runtime infra result, not a dataset defect.
    if "data" in env:
        ref = pathlib.PurePosixPath(env["data"]["ref"])
        if not str(ref).startswith("build_artifacts/l3_data/") or ".." in ref.parts or "\\" in str(ref):
            errors.append(f"{where}: data.ref must stay under build_artifacts/l3_data/")
        recipe = pathlib.PurePosixPath(env["data"]["recipe"])
        if recipe.is_absolute() or ".." in recipe.parts or not (root / recipe).is_file():
            errors.append(f"{where}: local acquisition recipe missing or invalid")
    for field, value in spec["timeouts"].items():
        if not 0 < value <= 600000:
            errors.append(f"{where}: timeouts.{field} must be in 1..600000 ms")
    if not spec["timeouts"]["step_ms"] < spec["timeouts"]["episode_ms"] < spec["timeouts"]["hard_kill_ms"]:
        errors.append(f"{where}: require step_ms < episode_ms < hard_kill_ms")
    for idx, step in enumerate(spec["steps"]):
        if "timeout_ms" in step and not 0 < step["timeout_ms"] <= spec["timeouts"]["step_ms"]:
            errors.append(f"{where}: steps[{idx}].timeout_ms exceeds step budget")
        if "target" in step and step["target"].get("nth", 0) < 0:
            errors.append(f"{where}: steps[{idx}].target.nth must be nonnegative")
        if "ack" in step and step["ack"].get("nth", 0) < 0:
            errors.append(f"{where}: steps[{idx}].ack.nth must be nonnegative")
        if step["op"] == "scroll" and not 1 <= step["amount"] <= 10000:
            errors.append(f"{where}: steps[{idx}].amount must be in 1..10000")
        if step["op"] == "switch_tab" and step.get("nth", 0) < 0:
            errors.append(f"{where}: steps[{idx}].nth must be nonnegative")
        if step.get("allow_context_close") and (idx + 1 == len(spec["steps"])
                                                 or spec["steps"][idx + 1]["op"] != "switch_tab"):
            errors.append(f"{where}: steps[{idx}] expected context close must be followed by switch_tab")
    if len({check["name"] for check in spec["success"]}) != len(spec["success"]):
        errors.append(f"{where}: success check names must be unique")
    if not any(c["where"] and (c["kind"] == "record_exists" or c.get("equals", 0) > 0) for c in spec["success"]):
        errors.append(f"{where}: success requires at least one positive server receipt")
    for check in spec["success"]:
        if check["kind"] == "record_count" and check["equals"] < 0:
            errors.append(f"{where}: record_count.equals must be nonnegative")
    return errors


def load_episode(path: pathlib.Path, subset: str, root: pathlib.Path = ROOT) -> dict[str, Any]:
    spec = json.loads(path.read_text(encoding="utf-8"), parse_constant=reject_json_constant)
    errors = validate_episode(spec, path, root)
    if isinstance(spec, dict) and spec.get("subset") != subset:
        errors.append(f"{path}: episode subset does not match manifest subset {subset}")
    if errors:
        raise ValueError("\n".join(errors))
    return spec


def episode_identity_errors(paths: list[pathlib.Path]) -> list[str]:
    """Episode identity is global, including sources outside a task selection."""
    seen: dict[str, pathlib.Path] = {}
    errors = []
    for path in sorted(set(paths)):
        try:
            spec = json.loads(path.read_text(encoding="utf-8"), parse_constant=reject_json_constant)
        except (ValueError, OSError):
            continue  # Full schema validation reports malformed sources.
        identity = spec.get("episode_id") if isinstance(spec, dict) else None
        if not isinstance(identity, str):
            continue
        if identity in seen:
            errors.append(f"{path}: duplicate L3 episode id `{identity}` (also {seen[identity]})")
        else:
            seen[identity] = path
    return errors


def expand_episode(spec: dict[str, Any]) -> list[dict[str, Any]]:
    """Pure, deterministic materialization; no generated task files can drift."""
    tasks = []
    for key in DRIVERS:
        if key not in spec["drivers"]:
            continue
        tasks.append({
            "task_id": f"l3_{spec['episode_id']}__{key}", "task_version": 1,
            "layer": "L3", "subset_id": spec["subset"],
            "title": f"{spec['title']} ({key})", "description": spec["description"],
            "features": [f"l3.oracle.{s['op']}" for s in spec["steps"]],
            "tags": ["version.v0_5", "family.l3_episode"],
            "scene": {"kind": "self_hosted_fixture", "url": spec["env"]["url"] + "?seed={seed}&session={session}"},
            "driver": {"kind": DRIVER_REGISTRY[key]["kind"], "steps": copy.deepcopy(spec["steps"]),
                       "oracle": {"protocol": "l3_oracle/1", "diagnostics": copy.deepcopy(spec["diagnostics"]),
                                  "step_timeout_ms": spec["timeouts"]["step_ms"], "perf": copy.deepcopy(spec["perf"]),
                                  "documents": copy.deepcopy(spec["env"].get("documents", [])),
                                  **({"final_url": True} if spec["env"]["kind"] == "replay_archive" else {})}},
            "grader": {"kind": "l3_server_state"}, "chrome_gate": "required",
            "artifact_profile": "l3_standard",
            "timeouts": {"task_ms": spec["timeouts"]["episode_ms"], "hard_kill_ms": spec["timeouts"]["hard_kill_ms"]},
            "l3_episode": copy.deepcopy(spec), "l3_driver": key,
        })
    return tasks


@functools.lru_cache(maxsize=2048)
def _file_digest(path: pathlib.Path, mtime_ns: int, size: int) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_digest(path: pathlib.Path) -> str:
    path = path.resolve()
    stat = path.stat()
    return _file_digest(path, stat.st_mtime_ns, stat.st_size)


def archive_status(spec: dict[str, Any], root: pathlib.Path | None = None) -> dict[str, Any] | None:
    """Never treat a missing, corrupt or unsupported replay as an engine failure."""
    archive = spec["env"].get("archive")
    if archive is None:
        return None
    path = (root or ROOT) / archive["ref"]
    if not path.is_file():
        return {"available": False, "reason": "replay archive absent", **archive}
    digest = file_digest(path)
    return {"available": digest == archive["sha256"], "actual_sha256": digest,
            "reason": None if digest == archive["sha256"] else "replay archive checksum mismatch", **archive}


def data_status(spec: dict[str, Any], root: pathlib.Path | None = None) -> dict[str, Any] | None:
    """Record the pinned data receipt without fetching or trusting local metadata."""
    data = spec["env"].get("data")
    if data is None:
        return None
    root = root or ROOT
    path = (root / data["ref"]).resolve()
    allowed = (root / "build_artifacts/l3_data").resolve()
    if not path.is_relative_to(allowed) or path == allowed:
        return {**data, "available": False, "reason": "local data path escapes data directory"}
    try:
        digest = file_digest(path)
    except OSError:
        return {**data, "available": False, "reason": "local data absent or unreadable"}
    return {**data, "available": digest == data["sha256"], "actual_sha256": digest,
            "reason": None if digest == data["sha256"] else "local data checksum mismatch"}


def replay_driver_input(task: Any, url: str, root: pathlib.Path | None = None) -> tuple[str, list[dict[str, Any]]]:
    root = root or getattr(task, "bench_root", None) or ROOT
    spec = task.task.get("l3_episode", {})
    if spec.get("env", {}).get("kind") != "replay_archive":
        return url, task.driver.get("steps") or []
    from runner.l3_replay import Archive
    archive = Archive.load(root / spec["env"]["archive"]["ref"], spec["env"]["archive"]["sha256"])
    return archive.data["entry_url"], archive.resolve(task.driver["steps"])


def archive_problem(spec: dict[str, Any], archive: dict[str, Any], root: pathlib.Path | None = None) -> str | None:
    root = root or ROOT
    reason = archive.get("reason")
    if reason:
        return reason
    try:
        from runner.l3_replay import Archive
        frozen = Archive.load(root / archive["ref"], archive["sha256"])
        frozen.resolve(spec)
        frozen.verify_recipe(spec, root)
        if frozen.data.get("steps") != spec["steps"]:
            return "episode steps differ from the recorded capture"
    except (ValueError, KeyError, OSError) as exc:
        return f"invalid replay archive: {exc}"
    return None


def prepare_attempt(spec: dict[str, Any], store: Any, session: str, root: pathlib.Path | None = None) -> dict[str, Any] | None:
    data = data_status(spec, root)
    if data is not None and not data["available"]:
        failure = {"class": "infra", "origin": "l3_data", "detail": data["reason"], "kernel_workitem": False}
        return {"ok": False, "status": "infra", "failure": failure,
                "observations": {"data": data}, "grader": {"ok": False, "checks": [], "failure": failure}}
    archive = archive_status(spec, root)
    if archive is not None:
        reason = archive_problem(spec, archive, root)
        if not reason and (store is None or not store.has_replay(session)):
            reason = "replay archive transport is not installed for this attempt"
        if reason:
            failure = {"class": "infra", "origin": "l3_archive", "detail": reason, "kernel_workitem": False}
            return {"ok": False, "status": "infra", "failure": failure,
                    "observations": {"archive": archive},
                    "grader": {"ok": False, "checks": [], "failure": failure}}
    if store is None:
        raise ValueError("L3 requires a fixture-server state store")
    if (not store.has_state_handler(spec["episode_id"], spec["subset"])
            and any(not check["where"] for check in spec.get("success", []))):
        raise ValueError("unregistered L3 state handler requires a field in every success check")
    store.begin(session, spec["episode_id"], spec["env"]["seed"], subset=spec["subset"])
    return None


def grade(spec: dict[str, Any], state: Any, observations: dict[str, Any], root: pathlib.Path | None = None) -> dict[str, Any]:
    """Check the receipt and, for replay, native observations and the final URL."""
    if (not isinstance(state, dict) or state.get("episode_id") != spec["episode_id"]
            or state.get("seed") != spec["env"]["seed"]
            or any(not isinstance(state.get(key), list) or any(not isinstance(r, dict) for r in state[key])
                   for key in ("events", "orders", "submissions"))):
        return {"ok": False, "checks": [], "failure": {"class": "infra", "origin": "l3_state",
                "detail": "episode state missing or identity/seed mismatch", "kernel_workitem": False}}
    replay = spec["env"]["kind"] == "replay_archive"
    if replay:
        from runner.l3_replay import Archive
        try:
            frozen = Archive.load((root or ROOT) / spec["env"]["archive"]["ref"], spec["env"]["archive"].get("sha256"))
            spec = frozen.resolve(spec)
        except (ValueError, KeyError, OSError) as exc:
            return {"ok": False, "checks": [], "failure": {"class": "infra", "origin": "l3_archive",
                    "detail": f"replay grading archive unavailable: {exc}", "kernel_workitem": False}}
    checks = []
    for check in spec["success"]:
        records = state.get(check["collection"])
        matching = [r for r in records if isinstance(r, dict) and all(
            k in r and bindings._json_equal(r[k], v) for k, v in check["where"].items()
        )] if isinstance(records, list) else []
        ok = isinstance(records, list) and (bool(matching) if check["kind"] == "record_exists" else len(matching) == check["equals"])
        checks.append({"name": check["name"], "status": "pass" if ok else "fail", "evidence": f"matching_records={len(matching)}"})
    if replay:
        rows = observations.get("step_results", [])
        complete = len(rows) == len(spec["steps"]) and not observations.get("oracle_break")
        for index, step in enumerate(spec["steps"]):
            row = rows[index] if index < len(rows) else {}
            complete = complete and row.get("index") == index and row.get("op") == step["op"] and row.get("ok") is True and not row.get("skipped")
            if "target" in step:
                resolved = row.get("resolved") or {}
                complete = complete and all(resolved.get(k) == step["target"][k] for k in ("role", "name"))
        checks.append({"name": "native_oracle_steps", "status": "pass" if complete else "fail", "evidence": f"completed_rows={len(rows)}"})
        expected_url = frozen.data["gold"].get("final_url")
        actual_url = observations.get("final_url")
        # Keep an earlier driver failure or missing receipt attributable to its
        # own cause. An isolated URL read error leaves the goal unobservable.
        if (complete and not observations.get("connect_error") and observations.get("final_url_error")
                and not actual_url and all(check["status"] == "pass" for check in checks)):
            return {"ok": False, "checks": checks,
                    "failure": {"class": "infra", "origin": "l3_final_url",
                                "detail": str(observations["final_url_error"])[:1400], "kernel_workitem": False},
                    "diagnostics": {"native_final_url_error": observations["final_url_error"]},
                    "state_sha256": hashlib.sha256(canonical(state).encode()).hexdigest()}
        url_ok = isinstance(actual_url, str) and actual_url.split("#", 1)[0] == expected_url
        checks.append({"name": "native_final_url", "status": "pass" if url_ok else "fail", "evidence": f"expected={expected_url!r} observed={actual_url!r}"})
    ok = bool(checks) and all(c["status"] == "pass" for c in checks)
    reward = observations.get("in_page_reward")
    # Missing diagnostics do not become false rewards or alter the server grade.
    divergence = reward is not None and (type(reward) not in (bool, int, float) or (reward == spec["diagnostics"].get("success_value")) != ok)
    return {"ok": ok, "checks": checks,
            "failure": None if ok else {"class": "cdp_semantic", "origin": "l3_state", "detail": "episode server-state checks failed", "kernel_workitem": False},
            "diagnostics": {"in_page_reward": reward, "grader_divergence": divergence,
                            "oracle_break": observations.get("oracle_break"),
                            **({"native_final_url": observations.get("final_url"),
                                "native_final_url_error": observations.get("final_url_error")} if replay else {})},
            "state_sha256": hashlib.sha256(canonical(state).encode()).hexdigest()}


def oracle_verdict(grader: dict[str, Any], observations: dict[str, Any]) -> dict[str, Any]:
    """Attribute failed outcomes without letting a driver override a valid receipt."""
    failure = grader.get("failure") or {}
    if grader.get("ok") or failure.get("class") == "infra":
        return {"status": "pass" if grader.get("ok") else "infra", "failure": grader.get("failure")}
    broken = observations.get("oracle_break")
    connect_error = observations.get("connect_error")
    if not isinstance(broken, dict):
        if not connect_error:
            return {"status": "fail", "failure": failure}
        detail, origin = str(connect_error)[:1400], "l3_connect"
        failure_class = None
    else:
        detail = f"step {broken.get('index')} ({broken.get('op')}): {broken.get('detail', '')}"[:1400]
        origin = "l3_navigate" if broken.get("index") == -1 else "l3_oracle"
        failure_class = broken.get("failure_class")
    if failure_class == "infra":
        status, klass = "infra", "infra"
    elif re.search(r"timeout|timed?[- ]out|budget exhausted|deadline exceeded", detail, re.I):
        status, klass = "timeout", "timeout"
    elif re.search(r"\bcode[\"']?\s*:\s*-32601\b|unknown method|(?:method|[\"'][A-Za-z]\w*\.[A-Za-z]\w*[\"']) (?:not found|wasn't found)|(?:method|command).*not implemented|unsupported (?:method|command)", detail, re.I):
        status, klass = "unsupported", "engine_unsupported"
    else:
        status, klass = "fail", "navigation" if origin == "l3_navigate" else "cdp_semantic"
    return {"status": status, "failure": {"class": klass, "origin": origin,
            "detail": detail, "kernel_workitem": False}}


def grade_after_delivery(spec: dict[str, Any], fetch_state: Any, observations: dict[str, Any],
                         grace_s: float = 1.5, *, root: pathlib.Path | None = None) -> tuple[Any, dict[str, Any]]:
    """Allow bounded delivery of already-issued writes; never retry input.

    Receipt retrieval/decoding faults belong to the grader, not the engine. Poll only
    well-formed receipts whose success checks are still waiting for delivery.
    """
    deadline = time.monotonic() + grace_s
    state = None
    grader = None
    try:
        while True:
            remaining = deadline - time.monotonic()
            if grader is not None and remaining <= 0.02:
                # Do not turn a healthy, incomplete receipt into a transport
                # timeout by starting another request with sub-tick time left.
                return state, grader
            state = fetch_state(max(0.001, remaining))
            grader = grade(spec, state, observations, root)
            if grader["ok"] or (grader.get("failure") or {}).get("class") == "infra":
                return state, grader
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return state, grader
            if remaining <= 0.04:
                return state, grader
            time.sleep(min(0.04, remaining))
    except Exception as exc:
        return state, {"ok": False, "checks": [], "failure": {
            "class": "infra", "origin": "l3_state", "kernel_workitem": False,
            "detail": f"fixture state retrieval/decoding failed: {type(exc).__name__}: {exc}"[:1000]}}


def order_tasks(tasks: list[Any], order: str) -> list[Any]:
    """Change only L3 task order; membership and legacy positions stay fixed."""
    if order == "source":
        return list(tasks)
    if order != "reverse":
        raise ValueError("unknown L3 task order")
    reversed_tasks = iter(reversed([task for task in tasks if task.layer == "L3"]))
    return [next(reversed_tasks) if task.layer == "L3" else task for task in tasks]
