from __future__ import annotations

import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
from urllib.parse import unquote, urlsplit

import pytest

from runner import run as runner_run
from tools import build_explorer_site as explorer


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def data():
    return explorer.build_data()


@pytest.fixture(scope="module")
def sites(tmp_path_factory):
    directory = tmp_path_factory.mktemp("explorer")
    for name in ("first", "second"):
        subprocess.run([sys.executable, str(ROOT / "tools/build_explorer_site.py"),
                        "--out", str(directory / name)], cwd=directory, check=True, capture_output=True)
    return directory / "first", directory / "second"


class Document(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.links = []
        self.assets = []
        self.ids = []
        self.scripts = []
        self.embedded = []
        self.in_data = False
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        for key in ("href", "src"):
            if attrs.get(key):
                self.links.append(attrs[key])
        if "srcset" in attrs:
            self.links.extend(part.split()[0] for part in attrs["srcset"].split(",") if part.strip())
        if tag == "script":
            self.scripts.append(attrs)
            self.in_data = attrs.get("id") == "explorer-data"
        if tag == "script" and attrs.get("src"):
            self.assets.append(attrs["src"])
        if tag == "link" and attrs.get("rel") == "stylesheet":
            self.assets.append(attrs["href"])

    def handle_data(self, text):
        if self.in_data:
            self.embedded.append(text)

    def handle_endtag(self, tag):
        if tag == "script":
            self.in_data = False


def test_output_is_deterministic_and_self_contained(sites):
    first, second = sites
    expected_top = {"index.html", "app.js", "styles.css", "data.json", "assets", "SHA256SUMS"}
    expected_assets = {"favicon.png", "lexmount-mark.png", "chrome.png", "moli.png",
                       "lightpanda.png", "obscura.png", "kitesurf.png"}
    assert {p.name for p in first.iterdir()} == expected_top
    assert {p.name for p in second.iterdir()} == expected_top
    assert {p.name for p in (first / "assets").iterdir()} == expected_assets
    assert {p.name for p in (second / "assets").iterdir()} == expected_assets
    first_files = {p.relative_to(first).as_posix() for p in first.rglob("*") if p.is_file()}
    second_files = {p.relative_to(second).as_posix() for p in second.rglob("*") if p.is_file()}
    assert first_files == second_files
    for rel in sorted(first_files):
        assert (first / rel).read_bytes() == (second / rel).read_bytes(), rel
    document = Document((first / "index.html").read_text(encoding="utf-8"))
    assert len(document.ids) == len(set(document.ids))
    assert json.loads("".join(document.embedded)) == json.loads((first / "data.json").read_text())
    assert document.assets == ["styles.css", "app.js"]
    assert len(document.scripts) == 2
    assert document.scripts[1]["type"] == "application/json"
    for link in document.links:
        parsed = urlsplit(link)
        if not parsed.scheme and not parsed.netloc and parsed.path:
            assert (first / unquote(parsed.path)).is_file(), link
    assert not re.search(r"@import|https?://", (first / "styles.css").read_text())
    assert not re.search(r"\bfetch\s*\(|XMLHttpRequest|https?://", (first / "app.js").read_text())
    assert (first / "data.json").stat().st_size < 1_200_000
    recorded_files = set()
    for line in (first / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ")
        recorded_files.add(name)
        assert hashlib.sha256((first / name).read_bytes()).hexdigest() == digest
    assert recorded_files == (first_files - {"SHA256SUMS"})


def test_embedded_json_cannot_terminate_the_script(monkeypatch, tmp_path):
    unsafe = {"summary": '</script><script>alert("x")</script>&<tag>'}
    monkeypatch.setattr(explorer, "build_data", lambda root: unsafe)
    explorer.build_site(tmp_path)
    document = Document((tmp_path / "index.html").read_text())
    assert len(document.scripts) == 2
    assert json.loads("".join(document.embedded)) == unsafe


def test_entire_corpus_matches_source_files(data):
    source_paths = sorted(ROOT.glob("tasks/L1/**/*.json")) + sorted(ROOT.glob("tasks/L2/**/*.json"))
    indexed = {task["task_id"]: task for task in data["tasks"]}
    subsets = {s["subset_id"]: s for s in data["subsets"]}
    assert len(source_paths) == len(data["tasks"]) == len(indexed) == 1928
    assert len(subsets) == 18
    assert data["bench"]["bench_version"] == "0.4.2"
    assert {layer: sum(t["layer"] == layer for t in indexed.values()) for layer in ("L1", "L2")} == {"L1": 1740, "L2": 188}
    for path in source_paths:
        raw = path.read_bytes()
        source = json.loads(raw)
        task = indexed[source["task_id"]]
        assert (task["layer"], task["subset"], task["driver"], task["tags"]) == (
            source["layer"], source["subset_id"], source["driver"]["kind"], source.get("tags", []))
        original_summary = " ".join((source.get("description") or source.get("title", "")).split())
        assert task["summary"] == original_summary or original_summary.startswith(task["summary"].removesuffix("…"))
        assert len(task["summary"]) <= explorer.SUMMARY_LIMIT
        contract = data["contracts"][task["contract"]]
        assert contract["fixture"] == source["scene"]
        assert contract["grader"] == {key: value for key, value in source["grader"].items() if key != "checks"}
        assert contract["script"] == source["driver"].get("script")
        assert len(task["steps"]) <= explorer.PREVIEW_LIMIT
        assert len(task["checks"]) <= explorer.PREVIEW_LIMIT
        assert len(task["steps"]) <= task["preview_counts"][0]
        assert len(task["checks"]) <= task["preview_counts"][1]
        assert task["sha256"] == hashlib.sha256(raw).hexdigest()
        indexed_path = subsets[task["subset"]]["task_glob"].replace("*.json", task["task_id"] + ".json")
        assert indexed_path == path.relative_to(ROOT).as_posix()
    for subset in subsets.values():
        assert subset["tasks"] == sum(t["subset"] == subset["subset_id"] for t in indexed.values())


def test_capabilities_keep_all_verdicts_and_probe_roles(data):
    scores = explorer.read_json(ROOT, explorer.SCORES)
    source = scores["evaluation_axes"]["web_platform_workflow_semantic_correctness"]
    capabilities = data["semantic"]["capabilities"]
    assert len(capabilities) == 72
    assert capabilities == source["capabilities"]
    assert data["semantic"]["by_engine"] == source["by_engine"]
    assert data["semantic"]["semantic_capabilities"] == 64
    task_ids = {task["task_id"] for task in data["tasks"]}
    categories = {cap["category"] for cap in capabilities.values()}
    assert {"css", "storage", "dom", "workflow", "crypto", "url"} <= categories
    for capability in capabilities.values():
        for role in ("semantic_probe_task_ids", "diagnostic_task_ids", "driver_cross_check_task_ids"):
            assert set(capability[role]) <= task_ids
        for verdict in capability["by_engine"].values():
            assert 0 <= verdict["pass"] <= verdict["total"]


def test_snapshots_and_scoring_populations_are_preserved(data):
    assert data["results"] == explorer.read_json(ROOT, explorer.RESULTS)
    assert data["results"]["moli_refresh"]["passed"] == 1928
    assert data["results"]["moli_refresh"]["comparable_passed"] == 1308
    assert data["results"]["kitesurf"]["comparable_passed"] == 812
    assert data["results"]["moli_resources"]["resource_comparison_eligible"] is False
    assert data["results"]["october_snapshot"]["resource_comparison_eligible"] is False
    assert [(e["engine"], e["passed"]) for e in data["august"]["engines"]] == [
        ("chrome", 1926), ("moli", 1556), ("lightpanda", 845), ("obscura", 762)]
    source = explorer.read_json(ROOT, explorer.SCORES)
    assert data["august"]["failure_classes"] == source["failure_classes"]
    assert data["august"]["failure_origins"] == source["failure_origins"]
    for layer in ("L1", "L2"):
        for subset, counts in source["layers"][layer]["by_subset"].items():
            assert data["august"]["attempt_subsets"][subset] == counts
    for engine in explorer.ENGINES:
        assert sum(s["by_engine"][engine] for s in data["august"]["subsets"].values()) == next(
            e["passed"] for e in data["august"]["engines"] if e["engine"] == engine)
    resources = explorer.read_json(ROOT, explorer.RESOURCES)
    assert data["resources"]["resource_comparison_eligible"] is True
    assert data["resources"]["intersection_attempts"] == 1045
    for engine in explorer.ENGINES:
        assert data["resources"]["by_engine"][engine]["metrics"] == resources["by_engine"][engine]["metrics"]
    assert data["resources"]["observer_effect"] == resources["observer_effect"]
    assert data["resources"]["cold_start"] == resources["cold_start"]["by_engine"]


def test_pins_and_fingerprints_match_repository(data):
    pins = explorer.read_json(ROOT, "harness_pins.json")
    bindings = explorer.read_json(ROOT, explorer.BINDINGS)
    assert len(data["drivers"]) == 13
    assert {d["driver_id"] for d in data["drivers"]} == set(bindings["driver_ids"])
    assert {d["ecosystem"] for d in data["drivers"]} == {"Node", "Python", "Go", "Rust", "Ruby"}
    for driver in data["drivers"]:
        assert driver["version"] == pins["drivers"][driver["name"]]["version"]
        assert driver["control_path"] == pins["drivers"][driver["name"]]["used_by"]
    assert data["support_binaries"] == {"chromedriver": pins["drivers"]["chromedriver"]}
    for source in data["sources"]:
        assert source["sha256"] == hashlib.sha256((ROOT / source["path"]).read_bytes()).hexdigest()
    digest = hashlib.sha256()
    for subset in data["subsets"]:
        for path in sorted(ROOT.glob(subset["task_glob"])):
            digest.update(path.relative_to(ROOT).as_posix().encode() + b"\0" + path.read_bytes() + b"\0")
    assert data["corpus_sha256"] == digest.hexdigest()
    assert len(data["release_assets"]) == 6
    for name, sha in data["release_assets"].items():
        for language in ("", ".zh"):
            assert f"{sha}  {name}" in (ROOT / f"docs/EVIDENCE{language}.md").read_text()


def test_client_filters_verdicts_and_commands_use_real_runner_options(data, sites):
    node = shutil.which("node")
    if not node:
        pytest.skip("Optional JavaScript behavior check requires Node; the site build is stdlib-only")
    first, _ = sites
    script = r"""
const fs = require('node:fs');
const assert = require('node:assert/strict');
const app = require(process.argv[1]);
const data = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
assert.equal(app.searchTasks(data.tasks, {}).length, 1928);
assert.equal(app.searchTasks(data.tasks, {layer:'L2'}).length, 188);
assert.equal(app.searchTasks(data.tasks, {subset:'l1.raw_cdp', driver:'raw_cdp'}).length, 375);
assert.equal(app.searchTasks(data.tasks, {query:'not-a-task-in-this-corpus'}).length, 0);
for (const task of data.tasks) {
  assert.equal(app.searchTasks([task], {query:task.task_id})[0], task);
  assert.ok(app.taskPath(data, task).endsWith('/' + task.task_id + '.json'));
}
assert.equal(app.verdict({pass:3,total:3}), 'pass');
assert.equal(app.verdict({pass:1,total:3}), 'partial');
assert.equal(app.verdict({pass:0,total:3}), 'fail');
assert.equal(app.verdict(undefined), 'unscored');
assert.equal(app.verdict({pass:0,total:0}), 'unscored');
assert.equal(app.percent(1556,1928), '80.71%');
assert.equal(app.percent(1795,1928), '93.10%');
const task = data.tasks.find(t => t.task_id === 'v2_wpt_crypto_sha256_abc');
assert.equal(app.searchTasks(data.tasks, {layer:'L2', subset:task.subset, query:'crypto sha256'}).some(t => t.task_id === task.task_id), true);
assert.equal(app.escape('<script>&"'), '&lt;script&gt;&amp;&quot;');
assert.match(app.command(data, {scope:'task',engine:'moli',layout:'realtime'}), /Select a task/);
const commands = [];
for (const scope of ['smoke','task','subset','full']) {
  for (const engine of ['chrome','moli','lightpanda','obscura','all']) {
    for (const layout of ['realtime','on','off']) {
      commands.push({scope, engine, layout, command:app.command(data, {scope,engine,layout,task,subset:task.subset})});
    }
  }
}
process.stdout.write(JSON.stringify({commands,task_id:task.task_id,subset:task.subset}));
"""
    result = subprocess.run([node, "-e", script, str(first / "app.js"), str(first / "data.json")],
                            check=True, capture_output=True, text=True)
    output = json.loads(result.stdout)
    parser = runner_run.build_parser()
    for case in output["commands"]:
        argv = shlex.split(case["command"])
        assert argv[:4] == ["python3", "-m", "runner.run", "run"]
        args = parser.parse_args(argv[3:])
        assert args.score_mode == "independent"
        assert args.k == data["bench"]["default_k_runs"]
        if case["scope"] == "smoke":
            assert args.subset == ["l1.raw_cdp"]
            assert args.tag == ["purpose.smoke"]
        elif case["scope"] == "task":
            assert args.task == [output["task_id"]]
        elif case["scope"] == "subset":
            assert args.subset == [output["subset"]]
        else:
            assert args.subset is None and args.task is None
        assert args.engines == (",".join(explorer.ENGINES) if case["engine"] == "all" else case["engine"])
        if case["engine"] in ("moli", "all"):
            assert args.moli_layout == case["layout"]


def test_builder_rejects_stale_evidence(monkeypatch):
    read_json = explorer.read_json

    def stale(root, name):
        result = read_json(root, name)
        if name == explorer.RESULTS:
            result["tasks"] += 1
        return result

    monkeypatch.setattr(explorer, "read_json", stale)
    with pytest.raises(ValueError, match="Manifest corpus"):
        explorer.build_data()


def markdown_links(path):
    text = re.sub(r"^```.*?^```[^\n]*", "", path.read_text(encoding="utf-8"), flags=re.M | re.S)
    parsed = Document(text)
    return parsed.links + re.findall(r"\]\(<?([^\s)>]+)>?(?:\s+[\"'][^\n]*?)?\)", text) + re.findall(
        r"^\[[^\]]+\]:\s*<?([^\s>]+)", text, re.M)


def test_documentation_relative_links():
    paths = [ROOT / name for name in ("README.md", "README.zh.md")]
    paths += [ROOT / f"docs/{name}{language}.md" for name in ("EVIDENCE", "REPRODUCE", "RESULTS", "RUNNING")
              for language in ("", ".zh")]
    paths += sorted((ROOT / "docs/reports").glob("*.md"))
    for path in paths:
        for href in markdown_links(path):
            url = urlsplit(href)
            if url.scheme or url.netloc:
                continue
            target = (path.parent / unquote(url.path) if url.path else path).resolve()
            assert target.is_relative_to(ROOT), (path, href)
            assert target.exists(), (path.relative_to(ROOT), href)
            if url.fragment and target.suffix == ".md":
                text = target.read_text(encoding="utf-8")
                headings = re.findall(r"^#+\s+(.+)", text, re.M)
                anchors = {re.sub(r"[^\w\s-]", "", re.sub(r"<[^>]*>", "", h).lower().strip()).replace(" ", "-")
                           for h in headings}
                anchors.update(re.findall(r"(?:id|name)=[\"']([^\"']+)", text))
                assert unquote(url.fragment) in anchors, (path.relative_to(ROOT), href)
