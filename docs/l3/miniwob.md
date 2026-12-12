# Frozen MiniWoB++ episodes

This pack activates **90 episodes across 33 environments** for `l3.miniwob`. It
contains no model calls. The checked-in oracle specs use role/name targets;
success comes from an independent server grader.

## Source and inventory

Upstream: [Farama MiniWoB++ v1.1](https://github.com/Farama-Foundation/miniwob-plusplus/tree/v1.1),
commit `a7658beb68e1d3572329e06734c5822bd284ddc8`.

`fixtures/l3/miniwob/upstream/` retains 213 source/asset files byte-for-byte,
including all **130 standalone MiniWoB HTML environments**. `UPSTREAM.json`
records the pin, each retained file's SHA-256, omitted asset groups, additional
library notices, and four excluded FlightWoB wrapper hashes. MIT attribution
is retained in `LICENSE` and `THIRD_PARTY_NOTICES.md`; bundled libraries have
additional full notices in `licenses/`.

`INVENTORY.json` contains **134 entries: 130 standalone environments and four
FlightWoB source variants**. There are 33 included and 101 excluded entries,
each with a written reason. Exclusions distinguish geometric, drag, drawing,
visual-only and text-range tasks from DOM-solvable environments deferred because
this pack has no independently graded, gated oracle for them. Exclusion does
not mean every omitted task is impossible. The unregistered
`flight.Alaska-auto-medium` variant is audited alongside the three registered
FlightWoB environments.

Airline mirrors/fonts under upstream `flight/`, GPL/commercial JSColor, and
unused radial-menu/rich-text dependencies are omitted. None is required by an
included episode. Excluded standalone HTML is retained for auditing, but these
environments are not advertised as runnable fixtures.

| Workflow | Episodes |
|:---|---:|
| `book-flight`, `book-flight-nodelay` | 8 |
| Ten `email-inbox*` variants, including natural-language variants | 20 |
| Three `social-media*` variants | 12 |
| `search-engine` with pagination | 6 |
| `click-tab-2`, `click-tab-2-hard`, `click-tab-2-medium` | 12 |
| Four `choose-date*` variants | 8 |
| Two `use-autocomplete*` variants | 4 |
| `enter-date` | 2 |
| `terminal` | 4 |
| Three `form-sequence*` variants | 6 |
| `login-user`, `login-user-popup` | 4 |
| `order-food` | 4 |
| **Total** | **90** |

One complete pass has 463 action steps, 2–10 per episode (median 4), plus one
outcome wait per episode. The slider uses the nearer keyboard endpoint, never
dragging; terminal plans execute only the required deletion.

This is a breadth pack. It includes the native flight search/booking, inbox
search/reply/forward, paginated search, tab search, all three form sequences,
and multi-post social workflows. These upstream standalones end with a single
outcome and reset on the next Start; they do not provide a multi-instance chain
carrying state between goals. Restarting them would add independent trials.
Long-horizon state carry, shadow/virtualized DOM, network protocols and browser
multi-context coverage remain the apps subset's obligations.

## Determinism and accessible controls

The fixed seed is the unsigned integer represented by the first eight hex
digits of `SHA256(episode_id)`, stored as a decimal string in `env.seed`. It is
shared across engines, attempts and driver bindings. A run-wide seed must not
replace it.

Generated wrappers in `envs/` load `harness/determinism.js` before upstream
scripts. URLs receive `?seed=<env.seed>&session=<fresh attempt>`. The bootstrap
requires a numeric seed, installs a dedicated Mulberry32 task stream, and freezes
`Date.now()` and no-argument `Date` construction at
`2016-12-01T00:00:00.000Z`. Calendar construction, parsing, local getters/setters
and locale formatting use UTC, independent of host timezone. Generated copies
of `core.js`, `ui_utils.js` and environment inline scripts use
`LexbenchFreeze.taskRandom`, including direct random draws. The stream resets
immediately before upstream `genProblem()` when the oracle clicks **Start
episode**. Libraries keep native `Math.random`; interleaved jQuery/Sizzle draws
cannot shift the goal. Upstream originals remain byte-identical.

Native timers and `performance.now()` remain live. The real episode deadline is
120 seconds. jQuery animations are disabled because their wall-clock
interpolation would stall under a fixed `Date`; native autocomplete timers
still run. Upstream time-discounted and raw rewards are diagnostic.

Original sources are untouched. `tools/l3_miniwob_generate.py` rewrites asset
URLs in wrappers without adding a `<base>` element, preserving local tab
anchors. `harness/bridge.js` supplies missing field/icon names, semantic roles,
calendar date names, and contextual names such as `Like post 3 by @user`. Names
expose UI content, never the correct answer. Selectric's clipped backing select
and helper input are hidden from accessibility; its visible button/options
remain exposed. `accessibility.css` gives social CSS-content icons actual
element hit boxes.

The terminal's native keyboard proxy occupies the visible command row with a
usable hit box. Its upstream keydown handler retains individual characters;
bulk input/paste updates the displayed buffer once. Both native typing and
whole-value fill execute commands through the original Enter handler.
Date and password inputs receive explicit textbox roles. The task goals and
upstream reward handlers are preserved.

Every action in `tasks/L3/miniwob/*.episode.json` uses a role/name target,
with an ordinal only when needed. Oracles contain no CSS selectors, coordinates,
DOM evaluation actions or task-function calls. Fixture internals use DOM
selectors to implement the application, accessibility and submission hook.

## Server outcome

`tools/l3_miniwob_server.py` implements `MiniwobStore` and the standalone
loopback server. Static serving reuses the actual
`runner.run.FixtureServer.read_fixture_file` route resolver and MIME map.
`routes.fragment.json` adds `/l3/miniwob/<env>.html` aliases. Specs use canonical
`/fixtures/l3/miniwob/envs/<env>.html` paths.

At startup, `harness/reference.cjs` reconstructs each goal from its frozen seed
in a Node VM with no DOM/browser. It uses upstream sampling helpers, constants
and pure data generators, plus separate goal-generation rules. It never calls
`genProblem()`, a reward handler or `core.endEpisode()`. Python independently
checks submitted application state:

- Full route/date and the reconstructed cheapest or shortest flight.
- Email sender/action, reply text, forwarding recipient and original body.
- Social actions/users and exact post counts, allowing equivalent valid subsets
  for the “some posts” variant.
- Search query/result index, tab/link identity, dates and autocomplete constraints.
- Form values and selections, slider value, credentials, food quantities/dietary
  constraints, and one terminal deletion of the requested type.

The grader enforces the requested radio in `form-sequence-2`; upstream's reward
handler accidentally accepts any selected radio. Negative tests cover that
case, altered email data, duplicate social selections, forged flight facts,
scope isolation, reused sessions and positive rewards with invalid submissions.

When upstream ends an episode, the bridge submits once:

```text
POST /__l3__/miniwob/outcome?session=<attempt>
{session, seed, env, task_id: null, submission, miniwob_reward: {raw, reward, reason}}
```

The server resolves episode identity through the harness-created session,
verifies seed/environment, rejects unknown/mismatched/reused scopes, and stores
a receipt in `submissions` containing `kind: miniwob_outcome`, independently
computed `server_success`, individual `checks`, and `sequence: 1`. The receipt
also retains submission data, seed/environment, MiniWoB diagnostics and
`grader_divergence`. No client success flag or reward determines the server
grade. A valid submission with a negative page reward still passes the server.
The standalone read endpoint is
`GET /__l3__/miniwob/state?session=<attempt>`.

After a successful HTTP response, the page exposes a status named **Outcome
recorded**. Every plan ends with `wait_for` on that acknowledgement, so grading
cannot run ahead of an in-flight outcome. Acknowledgement confirms delivery;
the server's independent checks still decide success.

## Qualification and regeneration

Qualification uses the normal runner, its identity-verified adapters, shared
oracle and episode deadline. The former standalone 270/270 result certifies no
bindings and has been retired. Playwright snapshots are decoded by the core's
pinned YAML parser, including quoted role/name keys; native aria refs preserve
the observed element identity through actions.

Use the active immutable engine set directly; relative binaries resolve in its
owning checkout. No binary or artifact directory needs changing:

```bash
export PATH="$PATH"  # local Node 24
export LEXBENCH_ENGINE_SET=$PWD/build_artifacts/active-set.json
.venv/bin/python tools/l3_miniwob_vendor.py
.venv/bin/python tools/l3_miniwob_generate.py --check
.venv/bin/python -m runner.run validate
.venv/bin/python -m pytest -q
LEXBENCH_MINIWOB_BROWSER_TESTS=1 .venv/bin/python -m pytest test/test_l3_miniwob_browser.py -q
.venv/bin/python -m runner.run run --layer L3 --subset l3.miniwob \
  --engines chrome --k 3 --jobs 4 --seed l3-miniwob --run-id miniwob_chrome_gate
```

Only the normal run's complete `l3_gate.json` qualifies episodes. Each bound
driver must pass three distinct attempts for every episode. Machine-readable
`drivers` and `driver_skips` in each spec define the required paths.

| Driver | Bound episodes | Required Chrome trials |
|:---|---:|---:|
| `cdp_use` | 88 | 264 |
| `agent_browser` | 88 | 264 |
| `chrome_devtools_mcp` | 90 | 270 |
| `playwright` | 90 | 270 |
| **Total** | **356 episode-driver pairs** | **1,068** |

The two `enter-date` episodes bind MCP and Playwright. The date pilot confirmed
that cdp-use's `Input.insertText` and pinned agent-browser's ref `fill` leave
Chrome 159's native date field empty for the ISO value (0/3 on both paths).
Both specs carry those concrete skip reasons. Other episodes bind all four
drivers. This is an API-specific exclusion, with no Chrome waiver.

[Saved qualification evidence](miniwob.chrome-gate.json) records the complete
normal-runner run `miniwob_review_accepted`: **90/90 episodes qualified,
1,068/1,068 trials passed**, Chrome **159.0.8154.59**, SHA-256
`e357836ae85a62af3f1c6fcbfaed34d3542b337119ed9d98f8ea060ae14c8636`.
All adapter identities and oracle steps passed, each attempt used a distinct
browser process, and every per-driver triple has identical state receipts.
There were zero oracle breaks and zero grader divergences. The bundle includes
the core gate, artifact checksums, source/spec fingerprints, driver pins and
per-driver pass rates and empirical pass^3. This Chrome-only run qualifies
content; it supplies no candidate-engine score.

Browser regressions compare native selectors and genuine Sizzle fallback on
`miniwob_click_tab_2_hard_06`, check the same goal and submitted state, and hold
or abort the outcome request through core's real HTTP grading path. The final
wait cannot finish before delivery. Binary-free tests cover the mounted HTTP
API, normal discovery, frozen content, independent grading and a child that
crashes during cleanup after emitting its final successful row.

`tools/l3_miniwob_verify.py` remains a development smoke tool. It uses shared
Playwright hooks and the shared oracle, reports `chrome_gate: not_gated` for
all selections and repeat counts, and requires zero child exit status. Its
report retains the exit code and stderr, including cleanup errors. It is not
qualification evidence.

To rebuild wrappers and specs from the frozen source:

```bash
git clone --depth 1 --branch v1.1 \
  https://github.com/Farama-Foundation/miniwob-plusplus.git /tmp/miniwob-v1.1
.venv/bin/python tools/l3_miniwob_vendor.py --source /tmp/miniwob-v1.1
.venv/bin/python tools/l3_miniwob_generate.py
```

The vendor tool verifies tag, HEAD and all retained source bytes before
restoring files. Generation is deterministic; `--check` rejects stale or
orphaned episodes/wrappers. Install this checkout editable for the existing
cross-directory tool tests.

## Core integration

The server discovers `fixtures/l3/miniwob/server.py:mount(registry)` automatically.
The mount registers frozen-seed initialization and domain transitions for each
episode, plus the MiniWoB outcome/state routes. The canonical core store owns
fresh scopes and receipts; the same `MiniwobStore.record_outcome` predicate
serves mounted runs and the development server.

The merged core includes `4cce113`'s enabled/stable/hit-test checks and integral
monotonic driver budgets. MCP uses its native hover tool to bring a target out
of a clipped ancestor before repeating hit testing; overlays still block the
click. Autocomplete and Selectric options have valid listbox ownership and
native AX roles, verified separately from Playwright's computed role matching.
Playwright retains the observed element handle, scrolls natively and reads
readiness without trial clicks. Its only click input is the authored action;
short readiness deadlines cannot activate an email or another changing control.

Mounted state transitions receive namespaced paths such as `miniwob/outcome`
under the store lock. MiniWoB rejects every generic `events`, `orders` and
`submissions` append, including full copied domain payloads and forged
`server_success` receipts. Its outcome route validates query/body session
identity, bounded finite JSON, frozen seed and environment, and one submission
per scope. Core grading reads `/__l3__/state`; the optional MiniWoB state alias
returns the same detached receipt.

Specs are active under `tasks/L3/miniwob/`, and `l3.miniwob` no longer permits
an empty corpus. L1/L2 task bytes, layer registrations and report denominators
retain their frozen values. No activation TODO remains.
