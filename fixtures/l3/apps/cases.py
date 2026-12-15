"""Frozen, original data and server-owned goals for the seven L3 apps.

Neither a browser payload nor an in-page reward supplies a grading expectation.
The episode generator imports the same case identifiers, not the grader result.
"""
from __future__ import annotations

import copy

FROZEN_NOW = "2026-12-10T12:00:00.000Z"
APPS = {
    "shop": ("Trail Supply", "react", ("purchase", "revise")),
    "inventory": ("Stockroom", "vue", ("restock", "markdown")),
    "forum": ("Civic Square", "react", ("publish", "moderate")),
    "mail": ("Postbox", "vue", ("compose", "reply")),
    "calendar": ("Teamweek", "react", ("meeting", "reschedule")),
    "travel": ("Wayfinder", "vue", ("reserve", "change")),
    "helpdesk": ("Service Desk", "react", ("resolve", "escalate")),
}
PRODUCTS = [
    {"id": f"p{i + 1}", "name": name, "price": 2400 + i * 700}
    for i, name in enumerate(("Trail pack", "Camp lantern", "Field flask", "Rain shell", "Walking poles", "Repair kit"))
]
DESTINATIONS = ("Portland", "Denver", "Boston", "Austin", "Seattle")


def cases() -> list[dict]:
    return [case(app, mode, i) for app, (_, _, modes) in APPS.items()
            for mode in modes for i in range(1, 6)]


def case(app: str, mode: str, variant: int) -> dict:
    if app not in APPS or mode not in APPS[app][2] or variant not in range(1, 6):
        raise ValueError("unknown frozen app case")
    return {"id": f"apps_{app}_{mode}_{variant:02d}", "app": app,
            "mode": mode, "variant": variant, "row": 32 + variant * 5}


def find_case(episode_id: str) -> dict:
    for item in cases():
        if item["id"] == episode_id:
            return item
    raise ValueError("unknown episode")


def records(app: str) -> list[dict]:
    if app == "shop":
        return copy.deepcopy(PRODUCTS)
    if app == "travel":
        return [{"id": f"route-{i + 1}", "name": city,
                 "price": 15000 + i * 1700} for i, city in enumerate(DESTINATIONS)]
    prefixes = {"inventory": "Field kit", "forum": "Transit proposal",
                "mail": "Dispatch", "calendar": "Planning event", "helpdesk": "Service case"}
    primary = [{"id": f"r{i}", "name": f"{prefixes[app]} {i:03d}",
             "stock": 20 + i, "price": 2000 + i * 10,
             "subject": f"Route update {i:03d}", "body": f"Review the frozen route plan for zone {i:03d}."}
            for i in range(80)]
    # Broad and narrow searches must produce observably different lists while
    # keeping the primary 80-row queue deep enough to require virtualization.
    return primary + [{**primary[i], "id": f"other-{i}", "name": f"Archived record {i:03d}"}
                      for i in range(20)]


def search_query(c: dict) -> str:
    return {"shop": PRODUCTS[c["variant"] - 1]["name"],
            "travel": DESTINATIONS[c["variant"] - 1],
            "inventory": "Field", "forum": "Transit", "mail": "Dispatch",
            "calendar": "Planning", "helpdesk": "Service"}[c["app"]]


def goal(c: dict) -> dict:
    """Return exact terminal business fields; never sent by the bootstrap API."""
    i, mode, row = c["variant"], c["mode"], c["row"]
    goals = {
        "shop": {"customer": f"Alex Field {i}", "address": f"{10 + i} Cedar Way",
                 "city": "Portland", "delivery": "express" if mode == "revise" else "standard",
                 "coupon": "FIELD10", "gift_note": f"Survey kit {i}"},
        "inventory": {"id": f"r{row}", "stock": 20 + row + (15 if mode == "restock" else 0),
                      "price": 2000 + row * 10 - (200 if mode == "markdown" else 0),
                      "category": "expedition", "reason": f"Cycle count {i}", "published": True},
        "forum": {"id": f"r{row}", "title": f"Zone {i} accessibility plan",
                  "body": f"Add a sheltered stop in zone {i}.", "tag": "transport",
                  "subscribed": True, "bookmarked": True,
                  "pinned": mode == "moderate", "locked": mode == "moderate", "approved": True},
        "mail": {"id": f"r{row}" if mode == "reply" else "new",
                 "to": f"route{i}@example.test", "subject": f"Zone {i} dispatch",
                 "body": f"The zone {i} survey is ready.", "attachment": f"map-{i}.pdf",
                 "label": "operations", "encrypted": True, "starred": True,
                 "delivery": "scheduled" if mode == "reply" else "now"},
        "calendar": {"id": f"r{row}" if mode == "reschedule" else "new",
                     "title": f"Zone {i} planning", "date": f"2026-12-{14 + i:02d}",
                     "hour": 9 + i, "duration": 60 if mode == "reschedule" else 30,
                     "attendee": f"planner{i}@example.test", "room": "cedar",
                     "reminder": "15", "video": True, "confirmed": True},
        "travel": {"destination": DESTINATIONS[i - 1], "date": f"2026-12-{14 + i:02d}",
                   "traveler": f"Alex Field {i}", "seat": "12A" if mode == "reserve" else "14C",
                   "bags": i % 3, "hotel": "harbor", "fare": "flex" if mode == "change" else "saver",
                   "insurance": True, "note": f"Survey visit {i}"},
        "helpdesk": {"id": f"r{row}", "assignee": "morgan", "priority": "high" if mode == "escalate" else "normal",
                     "tag": "routing", "note": f"Reviewed zone {i} logs.",
                     "reply": f"Zone {i} service is restored.", "notify": True,
                     "status": "escalated" if mode == "escalate" else "resolved"},
    }
    return goals[c["app"]]


def initial(c: dict) -> dict:
    return {"case": c, "revision": 0, "draft": {}, "cart": {}, "outcome": None,
            "reference": False, "authorized": False, "paid_cents": None,
            "channels": [], "messages": [], "searches": [], "search_race": None,
            "history": [], "pointer_hits": []}


def public(state: dict) -> dict:
    return {key: copy.deepcopy(value) for key, value in state.items() if key != "history"}


def amount(state: dict) -> int:
    if state["case"]["app"] == "shop":
        total = sum(PRODUCTS[int(key[1:]) - 1]["price"] * item["quantity"]
                    for key, item in state["cart"].items())
        return total * 9 // 10 if state["draft"].get("coupon") == "FIELD10" else total
    i = state["case"]["variant"]
    return 15000 + (i - 1) * 1700 + int(state["draft"].get("bags", 0)) * 2500


def expected_cart(c: dict) -> dict:
    result = {f"p{c['variant']}": {"quantity": 3 if c["mode"] == "revise" else 2,
                                   "color": "moss" if c["variant"] % 2 else "slate"}}
    if c["mode"] == "purchase":
        result["p6"] = {"quantity": 1, "color": "moss"}
    return result


def grade(state: dict) -> dict:
    c = state["case"]
    app = c["app"]
    outcome = state["outcome"] or {}
    checks = {"committed_record": outcome.get("record") == goal(c),
              "live_sse": "sse" in state["channels"]}
    race = state["search_race"] or {}
    checks["stale_search"] = (race.get("query") == search_query(c)
                              and race.get("broad_count", 0) > race.get("narrow_count", 0) > 0)
    if app in {"shop", "travel"}:
        checks["payment"] = state["paid_cents"] == amount(state) and "widget" in state["channels"]
    if app == "shop":
        checks["cart"] = outcome.get("cart") == expected_cart(c)
        checks["charged_total"] = outcome.get("amount_cents") == amount(state)
    if app in {"inventory", "forum", "travel", "helpdesk"}:
        checks["reference_tab"] = state["reference"]
    if app == "mail":
        checks["oauth_popup"] = state["authorized"]
    if app in {"forum", "helpdesk"}:
        checks["websocket"] = "ws" in state["channels"]
    if app == "helpdesk":
        checks["chat_ack"] = goal(c)["reply"] in state["messages"]
    if app in {"calendar", "travel"}:
        control, value = ("Meeting hour", 13) if app == "calendar" else ("Checked bags", 1)
        checks["coordinate_hit"] = {"control": control, "value": value} in state["pointer_hits"]
    return {"ok": all(checks.values()), "checks": [
        {"name": key, "status": "pass" if value else "fail"} for key, value in checks.items()],
        "state": public(state)}
