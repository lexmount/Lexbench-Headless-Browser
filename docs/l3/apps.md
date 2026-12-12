> Integration note: the acceptance records below are historical results from
> the apps worktree. Current qualification uses the normal runner across all
> four subsets; see STATUS.md and runs/. The retained tools/l3_apps_verify.py
> is a development wrapper only. Its --summary output is non-evidence.

# Frozen L3 apps

Seven original apps provide **70 episodes**, each with **28–42 oracle steps**
(2,372 steps total). They live in `tasks/L3/apps/*.episode.json` alongside the
six retained core episodes. All 70 apps bind **Playwright**; 60 also bind
**cdp-use**, and 10 calendar workflows bind **agent-browser**. The core episodes
have 23 bindings, including an explicit agent-browser occlusion skip and a
four-driver virtual-list episode. This gives 163
L3 apps bindings. L1/L2 retain their original 1,928
task files and denominators.

The apps take category-level inspiration from
[WebHarbor](https://github.com/aiming-lab/WebHarbor) and
[WebArena](https://github.com/web-arena-x/webarena). No upstream content,
assets, datasets, or task text are copied. Sources, production bundles, pinned
dependencies, and licenses ship together.

## Coverage

L = long horizon; D = DOM complexity; N = network/async; C = multiple contexts;
G = layout and geometry. Every checkmark has an oracle interaction.

| App | Framework | Families, five cases each | Episodes | Steps | L | D | N | C | G |
|---|---|---|---:|---|:---:|:---:|:---:|:---:|:---:|
| Trail Supply (`shop`) | React | purchase; revise | 10 | 38–42 | ✓ | ✓ | ✓ | ✓ | ✓ |
| Stockroom (`inventory`) | Vue | restock; markdown | 10 | 29 | ✓ | ✓ | ✓ | ✓ | ✓ |
| Civic Square (`forum`) | React | publish; moderate | 10 | 31–33 | ✓ | ✓ | ✓ | ✓ | ✓ |
| Postbox (`mail`) | Vue | compose; reply | 10 | 30–32 | ✓ | ✓ | ✓ | ✓ | ✓ |
| Teamweek (`calendar`) | React | meeting; reschedule | 10 | 28–34 | ✓ | ✓ | ✓ | — | ✓ |
| Wayfinder (`travel`) | Vue | reserve; change | 10 | 39–41 | ✓ | ✓ | ✓ | ✓ | ✓ |
| Service Desk (`helpdesk`) | React | resolve; escalate | 10 | 34 | ✓ | ✓ | ✓ | ✓ | ✓ |
| **Episodes** | | | **70** | **28–42** | **70** | **70** | **70** | **60** | **70** |

`fixtures/l3/apps/coverage.json` records each episode's dimensions, family and
step count. Descriptions carry matching `[difficulty.<dimension>]` tags.

- Drafts and carts persist on the server. Every oracle saves and refreshes the
  workspace, then reviews and commits a case-specific business record.
- Framework DOM includes portals/Teleport, deep panel trees, open shadow
  controls, slotted native proxies for closed components, and virtual queues
  rendering seven rows. Forty episodes scroll beyond the initial DOM.
- All episodes observe real SSE readiness and a deterministic search race. The
  broad request waits on a per-session barrier until the app acknowledges the
  case's intended narrow query. Intermediate keystrokes cannot release it.
  Virtual queues have 80 matching records and 20 archived distractors. A named
  observation verifies the narrow query and count **after** the stale response
  arrives. Removing the generation guard fails that observation. Inventory/mail
  use XHR; other apps use fetch. Saves remain delayed, and shop additions
  reconcile optimistic state with the authoritative cart.
- Forum/helpdesk use real WebSockets. Text and UTF-8 fragments, interleaved
  ping/pong, masked frames and HTTP/1.1 upgrades are supported. Channels survive
  inactivity until attempt teardown. Helpdesk waits for its server reply ACK.
- Forty episodes acknowledge reference tabs; ten use a sign-in popup. Twenty
  use a payment iframe on `localhost`, separate by site and port from the main
  `127.0.0.1` origin. Origin/source/session checks protect its handshake and the
  server computes the payment amount.
- Overlays, a sticky header, fixed status bar, nested scrollports and distant
  footers require hit testing and native scrolling. Calendar/travel sliders
  record a pointer hit (13 for Meeting hour, 1 for Checked bags) before keyboard
  adjustment. Oracles contain no absolute click coordinates. Essential status
  controls remain visible at the shared runner's smaller viewport.

## Frozen build

Runtime pins: React/React DOM 19.2.0 and Vue 3.5.47. Build pins: esbuild 0.25.12
and Playwright Core 1.61.1. The lockfile pins the graph and integrity hashes;
npm 9.2.0 is the recorded package manager. Install scripts are disabled. Apps
build on Node 20.19.2; the complete driver harness requires Node 24+.

```bash
npm ci --prefix fixtures/l3/apps --ignore-scripts
npm run build --prefix fixtures/l3/apps
npm run check-build --prefix fixtures/l3/apps
python3 tools/l3_apps_generate.py --check
```

Builds contain no timestamps, random IDs, source maps, absolute paths or runtime
CDN dependencies. Check mode rebuilds in memory and compares bytes.
`build-lock.json` records production/license hashes. Business time is frozen at
`2026-12-10T12:00:00.000Z`; Date and Math.random use seed 1729. Transport clocks,
ports, WebSocket keys and private harness tokens remain real.

The app lockfile audit reports zero vulnerabilities. The recorded npm 9.2.0
signature audit cannot verify build-only `estree-walker@2.0.2` because its key
expired on 2025-01-29; verification was not disabled. Production uses Vue's
compiler-free runtime. Licenses/notices remain under `fixtures/l3/apps/licenses/`
and in `THIRD_PARTY_NOTICES.md`.

## Core mounting and grading

Core discovers `fixtures/l3/apps/server.py` and invokes `mount(registry)`. No
store monkeypatch or special qualification driver is installed. The module
registers case transitions and only app-owned routes: `/__l3__/apps/` for APIs
and production assets, concrete `/fixtures/l3/apps/<app>/production/` entry
files, and explicit denials for app sources, packages and graders.

Core's `demo_checkout.html`/`.js`, unrelated assets and other subset routes pass
through. Ownership uses canonical decoded paths, including traversal aliases.
Bodies are read only by their owning handler. Session IDs preserve the full
core run/task/engine/attempt/seed format, up to 512 characters.

Core creates each scope before navigation. App transitions are locked and
publish complete business state and computed receipts through a Python-only
capability into `registry.store`. Pages cannot append validated receipts through
`/__l3__/{events,orders,submissions}`. Success requires a server commit ACK, the
exact validated business record, and exactly one submission. The final oracle
step observes `Record committed` after the commit response. Rewards do not score.

`on_attempt_end` releases session sockets/search barriers after the terminal
state is archived, including error/timeout results. Late requests cannot reopen
ended sessions. `on_close` closes the auxiliary listener and remaining transports.
The archived core receipt survives cleanup.

The standalone Python host is available for manual inspection:

```bash
python3 -m fixtures.l3.apps.server --port 8913
# http://127.0.0.1:8913/__l3__/apps/shop/?session=demo-shop
```

It is not a qualification runner. The standalone JavaScript solver was removed.

## Drivers and qualification

All bound drivers use core's shared DSL interpreter, real observations, native
identities/actions, and HTTP/live-transport identity checks. Playwright's pinned
accessibility snapshot includes child frames and native aria refs with frame
ownership. Agent-browser uses its snapshot and native refs. Shop payment-iframe
workflows are unbound because the terminal native snapshot can hang after
iframe removal. There is no selector-based solver or fallback. Agent-browser
reports hit/occlusion readiness as unknown. These bound
workflows explicitly dismiss onboarding and the workspace banner before
interacting with underlying controls; they do not qualify automatic
occlusion-waiting. The core occlusion episode explicitly skips this path.
Core gives each
attempt a fresh engine process and isolated storage for every engine; actual
profile and environment isolation methods are recorded in the run manifest.

Every unbound path has a precise per-workflow reason, supported by
[`apps-driver-probes.json`](apps-driver-probes.json). These diagnostic runs use
temporary bindings and are not corpus qualification:

- **cdp-use 1.4.5:** updated core frame/AX handling qualifies the inventory,
  mail, calendar and helpdesk pilots 3/3. Those 40 episodes are now bound.
  Integration rechecks also pass both shopping and travel modes after bounded
  stale-frame observation refresh and single-commit native select handling. All
  20 added bindings pass 3/3 (`runs/l3_apps_cdp_promoted_gate/`); the complete
  four-subset gate is still required. Forum's Subscribe to thread click still
  times out 3/3, so those 10 episodes retain their explicit native hit-test skip.
- **agent-browser 0.31.1:** the full gate found a native `click @ref`
  acknowledgement hang after synchronous `window.close()`; subsequent CLI
  cleanup also hung. Forum and Helpdesk both reproduced the failure. The 50
  reference/sign-in workflows share that operation and are conservatively
  skipped pending native CLI lifecycle support. Calendar's 10
  workflows remain bound. Shop's ten workflows additionally reproduce a native
  snapshot/close hang after the payment iframe is removed: five terminal
  observation breaks in Phase B v5 and four in v6. Valid business receipts
  remain pass under server-state grading, but the complete native observation
  sequence is not reliable. Main-frame reselection did not resolve the full-run
  recurrence and is removed. Shop retains Playwright and CDP bindings.
  This replaces the earlier pilot-only assumption.
- **chrome-devtools-mcp 1.6.0:** nine family/mode pilots time out 3/3 at specific
  UID readiness, field or keyboard-scroll steps. Queue workflows exceed the
  ten-second scroll step; shop's City field remains unready with `hit=false`.
  Separate compose/new-meeting pilots also fail. The ledger records exact
  first breaks. Deep native snapshots no longer duplicate descendant text
  exponentially; that adapter repair has a browser-free regression test.

The earlier agent-browser pilots passed 21/21 but did not expose the later
window-close hang. Qualification still requires every bound driver, every
episode, and three distinct passing attempts, without waivers.

```bash
export LEXBENCH_ENGINE_SET=$PWD/build_artifacts/active-set.json
# Node 24+ must be on PATH; install pinned harness dependencies first.
python3 -m runner.run run --layer L3 --subset l3.apps --engines chrome --k 3 \
  --jobs 8 --run-id l3_apps_chrome
```

The wrapper invokes `runner.run.main` in process. Observation, action, deadlines,
process containment and grading belong to core. Awaited work checks remaining
step/episode budgets. The parent enforces per-attempt `hard_kill_ms`, signals the
anchored driver group before scanning other processes, bounds descendant
verification and reaps the leader after cleanup. There is no enclosing process
that can orphan detached engines during escalation. Explicit
`allow_context_close` clicks permit only verified native closure acknowledgement
recovery before a tab switch. Pre-input failures and iframe errors still fail;
input is never retried. Tests include a resistant SIGTERM handler and inherited pipes in the same or a moved process group.

The integrated subset has 450 app attempts and 69 core attempts at k=3. The
development wrapper cannot emit qualification evidence. Evidence requires the
normal `l3_gate.json` to pass and rejects missing/duplicate attempts, fallback,
oracle breaks, changed app content, or a changed shared-runner source hash.
Native observations, state/grader receipts, identity traces, manifest hashes
and reports remain in the run directory.

The integrated release run `runs/l3_apps_review_release/` passed **450/450
attempts** on Chrome **159.0.8154.59**: all **70 app episodes** passed 3/3 on
every bound driver (390 attempts), and all five core baselines passed 3/3 on
all four drivers (60 attempts). There are no Chrome waivers.
[`apps-chrome-gate.json`](apps-chrome-gate.json) replaces the standalone evidence
and records the engine, shared-runner, app-content, manifest, gate, results and
terminal-state hashes. Its normal core `l3_gate.json` passes.
Chrome-only runs qualify fixtures; no candidate-engine score or comparative
resource claim is made. Step latency and wall time remain unscored diagnostics.
