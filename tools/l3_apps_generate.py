#!/usr/bin/env python3
"""Render the seventy frozen app episodes and their dimension coverage ledger."""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fixtures.l3.apps import cases
from runner import l3

APPS_ROOT = ROOT / "fixtures/l3/apps"
EPISODES = ROOT / "tasks/L3/apps"
TITLES = {key: value[0] for key, value in cases.APPS.items()}
REFS = {"inventory": "Supplier policy", "forum": "Community guidelines",
        "travel": "Itinerary details", "helpdesk": "Troubleshooting guide"}
DIMENSIONS = ("long_horizon", "dom_complexity", "network_async", "multi_context", "layout_dependence")


def core_episode_paths():
    return [EPISODES / "apps_demo_checkout.episode.json", *sorted(EPISODES.glob("apps_core_*.episode.json"))]


def driver_skips(c):
    app, mode = c["app"], c["mode"]
    mcp = {
        "shop": "City fill in apps_shop_purchase_01 (step 19) stays unready with hit=false under the fixed status bar",
        "inventory": "Inventory results keyboard scrolling in apps_inventory_restock_01 (step 6) exceeds the step budget",
        "forum": "Discussion results keyboard scrolling in apps_forum_publish_01 (step 6) exceeds the step budget",
        "mail": ("Connect work account click in apps_mail_compose_01 (step 5) stays unready" if mode == "compose" else
                 "Mail results keyboard scrolling in apps_mail_reply_01 (step 13) exceeds the step budget"),
        "calendar": ("Meeting title fill in apps_calendar_meeting_01 (step 6) stays unready" if mode == "meeting" else
                     "Event results keyboard scrolling in apps_calendar_reschedule_01 (step 6) exceeds the step budget"),
        "travel": "Traveler name fill in apps_travel_reserve_01 (step 7) stays unready",
        "helpdesk": "Case results keyboard scrolling in apps_helpdesk_resolve_01 (step 6) exceeds the step budget",
    }[app]
    skips = {
        "chrome_devtools_mcp": f"Chrome 159 / chrome-devtools-mcp 1.6.0: {mcp}; all three pilot attempts time out. The pinned native UID/readiness/keyboard-scroll path needs support for this workflow. See docs/l3/apps-driver-probes.json.",
    }
    cdp = {
        "forum": "apps_forum_publish_01 step 12 Subscribe to thread remains unactionable and exhausts the click deadline in 3/3 trials",
    }
    if app in cdp:
        skips["cdp_use"] = f"Chrome 159 / cdp-use 1.4.5 after core frame support: {cdp[app]}. This path needs stable native frame/hit-test handling for this workflow. See docs/l3/apps-driver-probes.json."
    if app in REFS or app == "mail":
        skips["agent_browser"] = "Chrome 159 / agent-browser 0.31.1: native click @ref on a synchronous window.close can hang without an acknowledgement; apps_forum_moderate_01 step 26 timed out in the integrated gate and subsequent native CLI close also hung. This workflow closes the same reference/sign-in context and needs native CLI lifecycle recovery before binding. See docs/l3/apps-driver-probes.json."
    if app == "shop":
        skips["agent_browser"] = "Chrome 159 / agent-browser 0.31.1: the native snapshot after the payment iframe is removed can hang, followed by native CLI close also hanging. The complete integrated v6 run reproduces four terminal snapshot timeouts despite native main-frame reselection; successful server receipts remain pass, but the full native observation sequence cannot qualify reliably. All ten shop workflows share this iframe-removal lifecycle. See docs/l3/apps-driver-probes.json."
    return skips


def target(op, role, name, **extra):
    return {"op": op, "target": {"role": role, "name": name}, **extra}


def click(name, role="button", **extra):
    return target("click", role, name, **extra)


def fill(name, value, role="textbox"):
    return target("fill", role, name, value=str(value))


def select(name, label):
    return target("select", "combobox", name, value=label)


def wait(name, role="status"):
    return target("wait_for", role, name)


def press(name, key, role="slider"):
    return target("press", role, name, key=key)


def scroll(name, amount):
    return target("scroll", "region", name, direction="down", amount=amount)


def refresh():
    return [click("Refresh workspace"), wait("Workspace ready")]


def save():
    return [click("Save draft"), wait("Draft saved"), *refresh()]


def reference(app):
    return [click(f"Open {REFS[app]}", "link"), {"op": "switch_tab", "title": REFS[app]},
            scroll("Reference document", 1400), click("Acknowledge reference"), wait("Reference acknowledged"),
            click("Close reference tab", allow_context_close=True), {"op": "switch_tab", "title": TITLES[app]}]


def finish(navigate, review):
    return [click(navigate), click(review), wait(review, "dialog"),
            click("Confirm and commit"), wait("Record committed")]


def virtual(search_name, query, region, record_name, verb, row):
    return [fill(search_name, query, "searchbox"), wait(f"Results ready for {query}"),
            wait(f"Results stable for {query}: 80 records"),
            scroll(region, row * 56 - 112), click(f"{verb} {record_name}")]


def payment():
    # Frame discovery is by its observed accessible name/title; button names are unique.
    return [wait("Payment widget ready"), click("Use test card 4242"),
            click("Accept payment terms", "checkbox"), click("Authorize payment"),
            wait("Payment authorized"), wait("Payment confirmed")]


def steps(c):
    app, mode, i, row = c["app"], c["mode"], c["variant"], c["row"]
    g = cases.goal(c)
    result = [click("Dismiss onboarding"), click("Collapse workspace banner"), wait("Live sync ready")]
    if app == "shop":
        name = cases.PRODUCTS[i - 1]["name"]
        color = "Moss" if i % 2 else "Slate"
        result += [fill("Search products", name, "searchbox"), wait(f"Results ready for {name}"),
                   wait(f"Results stable for {name}: 1 records"),
                   select(f"Color for {name}", color), click(f"Add {name}"), wait("Cart synchronized"),
                   click(f"Add {name}"), wait("Cart synchronized"),
                   fill("Search products", "Repair kit", "searchbox"), wait("Results ready for Repair kit"),
                   click("Add Repair kit"), wait("Cart synchronized"), click("Cart")]
        if mode == "revise":
            result += [select(f"Quantity for {name}", "3"), wait("Cart synchronized"),
                       click("Remove Repair kit"), wait("Cart synchronized")]
        result += [click("Continue to delivery"), fill("Customer name", g["customer"]),
                   fill("Street address", g["address"]), fill("City", g["city"]),
                   select("Delivery method", "Express" if mode == "revise" else "Standard"),
                   fill("Coupon code", "FIELD10"), fill("Gift note", g["gift_note"]), *save(),
                   click("Continue to payment"), *payment(), click("Place order"),
                   wait("Place order", "dialog"), click("Confirm and commit"), wait("Record committed")]
    elif app == "inventory":
        result += virtual("Search inventory", "Field", "Inventory results", f"Field kit {row:03d}", "Edit", row)
        result += [fill("Stock on hand", g["stock"], "spinbutton"), fill("Unit price cents", g["price"], "spinbutton"),
                   select("Product category", "Expedition"), fill("Change reason", g["reason"]),
                   click("Publish inventory changes"), *save(), *reference(app),
                   *finish("Review inventory update", "Apply inventory update")]
    elif app == "forum":
        result += virtual("Search discussions", "Transit", "Discussion results", f"Transit proposal {row:03d}", "Open", row)
        result += [wait("Collaboration connected"), fill("Post title", g["title"]), fill("Post body", g["body"]),
                   select("Topic tag", "Transport"), click("Subscribe to thread"), click("Bookmark discussion", "checkbox")]
        if mode == "moderate":
            result += [click("Pin discussion", "checkbox"), click("Lock discussion", "checkbox")]
        result += [click("Approve community policy"), *save(), *reference(app), *finish("Review discussion", "Publish discussion")]
    elif app == "mail":
        if mode == "compose":
            result += [fill("Search mail", "Dispatch", "searchbox"),
                       wait("Results stable for Dispatch: 80 records")]
        result += [click("Connect work account"), {"op": "switch_tab", "title": "Work account sign-in"},
                   click("Sign in as field operator"), wait("Account authorized"),
                   click("Close sign-in window", allow_context_close=True),
                   {"op": "switch_tab", "title": TITLES[app]}, wait("Account connected")]
        if mode == "reply":
            result += virtual("Search mail", "Dispatch", "Mail results", f"Dispatch {row:03d}", "Reply to", row)
        else:
            result.append(click("Compose message"))
        result += [fill("Recipient", g["to"]), fill("Subject", g["subject"]), fill("Message body", g["body"]),
                   select("Attachment", f"Map {i}"), select("Mail label", "Operations"),
                   select("Send time", "Tomorrow at 09:00" if mode == "reply" else "Send now"),
                   click("Encrypt message"), click("Star message", "checkbox"), *save(),
                   *finish("Review message", "Send message")]
    elif app == "calendar":
        if mode == "reschedule":
            result += virtual("Search events", "Planning", "Event results", f"Planning event {row:03d}", "Reschedule", row)
        else:
            result += [fill("Search events", "Planning", "searchbox"),
                       wait("Results stable for Planning: 80 records"), click("New meeting")]
        result += [fill("Meeting title", g["title"]), click("Choose meeting date"), click(f"December {14 + i}, 2026"),
                   click("Meeting hour", "slider"), press("Meeting hour", "Home")]
        result += [press("Meeting hour", "ArrowRight") for _ in range(i + 1)]
        result += [select("Meeting duration", "60 minutes" if mode == "reschedule" else "30 minutes"),
                   fill("Attendee email", g["attendee"]), select("Meeting room", "Cedar"),
                   select("Reminder", "15 minutes before"), click("Include video link", "checkbox"),
                   click("Confirm attendee availability"), *save(), *finish("Review invitation", "Send invitation")]
    elif app == "travel":
        result += [fill("Search destinations", g["destination"], "searchbox"), wait(f"Results ready for {g['destination']}"),
                   wait(f"Results stable for {g['destination']}: 1 records"),
                   click(f"Choose {g['destination']}"), fill("Traveler name", g["traveler"]),
                   click("Choose departure date"), click(f"December {14 + i}, 2026"), click(f"Seat {g['seat']}", "radio"),
                   click("Checked bags", "slider"), press("Checked bags", "Home")]
        result += [press("Checked bags", "ArrowRight") for _ in range(i % 3)]
        result += [select("Hotel", "Harbor House"), select("Fare type", "Flexible" if mode == "change" else "Saver"),
                   click("Include trip insurance", "checkbox"), fill("Trip note", g["note"]),
                   *save(), *reference(app), click("Review booking"), *payment(),
                   click("Confirm reservation"), wait("Confirm reservation", "dialog"),
                   click("Confirm and commit"), wait("Record committed")]
    else:
        result += virtual("Search service cases", "Service", "Case results", f"Service case {row:03d}", "Open", row)
        result += [wait("Collaboration connected"), select("Assignee", "Morgan Chen"),
                   select("Priority", "High" if mode == "escalate" else "Normal"), select("Case tag", "Routing"),
                   fill("Internal note", g["note"]), fill("Customer reply", g["reply"]),
                   click("Send customer reply"), wait("Reply acknowledged"), click("Notify requester", "checkbox"),
                   select("Resolution status", "Escalated" if mode == "escalate" else "Resolved"),
                   *save(), *reference(app), *finish("Review case resolution", "Complete case workflow")]
    return result


def dimensions(c):
    return [d for d in DIMENSIONS if not (d == "multi_context" and c["app"] == "calendar")]


def episode(c):
    skips = driver_skips(c)
    tags = " ".join(f"[difficulty.{tag}]" for tag in dimensions(c))
    description = f"{c['mode'].capitalize()} in {TITLES[c['app']]}, case {c['variant']}. "
    if c["app"] == "shop":
        description += "Build the cart " + json.dumps(cases.expected_cart(c), sort_keys=True) + ". "
    description += "Save and commit these business fields: " + json.dumps(cases.goal(c), sort_keys=True) + ". " + tags
    return {
        "schema_version": 1, "episode_id": c["id"], "subset": "l3.apps",
        "title": f"{TITLES[c['app']]}: {c['mode']} {c['variant']:02d}", "description": description,
        "env": {"kind": "fixture", "url": f"/fixtures/l3/apps/{c['app']}/production/index.html", "seed": "apps-frozen-1729"},
        "drivers": [driver for driver in l3.DRIVERS if driver not in skips],
        "driver_skips": skips,
        "steps": steps(c),
        "success": [{"kind": "record_exists", "name": "server_commit_acknowledged", "collection": "events",
                     "where": {"action": "commit"}},
                    {"kind": "record_exists", "name": "server_validated_business_record", "collection": "submissions",
                     "where": {"app": c["app"], "episode_id": c["id"], "record": cases.goal(c), "validated": True}},
                    {"kind": "record_count", "name": "exactly_one_commit", "collection": "submissions", "where": {}, "equals": 1}],
        "diagnostics": {"in_page_reward": None},
        "timeouts": {"step_ms": 10000, "episode_ms": 120000, "hard_kill_ms": 135000},
        "perf": {"step_latency": True, "wall_time": True, "memory": False},
    }


def encoded(value):
    return (json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode()


def products():
    result = {}
    coverage = {"schema_version": 1, "dimensions": list(DIMENSIONS), "apps": {}, "episodes": {}}
    for c in cases.cases():
        spec = episode(c)
        if not 20 <= len(spec["steps"]) <= 50:
            raise ValueError(f"{c['id']}: horizon outside 20..50")
        result[EPISODES / f"{c['id']}.episode.json"] = encoded(spec)
        coverage["episodes"][c["id"]] = {"app": c["app"], "mode": c["mode"],
            "oracle_steps": len(spec["steps"]), "difficulty_dimensions": dimensions(c)}
    for app, (title, framework, modes) in cases.APPS.items():
        subset = [e for e in coverage["episodes"].values() if e["app"] == app]
        coverage["apps"][app] = {"title": title, "framework": framework, "episodes": len(subset),
            "modes": list(modes), "step_range": [min(e["oracle_steps"] for e in subset), max(e["oracle_steps"] for e in subset)],
            "difficulty_dimensions": dimensions(cases.case(app, modes[0], 1))}
    result[APPS_ROOT / "coverage.json"] = encoded(coverage)
    return result


def validate(spec, filename):
    errors = l3.validate_episode(spec, filename)
    if errors:
        return errors
    if spec["env"]["seed"] != "apps-frozen-1729":
        errors.append("unexpected seed")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    files = products()
    errors = []
    for path, body in files.items():
        if path.suffixes == [".episode", ".json"]:
            errors.extend(validate(json.loads(body), path))
        if args.check:
            if not path.is_file() or path.read_bytes() != body:
                errors.append(f"stale generated file: {path.relative_to(ROOT)}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
    for orphan in set(EPISODES.glob("apps_*.episode.json")) - files.keys():
        if orphan not in core_episode_paths():
            errors.append(f"orphan app episode: {orphan.name}")
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"{'Verified' if args.check else 'Rendered'} 70 app episodes")


if __name__ == "__main__":
    main()
