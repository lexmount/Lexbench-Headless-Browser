"""Deterministically rebuild MiniWoB wrappers, inventory and active episodes."""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
CONTENT = ROOT / "fixtures/l3/miniwob"
EPISODES = ROOT / "tasks/L3/miniwob"
COUNTS = {
    "book-flight": 4, "book-flight-nodelay": 4,
    "email-inbox": 2, "email-inbox-delete": 2, "email-inbox-forward": 2,
    "email-inbox-forward-nl": 2, "email-inbox-forward-nl-turk": 2,
    "email-inbox-important": 2, "email-inbox-nl-turk": 2,
    "email-inbox-noscroll": 2, "email-inbox-reply": 2, "email-inbox-star-reply": 2,
    "social-media": 4, "social-media-all": 4, "social-media-some": 4,
    "search-engine": 6, "click-tab-2-hard": 6, "click-tab-2": 3,
    "click-tab-2-medium": 3, "choose-date": 2, "choose-date-easy": 2,
    "choose-date-medium": 2, "choose-date-nodelay": 2,
    "use-autocomplete": 2, "use-autocomplete-nodelay": 2,
    "enter-date": 2, "terminal": 4,
    "form-sequence": 2, "form-sequence-2": 2, "form-sequence-3": 2,
    "order-food": 4, "login-user": 2, "login-user-popup": 2,
}
DRIVERS = ["cdp_use", "agent_browser", "chrome_devtools_mcp", "playwright"]
DRIVER_SKIPS = {
    "enter-date": {
        "cdp_use": "The cdp-use oracle fills with CDP Input.insertText; Chrome 159 leaves native input[type=date] empty for the required ISO value. Confirmed 0/3 in miniwob_review_date_pilot; no native date-fill operation is available on this path.",
        "agent_browser": "Pinned agent-browser 0.31.1 fill leaves Chrome 159 native input[type=date] empty for the required ISO value. Confirmed 0/3 in miniwob_review_date_pilot; this pack does not replace ref fill with page evaluation.",
    },
}

# Each omitted environment has a source-audited reason. DOM-solvable omissions
# remain explicit instead of being mislabeled as inherently pixel-only.
EXCLUSIONS = {
    "ascending-numbers": "DOM-solvable number ordering; deferred pending a sequence grader and Chrome gate.",
    "bisect-angle": "SVG geometry requires a coordinate click at the angle bisector, without an element target there.",
    "button-delay": "DOM-solvable delayed button; deferred pending timer-specific gate and state grader.",
    "buy-ticket": "DOM ticket comparison is viable; deferred because book-flight covers a longer booking workflow.",
    "chase-circle": "Moving drawn target requires continuous coordinate tracking.",
    "choose-list": "Selectric list is DOM-solvable; deferred because form-sequence-3 covers this widget with a second action.",
    "circle-center": "SVG circle center is a coordinate target without an element identity there.",
    "click-button-sequence": "DOM-solvable button sequence; deferred in favor of longer flight, inbox and calendar chains.",
    "click-button": "Single DOM button; deferred in favor of multi-step episodes.",
    "click-checkboxes-large": "DOM-solvable large checkbox set; deferred pending exact-set server grader.",
    "click-checkboxes-soft": "DOM-solvable semantic checkbox matching; deferred pending exact-set server grader.",
    "click-checkboxes-transfer": "DOM-solvable checkbox transfer; deferred pending exact-set server grader.",
    "click-checkboxes": "DOM-solvable checkbox set; deferred pending exact-set server grader.",
    "click-collapsible-2-nodelay": "DOM accordion and links are viable; deferred pending accordion transition grader.",
    "click-collapsible-2": "DOM accordion and links are viable; deferred pending accordion transition grader.",
    "click-collapsible-nodelay": "DOM accordion is viable; deferred in favor of harder tab/link searches.",
    "click-collapsible": "DOM accordion is viable; deferred in favor of harder tab/link searches.",
    "click-color": "Target identity depends on CSS color rather than a visible textual accessible name.",
    "click-dialog-2": "DOM dialog dismissal is viable; deferred in favor of the login popup sequence.",
    "click-dialog": "DOM dialog dismissal is viable; deferred in favor of the login popup sequence.",
    "click-link": "Single DOM link; deferred in favor of tabbed link search.",
    "click-menu-2": "DOM submenu workflow is viable; deferred pending menu navigation grader.",
    "click-menu": "DOM submenu workflow is viable; deferred pending menu navigation grader.",
    "click-option": "DOM radio selection is viable; covered by the longer form-sequence-2 workflow.",
    "click-pie-nodelay": "SVG radial menu has text and geometric paths but lacks stable accessible control semantics; deferred pending a dedicated overlay and grader.",
    "click-pie": "SVG radial menu has text and geometric paths but lacks stable accessible control semantics; deferred pending a dedicated overlay and grader.",
    "click-scroll-list": "DOM multi-select is viable; deferred pending modifier-key selection coverage.",
    "click-shades": "Correct target is a visual shade comparison, without a textual element identity.",
    "click-shape": "Correct target is a drawn geometric shape, without a textual element identity.",
    "click-tab-2-easy": "One-tab variant has no tab search; deferred in favor of medium and hard variants.",
    "click-tab": "Single tab selection; deferred in favor of tab-and-link sequences.",
    "click-test-2": "Single DOM button diagnostic; deferred in favor of multi-step tasks.",
    "click-test-transfer": "Single DOM button diagnostic; deferred in favor of multi-step tasks.",
    "click-test": "Single DOM button diagnostic; deferred in favor of multi-step tasks.",
    "click-widget": "Mixed controls lack consistent accessible target semantics; requires a dedicated widget audit and grader.",
    "copy-paste-2": "Requires text-range selection and clipboard transfer outside the current role/name DSL.",
    "copy-paste": "Requires text-range selection and clipboard transfer outside the current role/name DSL.",
    "count-shape": "Answer requires counting drawn geometric shapes rather than element-name interaction.",
    "count-sides": "Answer requires reading drawn polygon geometry.",
    "daily-calendar": "Calendar event placement requires dragging in time-grid geometry.",
    "draw-circle": "Requires drawing a freehand SVG path with pointer coordinates.",
    "draw-line": "Requires drawing an SVG stroke through a point using coordinates.",
    "enter-password": "DOM form is viable; deferred in favor of login credential and popup sequences.",
    "enter-text-2": "DOM input is viable; deferred in favor of forms with multiple controls.",
    "enter-text-dynamic": "DOM input is viable; deferred pending dynamic mutation-specific server grader.",
    "enter-text": "DOM input is viable; deferred in favor of forms with multiple controls.",
    "enter-time": "Native time input is viable with labeling; deferred pending time-field oracle across driver surfaces.",
    "find-greatest": "DOM numeric comparison is viable; deferred pending independent comparison grader.",
    "find-midpoint": "Correct answer is a geometric midpoint coordinate.",
    "find-word": "DOM text lookup is viable; deferred in favor of tabbed link search.",
    "focus-text-2": "DOM focus is viable; deferred pending focus-state server observation.",
    "focus-text": "DOM focus is viable; deferred pending focus-state server observation.",
    "generate-number": "DOM numeric input is viable; deferred pending constraint-based server grader.",
    "grid-coordinate": "Task requires translating a grid coordinate into a spatial target.",
    "guess-number": "DOM feedback loop is viable; deferred pending server-owned number and feedback state.",
    "highlight-text-2": "Requires a text-range selection operation outside the role/name DSL.",
    "highlight-text": "Requires a text-range selection operation outside the role/name DSL.",
    "hot-cold": "Feedback is determined by pointer coordinates, without element-level targets.",
    "hover-shape": "Requires identifying and hovering a drawn shape.",
    "identify-shape": "Answer requires interpreting drawn geometric shapes.",
    "moving-items": "Targets move and require timing/coordinate interception.",
    "multi-layouts": "DOM form layouts are viable; deferred pending layout-specific state grader and verified oracle.",
    "multi-orderings": "DOM form orderings are viable; deferred pending ordering-specific state grader and verified oracle.",
    "navigate-tree": "DOM tree is viable; deferred pending expansion-state grader and verified oracle.",
    "number-checkboxes": "Task asks for drawing a digit in a checkbox grid from a visual reference; no textual role/name identities for cells.",
    "odd-or-even": "DOM arithmetic choice is viable; deferred in favor of longer interaction chains.",
    "phone-book": "DOM directory search is viable; deferred pending detail-page state grader.",
    "read-table-2": "DOM table lookup is viable; deferred pending independent table-answer grader.",
    "read-table": "DOM table lookup is viable; deferred pending independent table-answer grader.",
    "resize-textarea": "Task requires dragging the textarea resize handle to a geometric size.",
    "right-angle": "Correct target requires interpreting drawn angle geometry.",
    "scroll-text-2": "DOM scrolling and text lookup are viable; deferred pending scroll-position state grader.",
    "scroll-text": "DOM scrolling is viable; deferred pending scroll-position state grader.",
    "sign-agreement": "DOM scrolling and name entry are viable; deferred pending a scroll-position and agreement-state grader.",
    "simon-says": "Time-ordered flashing visual cues need an observation/timing oracle beyond frozen name targets.",
    "simple-algebra": "DOM arithmetic form is viable; deferred in favor of longer interaction chains.",
    "simple-arithmetic": "DOM arithmetic form is viable; deferred in favor of longer interaction chains.",
    "stock-market": "DOM buy button is viable but correctness depends on a changing price and threshold; deferred pending server-owned time/price state.",
    "text-editor": "Rich text formatting requires selection-range operations outside the current DSL.",
    "text-transform": "DOM text transformation is viable; deferred pending independent transformation grader.",
    "tic-tac-toe": "Board positions lack textual role/name identities and require a game-state oracle.",
    "unicode-test": "Single DOM diagnostic; deferred in favor of multi-step tasks.",
    "use-colorwheel-2": "Color wheel target requires visual coordinate selection; its GPL/commercial JSColor dependency is omitted from the MIT vendor subset.",
    "use-colorwheel": "Color wheel target requires visual coordinate selection; its GPL/commercial JSColor dependency is omitted from the MIT vendor subset.",
    "use-slider-2": "Keyboard slider controls may be viable; deferred because form-sequence exercises a slider plus another control.",
    "use-slider": "Keyboard slider control is viable; covered by the longer form-sequence workflow.",
    "use-spinner": "DOM spinner is viable; deferred pending keyboard increment grader and Chrome gate.",
    "visual-addition": "Answer requires counting visual objects without textual identities.",
}


def step(op: str, role: str, name: str, **kwargs: object) -> dict:
    return {"op": op, "target": {"role": role, "name": name}, **kwargs}


def calendar(date: str) -> list[dict]:
    month = int(date.split("/")[0])
    return ([step("click", "textbox", "Date")]
            + [step("click", "button", "Previous month") for _ in range(12 - month)]
            + [step("click", "link", date)])


def plan(env: str, g: dict) -> list[dict]:
    steps = [step("click", "button", "Start episode")]
    kind = g["kind"]
    if kind == "email":
        index = next(i for i, e in enumerate(g["emails"]) if e["name"] == g["sender"] and e["subject"] == g["subject"] and e["body"] == g["body"])
        steps += [step("click", "button", "Search inbox"), step("fill", "textbox", "Search inbox", value=g["sender"]),
                  step("press", "textbox", "Search inbox", key="End"),
                  step("click", "button", f"Open email {index + 1} from {g['sender']}")]
        if g["action"] in {"delete", "important"}:
            name = "Delete" if g["action"] == "delete" else "Star"
            steps += [step("click", "button", f"{name} email from {g['sender']}")]
        elif g["action"] == "reply":
            steps += [step("click", "button", "Reply"), step("fill", "textbox", "Reply message", value=g["reply"]), step("click", "button", "Send reply")]
        else:
            steps += [step("click", "button", "Forward"), step("fill", "textbox", "Forward to", value=g["to"]), step("click", "button", "Send forward")]
    elif kind == "social":
        indices = [i for i, p in enumerate(g["posts"]) if p["username"] == g["user"]][:g["amount"]]
        for i in indices:
            if not g["toggle"] and g["action"] not in {"reply", "retweet", "like"}:
                steps += [step("click", "button", f"More post {i + 1} by {g['user']}")]
            steps += [step("click", "button", f"{g['actionName']} post {i + 1} by {g['user']}")]
        if g["toggle"]:
            steps += [step("click", "button", "Submit")]
    elif kind == "flight":
        for label, value in [("From", g["origin"]), ("To", g["destination"])]:
            steps += [step("fill", "textbox", label, value=value), step("click", "option", value)]
        steps += calendar(g["date"]) + [step("click", "button", "Search")]
        price = g["flights"][g["index"]]["price"]
        steps += [step("click", "button", f"Book flight for ${price} (flight {g['index'] + 1})")]
    elif kind == "search":
        steps += [step("fill", "textbox", "Search query", value=g["query"]), step("click", "button", "Search")]
        if g["index"] // 3:
            steps += [step("click", "link", str(g["index"] // 3 + 1))]
        target = step("click", "link", g["results"][g["index"]]["title"])
        start = g["index"] // 3 * 3
        matches = [i for i in range(start, start + 3) if g["results"][i]["title"] == g["results"][g["index"]]["title"]]
        if len(matches) > 1:
            target["target"]["nth"] = matches.index(g["index"])
        steps += [target]
    elif kind == "tabs":
        tab = str(g["tab"]) if env.endswith("-hard") else f"Tab #{g['tab']}"
        steps += [step("click", "tab", tab)]
        if not g["absent"]:
            target = step("click", "link", g["text"])
            if sum(l["text"] == g["text"] and l["tab"] == g["tab"] for l in g["links"]) > 1:
                target["target"]["nth"] = 0
            steps += [target]
    elif kind == "date":
        if env == "enter-date":
            month, day, year = g["date"].split("/")
            steps += [step("fill", "textbox", "Date", value=f"{year}-{month}-{day}")]
        else:
            steps += calendar(g["date"])
        steps += [step("click", "button", "Submit")]
    elif kind == "autocomplete":
        steps += [step("fill", "textbox", "Tags:", value=g["prefix"]), step("click", "option", g["item"]), step("click", "button", "Submit")]
    elif kind == "terminal":
        file = next(f for f in g["files"] if (f.endswith("." + g["extension"]) if g["extension"] else "." not in f))
        steps += [step("fill", "textbox", "Terminal command", value="rm " + file),
                  step("press", "textbox", "Terminal command", key="Enter")]
    elif kind == "form-slider":
        # Keyboard navigation preserves the upstream slider behavior; no dragging.
        steps += [step("press", "slider", "Value", key="Home" if g["value"] <= 0 else "End")]
        steps += [step("press", "slider", "Value", key="ArrowRight" if g["value"] <= 0 else "ArrowLeft")
                  for _ in range(10 - abs(g["value"]))]
        steps += [step("click", "checkbox", f"Checkbox {g['checkbox']}"), step("click", "button", "Submit")]
    elif kind == "form-radio":
        steps += [step("click", "radio", f"Radio {g['radio']}"), step("fill", "textbox", f"Textbox {g['textbox']}", value=str(g["value"])), step("click", "button", "Submit")]
    elif kind == "form-dropdown":
        steps += [step("click", "button", "Choose height"), step("click", "option", g["choice"]), step("click", "button", g["button"])]
    elif kind == "login":
        for field in ["username", "password"]:
            if g.get("popup") == field:
                steps += [step("click", "textbox", field.title()), step("click", "button", "Cancel")]
            steps += [step("fill", "textbox", field.title(), value=g[field])]
        steps += [step("click", "button", "OK" if env.endswith("-popup") else "Login")]
    elif kind == "food":
        names = [i["name"].strip() for i in g["items"]] if g["mode"] == "names" else [next(i["name"].strip() for i in g["menu"] if g["type"] in i["types"])] * g["amount"]
        steps += [step("click", "button", "Add " + name) for name in names]
        steps += [step("click", "button", "Order!")]
    else:
        raise ValueError(kind)
    return steps + [step("wait_for", "status", "Outcome recorded")]


def products() -> dict[pathlib.Path, str]:
    requests = []
    for env, count in sorted(COUNTS.items()):
        for ordinal in range(1, count + 1):
            episode_id = f"miniwob_{env.replace('-', '_')}_{ordinal:02d}"
            seed = str(int(hashlib.sha256(episode_id.encode()).hexdigest()[:8], 16))
            requests.append({"episode_id": episode_id, "env": env, "seed": seed})
    proc = subprocess.run(["node", str(CONTENT / "harness/reference.cjs")], input=json.dumps(requests),
                          text=True, capture_output=True, check=True, timeout=120)
    goals = json.loads(proc.stdout)
    output = {}
    dumps = lambda value: json.dumps(value, indent=2, ensure_ascii=False) + "\n"
    # Only task code gets the seeded stream. Replacing global Math.random, even
    # just during genProblem(), lets interleaved library calls shift the goal.
    # Keep originals byte-identical and emit auditable adapted application files.
    for source, name in [("core/core.js", "core.js"), ("common/ui_utils.js", "ui_utils.js")]:
        output[CONTENT / "harness/task" / name] = (CONTENT / "upstream" / source).read_text().replace(
            "Math.random", "LexbenchFreeze.taskRandom")
    for request, goal in zip(requests, goals):
        env, episode_id = request["env"], request["episode_id"]
        spec = {
            "schema_version": 1, "episode_id": episode_id, "subset": "l3.miniwob",
            "title": f"MiniWoB++ {env}, frozen case {episode_id.rsplit('_', 1)[1]}",
            "description": f"Solve the upstream {env} environment through accessible controls; the server independently checks the seed-derived goal and submitted application state.",
            "env": {"kind": "fixture", "url": f"/fixtures/l3/miniwob/envs/{env}.html", "seed": request["seed"]},
            "drivers": [driver for driver in DRIVERS if driver not in DRIVER_SKIPS.get(env, {})],
            "driver_skips": DRIVER_SKIPS.get(env, {}),
            "steps": plan(env, goal),
            "success": [{"kind": "record_exists", "name": "miniwob_server_goal", "collection": "submissions", "where": {"kind": "miniwob_outcome", "server_success": True}}],
            "diagnostics": {"in_page_reward": "WOB_RAW_REWARD_GLOBAL", "success_value": 1},
            "timeouts": {"step_ms": 8000, "episode_ms": 120000, "hard_kill_ms": 135000},
            "perf": {"step_latency": True, "wall_time": True, "memory": False},
        }
        output[EPISODES / (episode_id + ".episode.json")] = dumps(spec)
    routes = {}
    for env in sorted(COUNTS):
        html = (CONTENT / "upstream/miniwob" / (env + ".html")).read_text()
        # A <base> would make jQuery UI mistake local #tabs anchors for remote
        # documents. Rewrite only upstream asset paths and retain local hashes.
        html = html.replace('../', '/fixtures/l3/miniwob/upstream/')
        for source, name in [("core/core.js", "core.js"), ("common/ui_utils.js", "ui_utils.js")]:
            html = html.replace('/fixtures/l3/miniwob/upstream/' + source,
                                '/fixtures/l3/miniwob/harness/task/' + name)
        # Inline scripts are environment generators/handlers, never libraries.
        html = re.sub(r"<script>([\s\S]*?)</script>",
                      lambda m: "<script>" + m[1].replace("Math.random", "LexbenchFreeze.taskRandom") + "</script>", html)
        html = html.replace("<head>", '<head>\n<!-- Lexbench wrapper; upstream original is retained separately. -->\n<script src="/fixtures/l3/miniwob/harness/determinism.js"></script>', 1)
        html = html.replace("</head>", '<link rel="stylesheet" href="/fixtures/l3/miniwob/harness/accessibility.css">\n<script src="/fixtures/l3/miniwob/harness/bridge.js"></script>\n</head>', 1)
        output[CONTENT / "envs" / (env + ".html")] = html
        routes[f"/l3/miniwob/{env}.html"] = f"l3/miniwob/envs/{env}.html"
    output[CONTENT / "routes.fragment.json"] = dumps(routes)
    inventory = []
    for path in sorted((CONTENT / "upstream/miniwob").glob("*.html")):
        env = path.stem
        source = path.read_text()
        if env in COUNTS:
            reason = "Seed-derived role/name oracle and independent domain grader; accessibility labels supplied by the harness overlay."
        elif env.startswith("drag-"):
            reason = "Requires dragging a shape, item or resize handle using geometric positions; excluded from the element-level oracle."
        else:
            reason = EXCLUSIONS[env]  # Missing audits fail closed.
        inventory.append({"env": env, "source": f"upstream/miniwob/{env}.html",
                          "source_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                          "vendored": True,
                          "status": "included" if env in COUNTS else "excluded",
                          "reason": reason,
                          "skip_reason": None if env in COUNTS else reason,
                          "interaction_events": sorted(set(re.findall(r"\.on\(['\"]([a-z]+)['\"]", source))),
                          "episode_count": COUNTS.get(env, 0)})
    metadata = json.loads((CONTENT / "UPSTREAM.json").read_text())
    inventory += [{**e, "skip_reason": e["reason"]} for e in metadata["excluded_environments"]]
    output[CONTENT / "INVENTORY.json"] = dumps({"schema_version": 1, "upstream_tag": "v1.1",
        "upstream_commit": "a7658beb68e1d3572329e06734c5822bd284ddc8",
        "environment_count": len(inventory), "included_environment_count": len(COUNTS),
        "episode_count": len(requests), "environments": inventory})
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if committed generated bytes differ")
    args = parser.parse_args()
    output = products()
    stale = []
    for path, body in output.items():
        if args.check:
            if not path.is_file() or path.read_text() != body:
                stale.append(str(path.relative_to(ROOT)))
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body)
    expected = set(output)
    for folder, pattern in [(EPISODES, "*.json"), (CONTENT / "envs", "*.html")]:
        for path in folder.glob(pattern):
            if path not in expected:
                if args.check:
                    stale.append(str(path.relative_to(ROOT)))
                else:
                    path.unlink()
    if stale:
        print("Stale MiniWoB products: " + ", ".join(stale), file=sys.stderr)
        return 1
    print(f"MiniWoB: {sum(COUNTS.values())} episodes, {len(COUNTS)} environments; generated bytes {'verified' if args.check else 'written'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
