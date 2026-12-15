# L3: frozen interactive environments

> **Public L3 (`experiment/l3`) vs. `L3-private` (`experiment/l3-private`):** This branch registers the **3 publicly reproducible, self-hosted L3 subsets** (`l3.apps`, `l3.miniwob`, `l3.webshop`: **216 episodes / 719 driver-bound tasks**, bringing the open suite with L1+L2 to **2,647 tasks**). Copyright-restricted frozen real-site replay (`L3-private` / `l3.real_replay`, 95 episodes / 380 tasks) is separated onto `experiment/l3-private`.

L3 measures whether an **engine** can complete a deterministic interactive
episode through a real agent-facing driver. The unit is a binary episode.
There is no model, planner, or LLM judge in the execution or grading path.
[Five-engine setup](ENGINES.md) · [Results](RESULTS.md) · [Design](EXPERIMENT_BRIEF.md)

The layer is experimental (`bench_version: 0.5.0-exp`). L1 and L2 retain their
1,928 task definitions, subset configuration and scoring boundaries. The
checked-in `manifest.v0.4.2.json` preserves the exact historical manifest for
the frozen Moli cohort; its checksum guard remains intact.

An unfiltered `run` selects L1 and L2. Select L3 explicitly with `--layer L3`
or by naming an L3 subset or task. Unfiltered `list` and `validate` cover all
three layers.

## Run L3 qualification

Use Python 3.11+ and Node 24+ (required by the pinned agent-browser package).
Install dependencies in this worktree:

```bash
npm ci
python3 -m venv .venv
.venv/bin/pip install -e '.[drivers,dev]'
source .venv/bin/activate
python3 -m runner.run validate
python3 -m pytest -q
python3 -m runner.run list tasks --layer L3
python3 -m runner.run run --layer L3 --subset l3.apps --engines chrome --k 3 \
  --seed l3-integrate --jobs 24 --run-id l3_apps_qualification
```

The apps subset includes 70 frozen React/Vue workflows and six core episodes.
See [apps.md](apps.md) for its production builds, bound paths and coverage.
The six core episodes have 23 driver tasks and 69 trials: a virtual
list, a seven-step
checkout demo, a 25-step controls chain, a same-origin/OOPIF forms pilot, and
two storage/popup isolation episodes. Every episode ends by waiting for a
server-confirmed accessible acknowledgement.

The demo source is
[`apps_demo_checkout.episode.json`](../../tasks/L3/apps/apps_demo_checkout.episode.json).
It expands to four driver tasks and runs twelve trials: login, search, add tea
to the cart, checkout, and observe confirmation. Its HTML and JavaScript under
`fixtures/l3/apps/demo_checkout.*` are browser-ready production assets and
their source, with no external dependencies or build step.

Engine binaries can remain in another checkout. Select them through the
existing `LEXBENCH_ENGINE_SET` mechanism; do not copy or change the binaries:

```json
{
  "name": "l3-local-chrome",
  "engines": {
    "chrome": {
      "binary": "/absolute/path/to/chrome",
      "version": "the-binary-version",
      "sha256": "the-full-sha256",
      "sha256_12": "first12chars"
    }
  }
}
```

Save this local configuration under gitignored `runs/` and export
`LEXBENCH_ENGINE_SET=/absolute/path/to/that.json` before running. The runner's
normal HTTP and live-transport identity checks remain mandatory.

## Subsets

| Subset | Episode specs | Integrated content |
|---|---|---|
| `l3.real_replay` | `tasks/L3/real_replay/*.episode.json` | [95 offline real-site episodes across 13 sites](real_replay.md) |
| `l3.miniwob` | `tasks/L3/miniwob/*.episode.json` | [90 frozen MiniWoB++ episodes across 33 environments](miniwob.md) |
| `l3.webshop` | `tasks/L3/webshop/*.episode.json` | [50 comparison episodes with pinned local data](webshop.md) |
| `l3.apps` | `tasks/L3/apps/*.episode.json` | [70 SPA workflows](apps.md) plus six core episodes; 163 bindings |

All four subsets are active and require the Chrome gate. WebShop uses checksum-pinned
local data; absent or corrupt data yields `infra`.

## Episode format

[`config/l3_episode.schema.json`](../../config/l3_episode.schema.json) is the
machine-readable contract. `runner/l3.py` applies that schema with the existing
strict stdlib schema evaluator and checks cross-field and filesystem rules.
Unsupported schema keywords, unknown fields and malformed specs fail closed.
Specs expand in memory, so there are no generated task files to get stale.

| Field | Meaning |
|---|---|
| `schema_version` | Exactly `1` |
| `episode_id` | Stable lowercase id; filename must be `<episode_id>.episode.json` |
| `subset` | One of the four registered L3 subset ids |
| `title`, `description` | Human-readable task goal |
| `env` | Local fixture URL and frozen string seed; replay specs also carry an archive ref, SHA-256 and recipe reference |
| `drivers` | Nonempty subset of the four L3 drivers |
| `driver_skips` | Concrete reason for every unbound driver; no bound/skipped overlap |
| `steps` | Ordered oracle DSL; no CSS selectors, evaluation code, model calls or fallback locators |
| `success` | Nonempty list of fixture-server state checks |
| `diagnostics` | `{"in_page_reward": null}` or a dotted property path plus numeric `success_value` |
| `timeouts` | Positive `step_ms < episode_ms < hard_kill_ms`, capped at ten minutes; cleanup reserve is min(3,000 ms, episode_ms / 10) |
| `perf` | Boolean `step_latency`, `wall_time`, and `memory` capture flags |

Fixture URLs are files below `/fixtures/l3/`, without query strings or
traversal. The runner supplies `seed` and an isolated attempt `session` query
parameter. `env.seed` is frozen across drivers, engines and all three trials;
the run's `--seed` does not replace it.

Fixtures using separately acquired data declare `env.data` with `ref`,
`sha256`, and `recipe`. The ref must remain under `build_artifacts/l3_data/`;
the recipe is a committed local file. Validation needs no downloaded data.
Before each attempt the runner checks the data digest and returns `infra`
before creating a session if the file is missing, unreadable, or mismatched.
Run manifests record expected and actual digests. Runs never acquire data.

Replay archives belong under gitignored `build_artifacts/l3_archives/`.
Commit recipes and checksums, not captured third-party content. The run
manifest records each expected archive digest and availability receipt.
An absent or checksum-mismatched archive is `infra`. The fixture-owned offline proxy verifies the pinned recipe and serves exact
HTTP(S) request keys. Missing transport is infra; an explicitly unverified
engine proxy/trust launch profile is unsupported. No path falls through to a
live page. See [real_replay.md](real_replay.md).

## Oracle DSL and native paths

```json
{"op": "click", "target": {"role": "button", "name": "Add tea to cart"}}
```

A target requires an exact `role` and accessible `name`. Optional `text`
filters the target's observation text; zero-based `nth` disambiguates matches
in native observation order. Ambiguity without `nth` fails. Every step obtains
a fresh observation, including consecutive actions on the same control.

| Op | Additional fields | Behavior |
|---|---|---|
| `observe` | none | Capture the current native observation |
| `click` | `target` | Click the observed target |
| `fill` | `target`, `value` | Replace a field's text |
| `select` | `target`, `value` | Choose a native select option by its accessible label |
| `press` | `target`, `key` | Focus the observed control and send an allowed key |
| `scroll` | `target`, `direction`, `amount` | Scroll at the observed container by a pixel amount |
| `switch_tab` | `title`, optional `nth` | Select a tab by its exact observed title |
| `wait_for` | `target` | Poll observations until the target appears |
| `assert_observed` | `target` | Require the target in the current observation |

All ops may set a smaller `timeout_ms`. Actions poll for absent targets within
the step budget; `assert_observed` does not poll. The first error stops later
actions, which are recorded as skipped. Navigation happens through the driver
before the DSL starts. A navigation break is indexed `-1`.

`click` may also declare `ack`, an exact role/name target for a visible server
acknowledgement. The solver polls fresh native observations after input within
the same step deadline and records `ack_observation`. Later steps cannot start
until acknowledgement, including across full-page form navigations.

| Driver | Observation and action |
|---|---|
| `playwright` | frame-aware `ariaSnapshot({mode: "ai"})`; act on the observed native `aria-ref` |
| `cdp_use` | Browser-use-style indexed DOM/AX view, with accessible names, interactive roles and backend DOM ids; CDP focus and native input, including coordinate hit testing |
| `agent_browser` | Native `snapshot`; click/fill through fresh `@ref` identities |
| `chrome_devtools_mcp` | Native `take_snapshot`; click/fill through fresh `uid` identities |

The existing adapters and their binding gates are extended through the
optional [`l3_oracle/1` payload](../../runner/scripts/adapters/PROTOCOL.md).
The JS paths share one solver; cdp-use interprets the same contract in Python.
No target is resolved through a CSS selector. Playwright's pinned native
snapshot supplies element and frame refs. No accessibility ordinal is converted
into a DOM locator ordinal.

The pinned MCP has no wheel tool. Its scroll path focuses the observed uid
and sends real arrow-key input until the requested pixel distance is reached
or the container boundary is reached. It can overshoot by one key increment
and requires a focusable container. Environments that specifically require
raw wheel dispatch must record a driver skip for that limitation. DOM scripting never scrolls the MCP target.

## Fixture state and grading

Each subset exports `mount(registry)` from `fixtures/l3/<subset>/server.py`.
The core registry owns route boundaries and scope lifecycles. A subset may
register state transitions, or a session backend with `begin`, `state`,
`request`, and `discard` methods. WebShop uses the latter for its server-owned
shopping state; generic receipt writes are rejected. Acquired data loads only
when that subset begins an attempt. See the adapter protocol for the interface.
Fixture provenance excludes import caches (`__pycache__`, `.pyc`, `.pyo`).

The runner creates a fresh server-side scope before every attempt. Pages can
append JSON records using these endpoints, with `?session=<attempt-session>`:

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/__l3__/events` | Record environment transitions |
| POST | `/__l3__/orders` | Record an order |
| POST | `/__l3__/submissions` | Record a submission |
| GET | `/__l3__/state` | Inspect a detached server-state receipt |

Pages cannot create or reset scopes. POST bodies are bounded to 64 KiB and
must be nonempty JSON objects. The demo additionally enforces login → search
→ cart → checkout on the server, owns its catalog and price, and rejects
duplicate checkout or invented order fields. Other subsets must implement
their own server transition validation where their tasks require it.

Success checks use `record_exists` or `record_count` over `events`, `orders`
or `submissions`. `where` requires exact, type-preserving field equality;
`record_count` also requires `equals`. All checks must pass.
At least one check must require a positive server receipt; a set of zero-count
checks cannot qualify an untouched episode. The L3 grader takes a detached
snapshot directly from the fixture server's store after bounded write settling.
The HTTP inspection endpoint reads the same store. Browser-facing listener
congestion cannot remove an already-committed receipt from grading. Adapter
claims and page rewards cannot satisfy these checks. Unknown state, episode
identity or seed becomes `infra`. Pure L1/L2 retains its HTTP grading path.

An optional page reward is recorded separately. Disagreement with server
success sets `l3.diagnostics.grader_divergence`; it never changes the grade.
Replay also checks the native steps and terminal URL. If the receipt and steps succeed but URL acquisition fails, the runner records an infrastructure error.

## Qualification, reports and perf

L3 always runs **k=3** per engine, driver and episode. In a mixed run, L1/L2
retain the requested/default repeat count and L3 still runs three times.
Explicit non-three `--k` values, Chrome omission and Chrome-baseline waivers
are rejected when selecting L3.

Every bound driver must be selected, and Chrome must pass three distinct
trials on each. Any miss disqualifies the entire episode for candidate
scoring, across all its drivers. Replay qualification additionally requires
identical server-state hashes across the three Chrome replays. A defective or
incompletely selected episode produces a nonzero command exit and reasons in
`l3_gate.json`. A single expanded `--task` can be used for debugging but cannot
qualify a multi-driver episode on its own.

`scores.json`, `scorecard.md`, and `tools/report_four_engine.py` report a
separate L3 section by **subset × driver × engine**. Attempt pass rate and
empirical **pass^3** are both shown: pass^3 is the fraction of gradable episodes
that pass all three trials, not the cube of a pooled attempt rate. Incomplete,
duplicate or infra-containing triples do not enter pass/fail denominators.
Formal scoring still requires the repository's complete engine roster;
Chrome-only runs provide qualification evidence and observed rates.
Observed rates and Chrome-qualified scored rates have separate columns.

Evidence under `runs/<run-id>/` includes:

- `run_manifest.json`: source, fixture and binary digests; episode spec hashes,
  frozen seeds, bound drivers, perf flags and archive references.
- `results.jsonl`: attempt status, failure attribution, L3 diagnostics and
  unscored per-step latency, wall time and crash fields.
- `l3_gate.json`: complete Chrome qualification results.
- Per-attempt `oracle.jsonl`, `state.json`, `grader.json`, `run.json`, native
  adapter trace, stdout and stderr. State is retained even on adapter faults.

Memory capture uses the existing resource A/B protocol. An episode with
`perf.memory: true` requires a `baseline` or `engine` resource round. Run
serially (`--jobs 1`), first with `--resource-profile baseline`, then with
`--resource-profile engine --resource-calibration-baseline runs/<baseline>`.
Memory curves live in `resource.jsonl`; uncalibrated or missing readings stay
explicitly unavailable for comparison. Resource data, latencies, wall time,
crash rates and reward divergence never add points to an episode.
The existing formal resource comparison also requires k≥5; fixed-k=3 L3
rounds currently provide capture and calibration evidence. A separate perf
repetition policy is needed before publishing an eligible L3 cost comparison.

See [STATUS.md](STATUS.md) for verified evidence, current limits and the
recommended subset work split.

## Subset fixture mounts and qualification

The single qualification entrypoint for every subset is:

```bash
export LEXBENCH_ENGINE_SET=$PWD/build_artifacts/active-set.json
python3 -m runner.run run --layer L3 --subset l3.apps --engines chrome --k 3
```

Replace `l3.apps` with the subset id. `l3_gate.json` from this command is the
Chrome gate; standalone adapter probes do not qualify episodes. External engine
sets under `build_artifacts/` resolve their relative binary paths against their
own checkout. Artifact directories remain read only. Each L3 attempt receives a
fresh engine process with per-engine storage isolation (profile flags or fresh
HOME/XDG/temp directories; see CORE_REVIEW_RESPONSE.md), including popups,
tabs and service workers.
L1/L2 keep their existing pooled lifecycle.

The fixture server discovers trusted `fixtures/l3/<subset>/server.py` modules
and calls `mount(registry)` once per fixture-server instance. No change to
`run.py` is needed to install a subset. The interface is documented in
[PROTOCOL.md](../../runner/scripts/adapters/PROTOCOL.md#subset-fixture-mount-interface).
Use `registry.state(episode_prefix, transition, initial=None)` for authoritative
state transitions and `registry.route(method, path, handler, prefix=False)` for
dynamic HTTP routes. Static files continue to work normally. The demo's
[server module](../../fixtures/l3/apps/server.py) is a minimal example.
Subset transports register `registry.on_attempt_end(callback)` to release
session sockets and request barriers after the final state snapshot is saved,
and `registry.on_close(callback)` to close listeners at fixture shutdown.

For outcome delivery, await the server response before rendering an accessible
acknowledgement, then end the episode with `wait_for` on that acknowledgement.
The demo renders “Order confirmed” after the order POST succeeds. The grader
also allows at most 1.5 seconds for pending writes and late outcome delivery.
Malformed/missing state or transport failures remain `infra` with origin
`l3_state`; missing valid outcomes after the grace remain engine failures.
No input is replayed during delivery grace.

The core frame pilot observes and submits both same-origin and cross-origin
child forms through every bound path. Playwright uses its frame-aware native
ARIA snapshot and refs. cdp-use auto-attaches iframe targets recursively, reads
AX/DOM per frame/target, and carries session, frame and backend-node identities
through focus and input. Native hit testing accounts for scroll offsets and
parent-frame occlusion. Agent-browser and MCP use only the child content and
refs/uids their pinned snapshots expose. A frame-dependent episode whose native
tool cannot expose the required frame must have an explicit, engine-independent
`driver_skips` reason; neither an empty iframe nor an invented locator is
success. The current direct-child/OOPIF pilot is supported on all four paths;
it does not certify every depth or frame topology.

For L3, MCP 1.6.0 runs with its native `--experimentalStructuredContent`
option. The oracle reads the structured `take_snapshot` AX tree and acts on
its exact UIDs; the accompanying text remains in the trace. This preserves
embedded quotes and backslashes, which the text formatter does not escape.
The native controls pilot uses actual slotted buttons in composed-tree order,
with server validation rejecting the wrong same-name control. Agent-browser
0.31.1 can report slot-assigned *text* as an occluder of a shadow button;
episodes requiring that particular topology need a written driver skip.
The pilot does not work around native tools with alternative selectors.

For order-independence checks, add `--l3-order reverse` to the same command.
This reverses only L3 task positions and preserves membership, k=3 and the full
Chrome gate. The run manifest records the order. Compare source/reverse runs
with different `--jobs` values; every episode's server receipts must agree.
The isolation pair refuses to expose its submit control if a prior attempt's
cookies, localStorage, IndexedDB, CacheStorage or service workers survive. Its
popup must see the current attempt's markers before it can submit.

## Integration measurement corrections

Oracle breaks carry timeout or navigation attribution; an otherwise completed
solver with a missing server outcome remains `cdp_semantic/l3_state`. A grader
receipt retrieval fault remains `infra/l3_state`. A successful server receipt always
wins over an oracle diagnostic. The wall performance column is native oracle
time. Adapter/binding/grading duration and harness overhead have separate labels.
The report also breaks failures down by class and origin.

Replay and acquired-data hashes are streamed and cached by resolved path,
mtime and size, with the selected manifest root used throughout. Grading and
write settling share one delivery deadline. The HTTP inspection endpoint also
accepts bounded `settle_ms` for callers that use it.
Completed scopes are discarded after their exact `state.json` is saved.
Traces retain resolved identities, observation digests, sizes and poll counts,
rather than copying a full AX/DOM tree into every step. Pinned Playwright YAML
parser failures are explicitly infra; Playwright does not invent CDP counters.

Agent-browser's pinned CLI has no observed hit-test result. Its readiness
records `hit: null`; occlusion-dependent episodes explicitly skip that driver.
The core controls pilot is bound to the other three paths. Native click refusal
strings are guards, not observed occlusion evidence. The frame pilot checks both
child documents before input, using dual-stack loopback fixture listeners.
