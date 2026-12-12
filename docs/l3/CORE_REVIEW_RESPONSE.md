# Independent core review response

The core integration review covered 21 findings.

| Finding | Integrated resolution | Verification |
|---|---|---|
| 1 | Failed receipts with oracle breaks carry `timeout/timeout/l3_oracle`, or `l3_navigate` for navigation. Other navigation failures use the navigation class. Completed solvers with failed state checks keep `cdp_semantic/l3_state`; state transport faults stay infra. | `test_l3_review.py`, adapter integration tests |
| 2 | Perf wall time is oracle time; attempt duration and harness overhead have separate fields and columns. | Perf regression and run artifacts |
| 3 | Core virtual-list episode exercises `observe`, `assert_observed`, and scrolling down/up through all four paths. Phase A's six core episodes do not cover framework DOM, SSE/WebSocket, slow endpoints or network races. These dimensions require the apps subset before broader claims. | Core Chrome pilot, final integration gate |
| 4 | Agent-browser reports hit as unknown. The occlusion-dependent controls episode explicitly skips that driver because the pinned CLI has no native hit observation. Native covered-click refusals remain a guard, with no claim of observed hit-testing. | Episode skip, driver hooks, core gate |
| 5 | Every engine receives a fresh process and HOME/XDG/temp directories. Chrome uses user-data-dir, Moli profile/cache dirs, Obscura storage-dir, and Lightpanda a cache dir and fresh cwd. The pinned Kitesurf launcher changes cwd to immutable assets; its workerd config has no persistent storage service. Its mutable storage is process-local, with a fresh HOME/XDG/temp environment. Per-engine policy and actual launch receipts are recorded. Unverified isolation methods are explicitly unsupported for marked storage episodes. | Five-engine fake persistent-storage regression; actual pinned launch probe under `runs/l3_storage_launch_probe/` |
| 6 | Any selection containing L3 uses ephemeral ports, including mixed serial selections. Exclusive OS file leases prevent two workers/processes choosing the same free port; Linux listener inodes must belong to the launched engine tree. Qualification rejects shared Chrome endpoints. Pure L1/L2 retains its fixed-port default. | Cross-process lease, occupied-endpoint, duplicate-gate regressions; all five real engines verified under `runs/l3_storage_port_probe/` |
| 7 | Archive/data hashes stream in chunks and cache by resolved path/mtime/size. Selected manifest roots are threaded through manifest and attempt preflight. | Cache invalidation and external-root tests |
| 8 | A positive witnessing check must have nonempty `where`. An unregistered state handler cannot use field-free checks at preflight. | Validation and unregistered-handler regressions |
| 9 | External owning-checkout resolution is L3-only, documented in RUNNING; missing relative targets fail closed. L1/L2 retains repository-relative resolution. | External-set and legacy regressions |
| 10 | FixtureServer creates/imports the L3 registry lazily; legacy routes do not access it. | Broken subset import cannot break favicon/legacy serving |
| 11 | Bad L3 registries append errors and skip only L3 validation. Legacy tasks and their errors remain visible. | All 1,928 legacy tasks remain resolved with a broken L3 registry |
| 12 | Dataset version test accepts semver or the authorized `0.5.0-exp` exception. | Versioning tests |
| 13 | The L3 grader snapshots the same server-owned store in-process after bounded write settling, sharing the delivery deadline. Browser-facing HTTP scheduling cannot erase committed receipts. The inspection endpoint keeps bounded `settle_ms`; L1/L2 keeps HTTP grading. | Exact HTTP-committed snapshot, unsettled-write and missing-store regressions; legacy byte guard |
| 14 | L3 starts a second fixture listener on `::1` at the same port. The frame pilot requires both known child documents through native observations before actions; incomplete bootstrap is infra at navigation. L1/L2 starts only its original IPv4 listener. | IPv4/IPv6 identity regression and four-driver frame Chrome gate |
| 15 | Missing pinned Playwright YAML bundle emits infra with installed version. | Pinned module-resolution and simulated missing-module test |
| 16 | validate_task takes the explicit bench root, supplied from manifest_path.parent. | Nonstandard task depth regression |
| 17 | STATUS identifies historical core artifacts as local to the original workbench and gives integration regeneration commands. Integration evidence remains under runs as requested. | STATUS and phase run manifests |
| 18 | Isolation b explicitly states it exists solely for order independence. | Episode description |
| 19 | No sleep immediately before final delivery-grace returns. | Short-budget regressions |
| 20 | Playwright oracle omits unavailable CDP counters. | Adapter output and persisted L3 rows |
| 21 | Completed sessions, including subset backend state, are discarded after exact grading snapshots are saved. Traces retain resolved identities plus observation digests/sizes/poll counts. | Exact-state/discard and oracle trace regressions |

`tools/l3_legacy_guard.py` compares all 1,928 task expansions, 23,136 synthetic
legacy rows, scores, scorecard, and the legacy four-engine report to the frozen
baseline. This is a byte-compatibility check, not engine performance evidence.
MiniWoB's retained smoke tools are documented development diagnostics under
`tools/`; they cannot emit Chrome qualification evidence. WebShop has no
standalone verifier or alternate mount implementation.

Replay integration keeps a single frame-aware native serializer per path.
Archive parsing shares the streamed digest cache and a parsed-object cache
keyed by path/mtime/size. Explicit roots cover preflight, driver gold binding
and grading, with an external-root regression. Historical recorder hashes
use the bundled checksum-pinned sources for acquisition. The unused hover DSL op is removed.
Keyboard activation records its input modality and does not claim pointer
hit testing or require stationary geometry. Read-only stale-frame retries
never repeat input. See the normal-runner phase gates in STATUS.md.

Native JSON-RPC/CDP method-not-found code `-32601` is attributed to
`unsupported/engine_unsupported` at the original oracle/connect origin. This
is exercised by the pinned Lightpanda transport pilot; missing-node errors
remain semantic failures.

Agent-browser stability uses two consecutive native `get box` observations
against the current snapshot ref, within the same actionability poll. Native
refs may be renumbered by unrelated DOM mutations between snapshots. The
check carries no geometry across snapshots or targets, does not dispatch
input, and retains unknown hit status and explicit occlusion skips. This
repairs the NetEase readiness failure exposed by the 48-worker Phase B run.

The integrated qualification runs use the pinned package's native
agent-browser CLI through the existing AB_BIN setting. This removes the npm
Node shim between focus and key commands without changing the driver version,
commands, inputs, observation surface or legacy defaults. A supplementary
execution_environment.json records its exact path and digest for each run.

All native paths require an observed complete document before input. A
CCTV frozen tracking script attaches its URL handler during initialization;
enabled links could otherwise navigate before that handler exists. Readiness
uses current native document state, not an arbitrary delay or a URL/query
fallback. Keyboard checks read document state without pointer geometry.
Missing state is never assumed complete. Stale identity reads still refresh
observations only. The native CLI's future-load wait is not retained.

The L3 CDP initial-navigation guard observes the requested origin/path and a
complete document in its newly created target. SPA initialization may add a
search query through history.replaceState before that first complete-document
read. Requiring the original entire query made readiness depend on timing.
The exact Page.navigate input is unchanged and sent once; requested/observed
URLs plus native frame/loader IDs are recorded. L1/L2 retains its original
exact-query guard. No alternate URL or query is navigated.

Quoted native Domain.method not-found messages are also classified as
unsupported when a driver wrapper omits the numeric -32601 code; missing
node identities remain semantic failures.

Native CDP frame navigation/detach invalidates pending snapshot reads.
Idempotent iframe domain setup is cancelled only when that session or its
parent detaches; it is not cancelled by normal navigation/enable events.
One subtree-pruning implementation handles both detach events and explicit
missing-session replies. Live, unresponsive calls retain the full enclosing
step budget. No input call is retried. Request-start/lifecycle diagnostics
are L3-only; legacy adapter trace output is unchanged.

Mount path normalization preserves directory trailing slashes. The apps
integration's alias normalization had turned WebShop's post/form redirect
into an unowned path, producing a 404 after a valid server search receipt.
The regression follows a real form POST through its 303 redirect and checks
the resulting acknowledgement, including normalized directory aliases.
Traversal normalization and app source denials remain covered. The corrected
two-episode WebShop pilot passes 24/24 on all four paths.

Playwright scrolls the observed control's native iframe ancestors from the
outer frame inward before waiting for the child control's stable geometry.
An offscreen OOPIF can stop animation callbacks required by native scroll
readiness. The former 120 ms cancellation loop and a full-budget child-only
scroll both reproduced the timeout. Native ancestor scrolling passes the
24/24 mixed-driver payment pilot. Ancestors come from ownerFrame/frameElement,
with no selectors, page-state mutations or synthetic scrolls. Readiness errors
remain in the resolved trace instead of disappearing during polling.

Native main-frame reselection did not resolve the terminal agent-browser
snapshot hang after a shop payment iframe is removed. Phase B v6 passes
3,339/3,339 server-state grades, but four successful shop attempts retain a
terminal observation break. Valid positive receipts still remain pass as
required by the grading contract. All ten shop workflows carry the same
explicit agent-browser skip; Playwright and CDP remain bound. The ineffective
universal frame-reset command is removed. Final five-engine qualification
passes all 3,297 Chrome attempts on the 1,099 remaining bindings in the same
run, after the separately documented replay task exclusion. Final evidence
and feature findings are linked from [STATUS.md](STATUS.md) and
[RESULTS.md](RESULTS.md).

A missing/destroyed native execution context during agent-browser's read-only
document/snapshot observation returns an empty pending observation, then
refreshes within the original step budget. Native input errors remain errors;
this path never retries a click, fill, select or key. Tests cover context
recovery and propagation of the same error after an attempted click.

The CDP serializer refreshes its native DOM once when a newer AX tree names
interactive/goal-bearing backend IDs absent from the first DOM read. It
retains the DOM-identity filter after refresh, including genuinely absent old
AX nodes; assert_observed is not turned into wait_for. Native pseudo-elements
are included in the same DOM traversal. This handles hydration between the
sequential native reads without adding selectors or page-side input.

CDP pointer readiness compares two consecutive native geometry/hit reads on
the current observed backend identity. It does not require a second full
DOM/AX snapshot or reuse historical boxes. Native subtree text is memoized
within one serialization while preserving its content. This removes the
quadratic name traversal exposed by large Wikipedia pages, without raising
step deadlines or repeating input.
