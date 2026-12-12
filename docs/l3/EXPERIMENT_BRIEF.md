# L3 experimental design

## Layer contract (issue #21)
- L3 = frozen interactive environments. Object measured: **the engine**. Unit: **episode** (binary).
  Determinism: high. Formally scored. No LLM anywhere in L3.
- L1+L2 must stay byte-identical: the 1,928 task set, their denominators and their reports must not change.
- `bench_version` bumps to `0.5.0-exp` on this branch.

## Subsets
| subset_id | content | notes |
|:---|:---|:---|
| `l3.real_replay` | frozen real-site workflows | ship **recipes + checksums**, not third-party content: replay archives live under gitignored `build_artifacts/l3_archives/`, rebuilt by a pinned recipe; the run manifest records each archive sha256; a task whose archive is absent is `infra`, never pass/fail. Live-only tier is not scored. |
| `l3.miniwob` | MiniWoB++ (Farama, MIT) vendored into `fixtures/l3/miniwob/` | seed frozen per task id; drag/pixel-only envs excluded with written skip reasons |
| `l3.webshop` | WebShop (Princeton, MIT) — small frozen product index served by the harness | long-horizon: search → filter → pick options → buy |
| `l3.apps` | self-built frozen SPAs (production builds committed, sources too), shaped after recent open env suites like WebHarbor | must cover: long horizon (20–50 steps, state carried across steps); deep framework DOM / shadow DOM / virtualized lists; fetch/XHR, SSE, WebSocket, slow endpoints, races; multi-tab, popups, cross-origin iframes / OOPIF; occlusion, scrolling, hit-testing, coordinate clicks |

## Driving policy: deterministic oracle over real agent tool chains
Each episode has a solver (a deterministic script, no LLM). On every step the solver:
1. **observes** through the agent-facing observation surface of the driver path under test;
2. **locates** the target by role + accessible name (+ optional text / ordinal) in that observation — never a hard-coded CSS selector;
3. **acts** through that same path (ref click / fill / select / key / scroll / tab switch).
Driver paths (only these four for L3):
| driver | observation | action |
|:---|:---|:---|
| `cdp_use` (browser-use) | browser-use style DOM serializer (interactive elements + AX names, as browser-use builds it over cdp-use) | CDP input via cdp-use |
| `agent_browser` | `agent-browser snapshot` refs | `agent-browser click/fill @ref` |
| `chrome_devtools_mcp` | MCP `take_snapshot` (a11y uids) | MCP `click/fill` by uid |
| `playwright` | `ariaSnapshot()` / `getByRole` | Playwright locator actions |
The solver logic is written once (a small step DSL in the episode spec, e.g. `{"op":"click","target":{"role":"button","name":"Add to cart"}}`) and interpreted per driver by the existing adapter layer (extend the adapter protocol in `PROTOCOL.md`, do not fork it).

## Grading
- Score = **server-side state** only (orders placed, form submissions, session state recorded by the fixture server, or replay-tier step assertions). In-page rewards (e.g. MiniWoB's JS reward) are recorded as diagnostics; disagreement ⇒ `grader_divergence` diagnostic.
- k=3 per (engine, driver, episode). Report pass rate and pass^3.
- Agent-view perf columns, **not scored**: per-step latency, episode wall time, memory curve (reuse `runner/resources.py` A/B protocol where possible), crash rate.
- Status vocabulary unchanged (`pass/fail/unsupported/timeout/crash/infra`) + `failure.class/origin`.

## Chrome gate
`chrome_gate: required` for every L3 subset: Chrome must pass every L3 episode 3/3 on every bound driver. Any Chrome miss ⇒ the episode is a task defect: fix it or drop it with a written skip reason (same mechanism as `scenarios --check`). No Chrome waivers. Replay-tier episodes must additionally be identical across 3 Chrome replays.

## Engines

Chrome is the reference. The candidate engines are Moli, Lightpanda, Obscura
and Kitesurf. See the [five-engine guide](ENGINES.md) for the measured pins and
the [results](RESULTS.md) for L3-a and L3-b coverage.
