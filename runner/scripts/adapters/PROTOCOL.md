# Scenario adapter protocol (`abb_scenario_adapter/1`)

This protocol supports the scenario × driver × engine matrix.

A **scenario adapter** is a small program — one per driver, in the driver's own
language — that replays a driver-agnostic scenario (the op vocabulary defined by
`runner/scripts/framework_probe.js` and `tasks/scenarios/README.md`) against the
engine under test using that driver's real client library. The runner talks to
every adapter through the same language-neutral contract:

- **stdin**: one JSON object (the *payload*), then EOF.
- **stdout**: one JSON object (the *result*). Nothing else may be written to
  stdout; diagnostics go to stderr (the runner archives both).
- **exit code**: 0 unless the adapter itself crashed. Scenario failures are
  reported *in* the result, not via the exit code.

`framework_probe.js` predates this protocol and receives the same information
via environment variables; the contract below is the forward path for every new
driver (Node, Python, Go, Rust, Ruby).

## Payload (stdin)

```json
{
  "protocol": "abb_scenario_adapter/1",
  "driver_kind": "thin_chrome_remote_interface",
  "driver_key": "chrome_remote_interface",
  "browser_ws": "ws://127.0.0.1:9224/devtools/browser/<uuid>",
  "cdp_port": 9224,
  "expect_product": "Chrome/150.0.7871.49",
  "expect_ua": "Mozilla/5.0 ...",
  "expect_product_live": "Chrome/150.0.7871.49",
  "transport_policy": null,
  "task_url": "http://127.0.0.1:8907/l1/core",
  "steps": [{"op": "new_page"}, {"op": "goto", "url": "{fixture_url}"}],
  "checks": [{"kind": "step_ok", "label": "goto_ok", "step": 1}],
  "connect_timeout_ms": 15000,
  "action_timeout_ms": 8000,
  "task_timeout_ms": 30000,
  "artifact_dir": "/abs/path/to/attempt/artifacts",
  "task_id": "sc_nav_title_read__cri",
  "run_id": "…", "engine": "chrome", "attempt": 1, "seed": "official20260709"
}
```

`binding` is an optional, backward-compatible payload field for adapters in
general and is mandatory for `driver_key: "selenium"`. The runner resolves it
from the Browser × Driver Binding Catalog before starting browser workers; an
adapter must never load the catalog itself or infer a replacement route:

```json
{
  "binding": {
    "binding_id": "chrome__selenium",
    "browser_id": "chrome",
    "driver_id": "selenium",
    "route": {
      "route_id": "chromedriver_cdp",
      "client_protocol": "webdriver_classic",
      "client_endpoint_kind": "chromedriver_http",
      "browser_endpoint_kind": "cdp_http_port",
      "connect_mode": "attach_existing",
      "provider": "chromedriver",
      "ordered_hops": [
        {"from": "scenario_adapter", "to": "selenium_client", "protocol": "selenium_api", "transport": "in_process", "endpoint_kind": "library_api"},
        {"from": "selenium_client", "to": "chromedriver", "protocol": "webdriver_classic", "transport": "http", "endpoint_kind": "chromedriver_http"},
        {"from": "chromedriver", "to": "browser", "protocol": "cdp", "transport": "debugger_address", "endpoint_kind": "cdp_http_port"}
      ],
      "lifecycle": {
        "browser_owner": "runner_browser_manager",
        "bridge_owner": "adapter_per_attempt_child",
        "adapter_owner": "runner_per_attempt_subprocess"
      },
      "discovery": {
        "browser": {"kind": "http_json_version", "endpoint_kind": "cdp_http_discovery", "probe": "GET /json/version", "readiness_owner": "runner_browser_manager"},
        "client": {"kind": "chromedriver_service", "endpoint_kind": "chromedriver_http", "probe": "start Selenium Service on temporary port then POST /session", "readiness_owner": "adapter_per_attempt"}
      },
      "identity": {
        "http_assertions": ["normalized Catalog assertions"],
        "live_transport_assertions": ["normalized Catalog assertions"]
      }
    },
    "pins": {
      "browser": {"ref_id": "browser.chrome", "key": "chrome"},
      "driver": {"ref_id": "driver.selenium", "key": "selenium", "metadata": {"version": "4.46.0", "pip_package": "selenium"}},
      "bridges": [{"ref_id": "bridge.chromedriver", "key": "chromedriver", "metadata": {"version": "…", "binary_path": "…", "sha256_12": "…"}, "executable": "/validated/repo/path"}]
    },
    "fallback_allowed": false
  }
}
```

The exact assertion objects are the Catalog records (mechanism, actual path,
operator, expected ref or literal, and condition); the abbreviated arrays
above only keep the example readable. `transport_policy` remains legacy task
metadata and must not influence Selenium route selection.

`task_timeout_ms` is the runner's hard kill budget for the whole attempt. An
adapter whose per-op waits could stack past it MUST clamp each op's wait to
the remaining budget (minus a small reserve) and fail the op cleanly instead —
being killed mid-run misclassifies an engine-capability fail as infra.

`steps` / `checks` arrive with the runner-side placeholders (`{seed}`,
`{session}`, `{fixture_base_url}`, `{artifact_dir}`) already substituted. The
adapter substitutes the page-level placeholders itself, exactly like
`framework_probe.js`: `{fixture_url}` → `task_url`, `{fixture_origin}` /
`{fixture_host}` → derived from `task_url`, `{artifact_dir}` → `artifact_dir`.

## Result (stdout)

Identical contract to `framework_probe.js`:

```json
{
  "ok": true,
  "answer": "3/3 checks",
  "observations": {
    "checks": [{"name": "driver_connect", "status": "pass", "evidence": "…"}],
    "saved": {"heading": "CDP Core Fixture"},
    "binding": {"verified": true, "http_product": "…", "live_product": "…"},
    "failure_class": "cdp_semantic"
  },
  "metrics": {"cdp_call_count": 12, "cdp_error_count": 0, "ws_disconnect_count": 0}
}
```

- `ok: false` + `error: {class, message}` is reserved for *harness* problems
  (invalid payload, binding-gate violation, adapter crash): it grades as infra,
  never as an engine result.
- An engine that cannot be driven (connect refused, op not implemented) is a
  *benchmark result*: report `ok: true` with the relevant checks failed and
  `observations.failure_class` set (default `cdp_semantic`), so the attempt
  grades as a normal fail attributable to the engine.
- `observations.checks` is the grading surface (`grader.kind =
  inline_assertions`): the attempt passes iff every check row has
  `status: "pass"`.

## Mandatory binding gate (no-fallback rule)

Every adapter MUST verify, per attempt, before running any scenario step:

1. **Endpoint identity**: `GET http://127.0.0.1:{cdp_port}/json/version` must
   report `Browser == expect_product` (and `User-Agent == expect_ua` when
   non-empty), and its `webSocketDebuggerUrl`, when present, must equal
   `browser_ws`.
2. **Live-transport identity**: through the driver's own connected transport,
   CDP-backed adapters use `Browser.getVersion` and require `product ==
   expect_product_live`. A native Selenium route uses the binding's WebDriver
   capability assertions (currently `browserName == "moli"` and
   `browserVersion == expect_product_live`).

A mismatch is emitted as `ok: false` / `class: "script_error"` — refusing to
run is mandatory; falling back to another endpoint or launching a browser is
forbidden.

## Op & check vocabulary

The op vocabulary and the check evaluator family (`saved_equals`,
`saved_contains`, `saved_not_contains`, `saved_truthy`, `step_ok`,
`step_fails`, `file_nonempty`, `any_of`) are defined by
`runner/scripts/framework_probe.js`. An adapter implements the subset of ops
its bound scenarios use; an unknown op must fail that step with an `unknown op`
error (which surfaces via `step_ok` checks), never silently no-op. Step
results are stringified into `saved` under `save_as` exactly like the probe
(objects JSON-stringified, `undefined` → `"undefined"`, errors →
`"ERROR: <message>"`).

## Artifacts

Adapters append one JSON line per driver-level operation to
`{artifact_dir}/cdp.jsonl` (best effort — trace failures must not fail the
run).

## L3 oracle extension (`l3_oracle/1`)

The same adapter process, binding gates and result envelope also accept an
optional `oracle` field. Existing scenario payloads omit it and keep their
existing behavior. Only `playwright`, `cdp_use`, `agent_browser` and
`chrome_devtools_mcp` bind L3 episodes.

```json
{
  "oracle": {
    "protocol": "l3_oracle/1",
    "step_timeout_ms": 8000,
    "diagnostics": {"in_page_reward": "demo.reward", "success_value": 1},
    "perf": {"step_latency": true, "wall_time": true, "memory": false}
  },
  "steps": [
    {"op": "fill", "target": {"role": "textbox", "name": "Username"}, "value": "demo"},
    {"op": "click", "target": {"role": "button", "name": "Log in"}}
  ]
}
```

For `framework_probe.js`, the equivalent optional field arrives as the
`FW_ORACLE` JSON environment variable, alongside the existing `FW_STEPS`.
The runner navigates to `task_url` through the driver before interpreting the
DSL. Every step takes a fresh native observation, resolves an exact role and
accessible name, optionally filters by an observation-text substring and
zero-based `nth`, and acts through that driver's own surface. An ambiguous
target without `nth` fails. There are no selector fallbacks.

| Driver | Observation | Action identity |
|---|---|---|
| Playwright | frame-aware `ariaSnapshot({mode: "ai"})` | native `aria-ref`, including frame identity |
| cdp-use | indexed DOM/AX serializer, including interactive roles, AX properties and backend DOM ids | observed backend DOM id; CDP focus and input, with hit testing for coordinate clicks |
| agent-browser | `snapshot` | observed `@ref` |
| chrome-devtools-mcp | `take_snapshot` | observed `uid` |

The DSL operations are `observe`, `click`, `fill`, `select`, `press`, `scroll`,
`switch_tab`, `wait_for` and `assert_observed`. `select.value` is the option's
accessible label. `scroll` sends a pixel amount in a named direction at an
observed container. `switch_tab.title` is an exact observed tab title, with an
optional zero-based `nth`. Missing targets are polled within the step budget;
`assert_observed` checks only the current observation. A break stops all
remaining actions, which are recorded as skipped. The whole interpreter is
bounded by the remaining episode budget, leaving min(3,000 ms, episode_ms / 10)
for cleanup. JS oracle deadlines and latency measurements use the monotonic
clock throughout.
Before input, refresh native observations while the target is disabled,
unstable or occluded. Playwright reads readiness from the observed handle and
uses native hover retry scrolling when needed, without a trial click. The
other hooks check state through their observed backend/ref/uid; agent-browser
reports hit as unknown and skips occlusion-dependent episodes.
Only an explicit native pre-dispatch refusal can repeat a click command.
Already-issued input is never replayed after an error.

A `click` that may close its page can declare `allow_context_close: true` and
must be followed by `switch_tab`. This permits recovery from a close during
input; it is not a closure assertion. Playwright requires its native
`performing click action` log marker and a page-closed error while the browser
and another page survive.
cdp-use may accept only a target/session-closed error on the final mouse release,
after native target enumeration proves the owning top-level page disappeared.
Neither path retries the input; pre-dispatch and iframe errors still fail.

After a deadline, outstanding auto-waiting actions are stopped by closing the
owned page/session or the per-attempt MCP server. Late observations cannot
start input, and multi-command actions recheck the remaining budget before
each command. Reward collection is skipped after a timeout.

A `click` step may include `ack`, an exact role/name target for a visible
server acknowledgement. After native input, the interpreter polls fresh
observations for that target within the **same step deadline**. It records
`ack_observation` and starts no subsequent step until acknowledgement. This
is an observation of the fixture response, never an HTTP action shortcut.

The pinned MCP has no wheel tool: its scroll mapping uses native arrow keys
on a focusable observed uid, with read-only position checks, until the pixel
distance or container boundary is reached. It may overshoot by one increment.
Wheel-specific and pointer-hit-test scroll tasks need a written driver skip.

`observations.step_results` and `oracle.jsonl` record an observation digest/size/poll count,
resolved identity, op outcome, skip marker and optional `latency_ms` per step.
`observations.oracle_break` records the first break, including navigation at
index `-1`. `in_page_reward` is a read of a validated dotted property path,
never executable code from the spec. Rewards and operation traces are
diagnostics for ordinary fixtures, which grade only from fixture-server state.
Replay adds a deterministic harness gate over the frozen native step goals and
`observations.final_url`. The URL comes from Playwright's page URL, agent-browser's
`get url`, MCP's native selected-page metadata, or the cdp-use Runtime read.
`final_url_error` records an unavailable URL. The fixture-owned replay proxy
supplies the required document request receipt, including method and body hash;
pages cannot write replay receipts or declare their own success.

`perf.memory` requests the existing `--resource-profile baseline` / `engine`
A/B workflow; memory is not sampled by the adapter. All perf fields are
unscored. A driver's missing observation support must become a written
episode `driver_skips` reason, never a CSS-based alternative path.

### Subset fixture mount interface

The core fixture server discovers each trusted repository module
`fixtures/l3/<subset>/server.py` and calls `mount(registry)`. Import or
registration errors fail closed. The registry is scoped to that subset and
server instance; modules must keep attempt state in `registry.store`.

- `registry.state(episode_prefix, transition, initial=None)` registers server
  state validation within the module's subset. IDs need not carry a subset
  prefix. An empty prefix supplies the subset default; the longest matching
  prefix wins within that subset. Duplicate registrations fail. `initial(seed)` returns
  additional JSON state fields and cannot replace `episode_id`, `seed`, or the
  `events`, `orders`, `submissions` lists. `transition(state, collection, payload)`
  validates a POST and returns `(http_status, json_receipt)`. It runs under the
  store lock; keep it synchronous and free of I/O. Only append validated records
  and use deterministic receipts. Rejected requests must leave state unchanged.
  Mounted transitions also receive subset-specific paths such as
  `miniwob/outcome` via `store.request`; only unmounted scopes use generic
  append behavior. A subset can reject all generic collection writes.
- `registry.route(method, path, handler, prefix=False)` registers a GET or POST
  route beneath `/fixtures/l3/<subset>/` or `/__l3__/<subset>/`. Overlapping routes
  fail. `handler(http, parsed_url)` receives the core HTTP handler, with
  `http._json(body, status=200, extra_headers=None)` for JSON responses. Handlers
  own reading bounded bodies and writing responses; the common L3 state API
  already bounds JSON requests to 64 KiB. `registry.store.request(...)` supplies
  the same scoped state transitions used by common endpoints. The mount cannot
  shadow L1/L2 routes. Static assets require no route registration.

The runner alone creates scopes through
`store.begin(session, episode_id, seed, subset=spec["subset"])`.
Subsets can register `registry.on_attempt_end(callback)` to release session
transports after the runner archives the final state, and
`registry.on_close(callback)` to release listeners at fixture shutdown. These
callbacks receive the ended session id and no arguments, respectively.
`store.state(session)` returns a detached receipt. The subset association is
private server metadata, so it does not change receipt hashes. Direct callers
may omit the subset only when handler selection is unambiguous. Common POSTs and mounted
POST handlers are tracked as in-flight writes. GET `/__l3__/state` waits up to
1.5 seconds for received writes; failure to settle is HTTP 503 (grader infra).
The runner reads the fixture store directly and polls incomplete receipts for
at most 1.5 seconds. A receipt read failure produces `infra/l3_state`.

Outcome delivery uses server acknowledgements: the page awaits a successful
state POST, renders an accessible acknowledgement, and the final DSL step is
`wait_for` on it. Delivery grace never repeats an action. Each L3 attempt runs
in a fresh engine process with per-engine storage isolation, so all four
adapters, popups, tabs, storage
and service workers share only that attempt's browser context.

Qualification for every subset uses exactly
`python3 -m runner.run run --layer L3 --subset <id> --engines chrome --k 3`.
Only its complete `l3_gate.json` is qualification evidence. Standalone probes
are debugging tools, not substitute gates.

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

`--l3-order reverse` on the normal runner reverses L3 task positions without
changing membership, k or gate policy. Non-L3 positions are preserved. Pure L3
serial runs also use ephemeral ports, allowing independent qualification runs
to coexist. `run_manifest.json:l3_policy` records isolation and attempt order.
The storage/popup pilot pair tests cookies, localStorage, IndexedDB, CacheStorage
and service workers across repeats and driver tasks, then verifies that an
owned popup shares that attempt's context.

A subset with an existing server state machine can call
`registry.sessions(backend)` once. The backend implements
`begin(session, episode_id, seed)`, `state(session)`,
`request(method, path, session, payload)`, and `discard(session)`.
The core still owns scope uniqueness, pending-write tracking, route boundaries,
and the grading endpoint. Backend receipts use the same identity/seed and
`events`/`orders`/`submissions` lists. No second HTTP mount mechanism is used.

L3 storage policy is recorded under `l3_policy.profiles` and each attempt's
`engine_provenance.l3_storage`. Pure L1/L2 keeps the pooled launch path.
Agent-browser records unknown hit state and requires explicit driver skips for
occlusion-dependent episodes. Optional `env.documents` targets are checked in
the navigation budget before input; incomplete fixture child bootstrap is infra.
`env.storage_isolation` requires a verified launch isolation method.

L3 episode bindings are independent of the frozen four-engine L1 binding
catalog. Every bound L3 path runs its existing native adapter and the same
HTTP/live endpoint identity gates, including optional active-set engines.
Legacy catalog availability cannot preempt an L3 engine/driver attempt.
L1/L2 retain catalog resolution and its existing unsupported-route behavior.

L3 MCP payloads additionally carry `expect_navigator_ua`, observed through
CDP on the runner-verified endpoint before episode execution. HTTP
`expect_ua` remains a separate strict check: HTTP metadata and the native
navigator string can differ. The MCP live evaluation must match the native
reference. Its reference trace is `binding_reference.jsonl`. If that read is
unavailable, the existing strict HTTP-UA reference remains in force. Legacy
MCP payloads and identity comparisons are unchanged.

The cdp-use native select path opens the observed select's popup with Space,
traverses its observed enabled options with Home/ArrowDown, and commits once
with Enter. It then observes the selected label within the same step deadline.
It never repeats the commit while a controlled framework field waits for its
server update; no DOM value setter or synthetic change event is used.

For L3 agent-browser pointer readiness, two consecutive native box reads use
the current snapshot ref within one poll. No earlier snapshot geometry is
reused: the pinned CLI can renumber refs after unrelated DOM mutations.
The hit observation stays unknown; occlusion-dependent episodes require an
explicit driver skip. No click is dispatched by readiness checks.

L3 input waits for native document initialization (`readyState=complete`).
Agent-browser reads current state through its CLI, while the other paths read
it through their native observed element identity. Keyboard readiness does
not inspect pointer geometry. This prevents enabled links from being activated
before deferred navigation handlers are installed; no URL is rewritten and
no dispatched input is repeated.
