"""Self-hosted WebShop state machine, installed through the core mount registry.

Standalone development: python3 -m fixtures.l3.webshop.server --port 8000
"""
from __future__ import annotations

import argparse
import copy
import html
import hashlib
import http.server
import json
import re
import threading
import urllib.parse
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

from fixtures.l3.webshop.catalog import PAGE_SIZE, ROOT, Catalog, choice_name, result_name
from fixtures.l3.webshop.reward import calculate
from fixtures.l3.webshop.goals import build_goals, feature_match


PREFIX = "/fixtures/l3/webshop"
ENTRY_PATH = "/fixtures/l3/webshop/index.html"
MAX_BODY = 16_384
TABS = ("Description", "Features", "Reviews")
SESSION_PATTERN = re.compile(r"[A-Za-z0-9_.:-]{1,256}")


@dataclass
class Episode:
    episode_id: str
    seed: str
    view: str = "search"
    query: str = ""
    page: int = 1
    asin: str | None = None
    tab: str | None = None
    selections: dict[str, dict[str, str]] = field(default_factory=dict)
    events: list[dict] = field(default_factory=list)
    orders: list[dict] = field(default_factory=list)
    category: str = ""
    ceiling: int | None = None
    features: dict[str, bool] = field(default_factory=dict)
    availability: dict[str, dict] = field(default_factory=dict)
    comparisons: dict[str, dict] = field(default_factory=dict)
    cart: dict | None = None


class RequestError(ValueError):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


class WebShop:
    def __init__(self, catalog: Catalog | None = None, goals: dict | None = None) -> None:
        self.catalog = catalog or Catalog()
        if goals is None:
            goals = build_goals(self.catalog)
            selection = json.loads((ROOT / "data/selection.json").read_bytes())
            hashes = {key: hashlib.sha256((json.dumps(goal, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()).hexdigest()
                      for key, goal in goals.items()}
            if hashes != {key: value["goal_sha256"] for key, value in selection["episodes"].items()}:
                raise ValueError("WebShop goal recipe differs from selection manifest")
        self.goals = copy.deepcopy(goals)
        for episode_id, goal in self.goals.items():
            product = self.catalog.products.get(goal["asin"])
            if (not re.fullmatch(r"[a-z][a-z0-9_]{0,95}", episode_id) or product is None
                    or not goal["attributes"] or any(a not in product["attributes"] for a in goal["attributes"])
                    or not goal["options"] or any(v not in product["options"].get(k, []) for k, v in goal["options"].items())
                    or type(goal["price_upper_cents"]) is not int or goal["price_upper_cents"] < product["price_cents"]
                    or len(set(goal["candidates"])) != 3 or goal["asin"] not in goal["candidates"]
                    or any(a not in self.catalog.products for a in goal["candidates"])
                    or not goal["instruction"].strip() or not goal["seed"].strip()):
                raise ValueError(f"invalid WebShop goal: {episode_id}")
        self.episodes: dict[str, Episode] = {}
        self.lock = threading.RLock()

    def owns(self, episode_id: str) -> bool:
        return episode_id in self.goals

    def begin(self, session: str, episode_id: str, seed: str) -> None:
        with self.lock:
            if not isinstance(session, str) or not SESSION_PATTERN.fullmatch(session):
                raise RequestError("invalid session")
            if episode_id not in self.goals:
                raise RequestError("unknown episode", 404)
            if seed != self.goals[episode_id]["seed"]:
                raise RequestError("seed mismatch")
            if session in self.episodes:
                raise RequestError("session already exists", 409)
            self.episodes[session] = Episode(episode_id, seed)

    def state(self, session: str) -> dict | None:
        with self.lock:
            state = self.episodes.get(session)
            if state is None:
                return None
            return copy.deepcopy({"episode_id": state.episode_id, "seed": state.seed,
                                  "events": state.events, "orders": state.orders,
                                  "submissions": list(state.comparisons.values())})

    def grade(self, session: str, episode_id: str) -> dict:
        state = self.state(session)
        if state is None or state["episode_id"] != episode_id:
            raise RequestError("unknown episode/session pair", 404)
        order = state["orders"][0] if state["orders"] else None
        reward = order["reward"] if order else 0.0
        return {"ok": order is not None and reward == 1.0, "reward": reward,
                "success": order is not None and reward == 1.0,
                "episode_id": episode_id, "order": order, "state": state}

    def _episode(self, session: str) -> Episode:
        if session not in self.episodes:
            raise RequestError("unknown session; start an episode first", 404)
        return self.episodes[session]

    def _results(self, state: Episode) -> list[str]:
        return [asin for asin in self.catalog.search(state.query)
                if (not state.category or self.catalog.products[asin]["category"] == state.category)
                and (state.ceiling is None or self.catalog.products[asin]["price_cents"] <= state.ceiling)]

    def _page(self, state: Episode) -> list[str]:
        return self._results(state)[(state.page - 1) * PAGE_SIZE:state.page * PAGE_SIZE]

    def action(self, session: str, payload: dict) -> None:
        fields = {"search": {"action", "query"}, "next": {"action"}, "previous": {"action"},
                  "open": {"action", "asin"}, "option": {"action", "option", "value"},
                  "tab": {"action", "tab"}, "back": {"action"}, "home": {"action"}, "buy": {"action"},
                  "category": {"action", "category"}, "ceiling": {"action", "ceiling"},
                  "assess": {"action", "matches"}, "check": {"action"}, "compare": {"action"},
                  "review": {"action"}, "choose": {"action", "asin"}}
        action = payload.get("action")
        if not isinstance(action, str) or action not in fields or set(payload) != fields[action] or any(not isinstance(v, str) for v in payload.values()):
            raise RequestError("invalid action fields")
        with self.lock:
            state = self._episode(session)
            goal = self.goals[state.episode_id]
            if state.orders:
                raise RequestError("episode is terminal", 409)
            if action == "search" and state.view == "search":
                query = " ".join(payload["query"].split())
                if not query or len(query) > 200:
                    raise RequestError("search query must contain 1..200 characters")
                state.query, state.page, state.view, state.asin = query, 1, "results", None
            elif action in {"category", "ceiling"} and state.view == "results" and not state.comparisons:
                if action == "category":
                    if payload["category"] not in {p["category"] for p in self.catalog.products.values()}:
                        raise RequestError("unknown category")
                    state.category = payload["category"]
                else:
                    if not re.fullmatch(r"[0-9]{1,8}", payload["ceiling"]):
                        raise RequestError("invalid price ceiling in cents")
                    state.ceiling = int(payload["ceiling"])
                state.page = 1
            elif action in {"next", "previous"} and state.view == "results":
                page = state.page + (1 if action == "next" else -1)
                if not 1 <= page <= max(1, (len(self._results(state)) + PAGE_SIZE - 1) // PAGE_SIZE):
                    raise RequestError("page out of range", 409)
                state.page = page
            elif action == "open" and state.view == "results" and payload["asin"] in self._page(state):
                state.asin, state.view = payload["asin"], "item"
                state.selections.setdefault(state.asin, {})
            elif action == "option" and state.view == "item":
                product = self.catalog.products[state.asin]
                if payload["value"] not in product["options"].get(payload["option"], []):
                    raise RequestError("unknown option value")
                state.selections[state.asin][payload["option"]] = payload["value"]
                state.availability.pop(state.asin, None)
            elif action == "tab" and state.view == "item" and payload["tab"] in TABS:
                state.view, state.tab = "tab", payload["tab"]
            elif action == "back" and state.view in {"item", "tab"}:
                state.view = "item" if state.view == "tab" else "results"
            elif action == "home":
                state.view = "search"
            elif action == "assess" and state.view == "tab" and state.tab == "Features":
                matches = feature_match(self.catalog.products[state.asin], self.catalog.products[goal["asin"]], goal)
                if payload["matches"] != str(matches).lower():
                    raise RequestError("feature assessment contradicts item details", 409)
                state.features[state.asin] = matches
                state.view = "item"
                state.availability.pop(state.asin, None)
            elif action == "check" and state.view == "item":
                product = self.catalog.products[state.asin]
                options = copy.deepcopy(state.selections[state.asin])
                if state.asin not in state.features or set(options) != set(product["options"]):
                    raise RequestError("record features and choose every option before checking availability", 409)
                score = calculate(product, self.catalog.products[goal["asin"]], goal, options)
                state.availability[state.asin] = {"options": options, "in_stock": state.asin not in goal["out_of_stock"],
                                                 "features_match": state.features[state.asin], **score}
            elif action == "compare" and state.view == "item" and state.asin in state.availability:
                if state.category != goal["category"] or state.ceiling != goal["price_upper_cents"]:
                    raise RequestError("apply the requested filters before recording comparisons", 409)
                record = state.availability[state.asin]
                state.comparisons[state.asin] = {"asin": state.asin, "page": state.page,
                                                "eligible": record["success"] and record["in_stock"], **copy.deepcopy(record)}
                state.view = "results"
            elif action == "review" and state.view == "results":
                if (set(state.comparisons) != set(goal["candidates"])
                        or len({r["page"] for r in state.comparisons.values()}) < 2):
                    raise RequestError("compare all three requested candidates across result pages", 409)
                state.view = "comparison"
            elif action == "choose" and state.view == "comparison":
                record = state.comparisons.get(payload["asin"])
                if not record or not record["eligible"]:
                    raise RequestError("selected comparison candidate is ineligible", 409)
                state.cart = copy.deepcopy(record)
                state.asin, state.view = record["asin"], "checkout"
            elif action == "buy" and state.view == "checkout" and state.cart is not None:
                product = self.catalog.products[state.asin]
                options = copy.deepcopy(state.cart["options"])
                score = calculate(product, self.catalog.products[goal["asin"]], goal, options)
                state.orders.append({"order_id": "webshop-order-001", "asin": state.asin, "options": options,
                                     "price_cents": product["price_cents"], "quantity": 1, "sequence": 1,
                                     "comparison_complete": True, "in_stock": state.cart["in_stock"], **score})
                state.view = "done"
            else:
                raise RequestError("invalid page transition", 409)
            state.events.append({**copy.deepcopy(payload), "sequence": len(state.events) + 1})

    @staticmethod
    def _url(path: str, **query: str) -> str:
        return PREFIX + path + ("?" + urllib.parse.urlencode(query) if query else "")

    def _form(self, session: str, action: str, label: str, *, style: str = "btn-primary", **values: str) -> str:
        fields = {"action": action, **values}
        hidden = "".join(f'<input type="hidden" name="{html.escape(k, quote=True)}" value="{html.escape(v, quote=True)}">' for k, v in fields.items())
        return (f'<form method="post" action="{html.escape(self._url("/action", session=session), quote=True)}">{hidden}'
                f'<button class="btn {style}" type="submit">{html.escape(label)}</button></form>')

    def render(self, session: str) -> bytes:
        with self.lock:
            state = self._episode(session)
            content = '<div id="logo"><h1>WebShop</h1></div>'
            content += ('<section id="instruction-text" aria-label="Shopping instruction"><h2>Instruction</h2><p>'
                        + html.escape(self.goals[state.episode_id]["instruction"]) + '</p></section>')
            if state.events:
                content += f'<p role="status" aria-label="Server acknowledged action {len(state.events)}">Action {len(state.events)} acknowledged.</p>'
            if state.view == "search":
                content += (f'<form role="search" id="form-buscar" method="post" action="{html.escape(self._url("/action", session=session), quote=True)}">'
                            '<input type="hidden" name="action" value="search"><div class="input-group">'
                            '<label for="search_input">Search</label>'
                            f'<input id="search_input" class="form-control" type="text" name="query" placeholder="Search..." value="{html.escape(state.query, quote=True)}" maxlength="200" required>'
                            '<button class="btn btn-success" type="submit">Search</button></div></form>')
            elif state.view == "done":
                content += '<h2 id="thankyou">Order confirmed</h2><p>Thank you for shopping! One order placed.</p>'
                content += f'<p>Your score (min 0, max 1): {state.orders[0]["reward"]:.6f}</p>'
            elif state.view == "comparison":
                content += '<h2>Comparison sheet</h2>'
                for asin, record in state.comparisons.items():
                    product = self.catalog.products[asin]
                    content += ('<article><h3>' + html.escape(product["title"]) + '</h3><p>'
                                + html.escape(f"{asin}; features match {record['features_match']}; in stock {record['in_stock']}; "
                                              f"requested options {record['option_matches']}/{record['option_count']}; "
                                              f"within price ceiling {record['price_match']}") + '</p>')
                    content += self._form(session, "choose", f"Choose {asin}", asin=asin) + '</article>'
            elif state.view == "checkout":
                content += '<h2>Checkout</h2><p>' + html.escape(self.catalog.products[state.asin]["title"]) + '</p>'
                content += '<p>' + html.escape('; '.join(f'{k}: {v}' for k, v in state.cart["options"].items())) + '</p>'
                content += self._form(session, "buy", "Place order", style="purchase")
            else:
                content += '<nav class="row top-buffer" aria-label="Shopping navigation">'
                content += self._form(session, "home", "Back to Search", style="btn-success")
                if state.view in {"item", "tab"}:
                    content += self._form(session, "back", "< Prev")
                content += '</nav>'
                if state.view == "results":
                    results = self._results(state)
                    if not state.comparisons:
                        content += self._render_filters(session, state)
                    if state.comparisons:
                        content += self._form(session, "review", "Review comparison")
                    content += f'<h2>Page {state.page} (Total results: {len(results)})</h2><nav class="pagination" aria-label="Result pages">'
                    if state.page > 1:
                        content += self._form(session, "previous", "< Prev")
                    if state.page * PAGE_SIZE < len(results):
                        content += self._form(session, "next", "Next >")
                    content += '</nav><div class="row top-buffer">'
                    for asin in self._page(state):
                        product = self.catalog.products[asin]
                        url = self._url("/item", session=session, asin=asin)
                        content += ('<article class="list-group-item searched-product">'
                                    f'<img class="result-img" src="{PREFIX}/static/no-image-available.png" alt="Product image unavailable">'
                                    f'<div><p class="product-asin">{asin}</p><h3 class="product-title"><a class="product-link" aria-label="{html.escape(result_name(product), quote=True)}" href="{html.escape(url, quote=True)}">{html.escape(product["title"])} ({asin})</a></h3>'
                                    f'<p class="product-price">${product["price_cents"] / 100:.2f}</p></div></article>')
                    if not results:
                        content += '<p>No matching products.</p>'
                    content += '</div>'
                else:
                    content += self._render_item(session, state)
            return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
                    f'<title>WebShop - {html.escape(state.view)}</title><link rel="icon" href="data:,"><link rel="stylesheet" href="{PREFIX}/static/style.css">'
                    f'</head><body><main class="container py-5" aria-label="WebShop">{content}</main></body></html>').encode("utf-8")

    def _render_filters(self, session: str, state: Episode) -> str:
        action_url = html.escape(self._url("/action", session=session), quote=True)
        content = f'<section aria-label="Result filters"><form method="post" action="{action_url}">'
        content += '<input type="hidden" name="action" value="category"><label for="category">Category</label><select id="category" name="category">'
        for category in sorted({p["category"] for p in self.catalog.products.values()}):
            selected = ' selected' if category == state.category else ''
            content += f'<option value="{html.escape(category, quote=True)}"{selected}>{html.escape(category)}</option>'
        content += '</select><button type="submit">Apply category</button></form>'
        content += (f'<form method="post" action="{action_url}"><input type="hidden" name="action" value="ceiling">'
                    '<label for="ceiling">Maximum price in cents</label>'
                    f'<input id="ceiling" name="ceiling" type="text" inputmode="numeric" value="{state.ceiling if state.ceiling is not None else ""}">'
                    '<button type="submit">Apply price ceiling</button></form></section>')
        return content

    def _render_item(self, session: str, state: Episode) -> str:
        product = self.catalog.products[state.asin]
        if state.view == "tab":
            content = f'<h2>{state.tab}</h2><p>{html.escape(product["title"])}</p><div class="card card-body product-info">'
            if state.tab == "Description":
                content += '<p>' + html.escape(product["description"] or "No description available.") + '</p>'
            elif state.tab == "Features":
                content += '<ul>' + ''.join('<li>' + html.escape(f) + '</li>' for f in product["features"]) + '</ul>'
                content += '<h3>Attributes</h3><ul>' + ''.join('<li>' + html.escape(a) + '</li>' for a in product["attributes"]) + '</ul>'
                content += self._form(session, "assess", "Record matching features", matches="true")
                content += self._form(session, "assess", "Record missing features", matches="false")
            else:
                content += '<p>No reviews available.</p>'
            return content + '</div>'
        selected = state.selections[state.asin]
        content = ('<div class="row item-layout"><div class="col-md-4">'
                   f'<img id="product-image" class="item-page-img" src="{PREFIX}/static/no-image-available.png" alt="Product image unavailable">')
        for dimension_index, (name, values) in enumerate(sorted(product["options"].items())):
            content += f'<fieldset class="radio-toolbar"><legend>{html.escape(name)}</legend>'
            for value_index, value in enumerate(values):
                content += (f'<form method="post" action="{html.escape(self._url("/action", session=session), quote=True)}">'
                            '<input type="hidden" name="action" value="option">'
                            f'<input type="hidden" name="option" value="{html.escape(name, quote=True)}">'
                            f'<button type="submit" class="option-button" name="value" value="{html.escape(value, quote=True)}" '
                            f'aria-label="{choice_name(dimension_index, value_index)}" aria-pressed="{str(selected.get(name) == value).lower()}">{choice_name(dimension_index, value_index)}</button>'
                            f'<span>{html.escape(value)}</span></form>')
            content += '</fieldset>'
        content += ('</div><div class="col-md-6">'
                    f'<h2>{html.escape(product["title"])}</h2><p>Price: ${product["price_cents"] / 100:.2f}</p><p>Rating: N.A.</p>'
                    '<div class="row top-buffer item-tabs">')
        for tab in TABS:
            content += self._form(session, "tab", tab, tab=tab)
        content += '</div><p>Selected options: ' + html.escape('; '.join(f'{k}: {v}' for k, v in selected.items()) or 'none') + '</p></div>'
        content += '<div class="col-sm-2">' + self._form(session, "check", "Check availability")
        if state.asin in state.availability:
            checked = state.availability[state.asin]
            content += '<h3>Availability checked</h3><p>' + ('In stock' if checked["in_stock"] else 'Requested configuration out of stock') + '</p>'
            content += self._form(session, "compare", "Add to comparison")
        return content + '</div></div>'


def _json(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False).encode("utf-8")


def handle_request(http, parsed, app, *, allow_reset=False):
    if parsed.path != ENTRY_PATH and parsed.path != PREFIX and not parsed.path.startswith(PREFIX + "/"):
        return False
    raw = b""
    headers = {}
    try:
        query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True, max_num_fields=8)
        if any(len(v) != 1 for v in query.values()):
            raise RequestError("duplicate query field")
        session = query.get("session", [""])[0]
        payload = {}
        if http.command == "POST":
            try:
                length = int(http.headers.get("Content-Length", "0"))
            except ValueError:
                raise RequestError("invalid content length") from None
            if not 0 < length <= MAX_BODY or http.headers.get("Transfer-Encoding"):
                raise RequestError("invalid request body length", 413)
            raw = http.rfile.read(length)
            content_type = http.headers.get_content_type()
            if content_type == "application/json":
                payload = json.loads(raw)
            elif content_type == "application/x-www-form-urlencoded":
                values = urllib.parse.parse_qs(raw.decode("utf-8"), keep_blank_values=True, max_num_fields=8)
                if any(len(v) != 1 for v in values.values()):
                    raise RequestError("duplicate form field")
                payload = {k: v[0] for k, v in values.items()}
            else:
                raise RequestError("unsupported content type", 415)
            if not isinstance(payload, dict):
                raise RequestError("expected an object")
        status, headers, body = route_request(http, parsed.path, session, query, payload, app, allow_reset=allow_reset)
    except RequestError as exc:
        status, body = exc.status, _json({"error": str(exc)})
    except (ValueError, UnicodeDecodeError):
        status, body = 400, _json({"error": "malformed request"})
    if hasattr(http, "_traffic_begin"):
        http._traffic_begin(http.path, raw)
    http.send_response(status)
    http.send_header("Content-Type", headers.pop("Content-Type", "application/json; charset=utf-8"))
    http.send_header("Content-Length", str(len(body)))
    http.send_header("Cache-Control", "no-store")
    http.send_header("Content-Security-Policy", "default-src 'none'; img-src 'self' data:; style-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
    http.send_header("X-Content-Type-Options", "nosniff")
    http.send_header("X-Frame-Options", "DENY")
    for name, value in headers.items():
        http.send_header(name, value)
    if hasattr(http, "_finish_response"):
        http._finish_response(body)
    else:
        http.end_headers()
        http.wfile.write(body)
    return True


def route_request(http, path, session, query, payload, app, *, allow_reset=False):
    if http.command == "POST" and path == PREFIX + "/api/reset":
        if not allow_reset:
            raise RequestError("sessions must be created by the harness", 403)
        if set(payload) != {"session", "episode_id", "seed"} or any(not isinstance(v, str) for v in payload.values()):
            raise RequestError("invalid reset fields")
        app.begin(payload["session"], payload["episode_id"], payload["seed"])
        return 200, {}, _json({"ok": True, "url": app._url("/", session=payload["session"])})
    if http.command == "POST" and path == PREFIX + "/api/grade":
        if set(payload) != {"session", "episode_id"} or any(not isinstance(v, str) for v in payload.values()):
            raise RequestError("invalid grade fields")
        return 200, {}, _json(app.grade(payload["session"], payload["episode_id"]))
    if http.command == "GET" and path.startswith(PREFIX + "/static/"):
        name = path.removeprefix(PREFIX + "/static/")
        types = {"style.css": "text/css; charset=utf-8", "no-image-available.png": "image/png"}
        if name in types:
            return 200, {"Content-Type": types[name]}, (ROOT / "static" / name).read_bytes()
    if http.command == "GET" and path in {PREFIX, PREFIX + "/", ENTRY_PATH}:
        state = app.state(session)
        if state is not None and "seed" in query and query["seed"][0] != state["seed"]:
            raise RequestError("seed mismatch")
        return 200, {"Content-Type": "text/html; charset=utf-8"}, app.render(session)
    if http.command == "GET" and path == PREFIX + "/item":
        app.action(session, {"action": "open", "asin": query.get("asin", [""])[0]})
    elif http.command == "POST" and path == PREFIX + "/action":
        app.action(session, payload)
    else:
        raise RequestError("unknown WebShop endpoint", 404)
    return 303, {"Location": app._url("/", session=session)}, b""


def make_handler(handler_class, app, *, allow_reset=False):
    """Standalone fixture development uses the same HTTP implementation."""
    class Handler(handler_class):
        def do_GET(self):
            if not handle_request(self, urllib.parse.urlsplit(self.path), app, allow_reset=allow_reset):
                super().do_GET()

        def do_POST(self):
            if not handle_request(self, urllib.parse.urlsplit(self.path), app, allow_reset=allow_reset):
                super().do_POST()
    return Handler


class LazyBackend:
    """Delay acquired-data loading until the harness begins a WebShop scope."""
    def __init__(self):
        self.app = None

    def begin(self, session, episode_id, seed):
        if self.app is None:
            self.app = WebShop()
        self.app.begin(session, episode_id, seed)

    def state(self, session):
        return self.app.state(session) if self.app else None

    def request(self, method, path, session, payload=None):
        state = self.state(session)
        if method == "GET" and path == "state" and state is not None:
            return 200, state
        return 403, {"error": "WebShop outcomes require validated server actions"}

    def discard(self, session):
        if self.app is not None:
            with self.app.lock:
                self.app.episodes.pop(session, None)

    def __getattr__(self, name):
        if self.app is None:
            raise RequestError("start a WebShop episode through the harness first", 404)
        return getattr(self.app, name)


def mount(registry):
    backend = LazyBackend()
    registry.sessions(backend)

    def handle(http, parsed):
        handle_request(http, parsed, backend)

    for method in ("GET", "POST"):
        registry.route(method, PREFIX + "/", handle, prefix=True)


@contextmanager
def running_server(app: WebShop | None = None, port: int = 0) -> Iterator[http.server.ThreadingHTTPServer]:
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_error(404, "Not found")

        def do_POST(self) -> None:
            self.send_error(404, "Not found")

        def log_message(self, fmt: str, *args: Any) -> None:
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), make_handler(Handler, app or WebShop(), allow_reset=True))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    with running_server(port=args.port) as server:
        print(f"WebShop listening at http://127.0.0.1:{server.server_port}{PREFIX}/", flush=True)
        print("Create a session with POST /fixtures/l3/webshop/api/reset; see docs/l3/webshop.md", flush=True)
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
