# L3 feature results

`runs/l3_full_five_engine_v4/` completes **16,485 attempts** over 311 episodes,
1,099 driver bindings, five engines and k=3. Chrome passes **3,297/3,297** on
every bound path, with no oracle breaks. All 95 replay episodes have identical
server-state receipts across their three Chrome repeats per driver. The normal
gate and integrity audit pass.

| Engine | L3-a fixtures, 3/3 | L3-b frozen replay, 3/3 |
|---|---:|---:|
| Chrome for Testing 159 | 719/719 (100%) | 380/380 (100%) |
| Moli 1.1.31 | 469/718 (65.32%) | 264/380 (69.47%) |
| Lightpanda 1.0.7 | 330/718 (45.96%) | 157/380 (41.32%) |
| Obscura 0.2.9 | 182/716 (25.42%) | Unavailable |
| Kitesurf 0.0.1 on workerd | 123/715 (17.20%) | Unavailable |

L3-a combines Apps, MiniWoB and WebShop. L3-b requires a qualified offline
proxy and trust profile. The v4 measurement recorded missing profiles as
`unsupported/l3_replay_transport`. The separate lane report excludes these
unexercised bindings. The current runner classifies the same condition as
`infra/l3_replay_transport`. Other unsupported native operations remain
gradable failures.

[All 80 subset, driver and engine combinations](../evidence/l3-v4/report.md) ·
[Attempt outcomes](../evidence/l3-v4/attempts.csv) ·
[Evidence and engine digests](../evidence/l3-v4/evidence.json) ·
[Five-engine setup](ENGINES.md)

## Scope and interpretation

| Subset | Episodes | Bound driver tasks | Chrome attempts |
|---|---:|---:|---:|
| Apps, including six core controls | 76 | 163 | 489 |
| MiniWoB | 90 | 356 | 1,068 |
| WebShop | 50 | 200 | 600 |
| Frozen real-site replay | 95 | 380 | 1,140 |

The measured runner digest starts with `e229af91`. Drivers are cdp-use
1.4.5, agent-browser 0.31.1, chrome-devtools-mcp 1.6.0 and Playwright 1.61.1.
The active set pins Chrome 159.0.8154.59, Moli 1.1.31, Lightpanda 1.0.7,
Obscura 0.2.9 and Kitesurf 0.0.1+37751df86276. Findings below refer to these
specific binary/driver paths and frozen workflows.

Pass rate uses attempts in complete, gradable triples. **Pass^3 is the fraction
of those episode/driver triples passing all three repeats**, not the cube of
the attempt pass rate. A triple containing status `infra` is excluded; all raw
outcomes remain visible. Native `unsupported`, `timeout`, `fail` and `crash` outcomes count as nonpasses. Chrome is the qualification reference. Apps, MiniWoB, and
WebShop are graded on fixture-server receipts. Frozen replay additionally
requires the expected native observations and terminal URL. The read-only
arXiv listing uses a receipt issued on the entry document, so its observation
checks establish the task goal. Page rewards and performance are unscored.

The table records the first failed operation or unmet observation. Later
features in a workflow that stopped earlier are not inferred to have failed.
CDP means `cdp_use`; AB means `agent_browser`; MCP means `chrome_devtools_mcp`;
PW means `playwright`.

## Observed feature failures

| Feature/control | Engine/driver paths | Observed result |
|---|---|---|
| Native point hit-testing | Lightpanda/CDP, all four subsets | `DOM.getNodeForLocation` returns method-not-found. The 857 affected attempts are `unsupported/engine_unsupported/l3_oracle`. |
| Initial pointer interaction | Kitesurf/PW and AB in apps; Kitesurf/PW, AB and MCP in MiniWoB; Obscura/MCP in MiniWoB | Native clicks on `Dismiss onboarding` or `Start episode` time out. Subsequent workflow controls are not reached. |
| Native combobox selection | Moli/CDP and Kitesurf/CDP in apps | Selection times out on product category, assignee, attachment, hotel/fare, color or meeting controls: 180 Moli and 75 Kitesurf attempts. |
| Virtualized result regions | Lightpanda/PW; Kitesurf/CDP | PW scrolls time out on inventory, discussion, case and event regions. CDP event-region scrolling or subsequent virtualized item clicks time out. |
| Core virtual-list observations and scrolling | Moli/MCP; Lightpanda/MCP and AB; Obscura/AB, CDP and MCP; Kitesurf/AB | MCP reports no keyboard-scroll progress on Moli and Lightpanda. Obscura AB/CDP scrolls time out. Initial `Process ticket 1` is absent in Obscura/MCP, Kitesurf/AB and one Lightpanda/AB repeat. |
| EventSource readiness | Obscura/PW, CDP and AB in apps | `Live sync ready` is not observed: 210 PW, 180 CDP and 30 AB attempts. Inspected failed inventory state has no registered SSE channel. |
| Popup and tab lifecycle | Moli/PW; Lightpanda/PW and Kitesurf/CDP in apps | Moli tab-title enumeration returns a closed-page/context error in 61 attempts. Work-account popup selection times out in 30 attempts on each of the other two paths. |
| Shadow-slot and ARIA-owned controls | Lightpanda/PW and MCP; Obscura/PW; Moli, Obscura and Kitesurf on CDP/MCP | PW times out on `Slot`. CDP/MCP paths stop on the ARIA-order control's expected `Ack owns-last`; Obscura/MCP instead stops at the initial `Buy: tea` click. |
| Frame-local input | Lightpanda/AB; Obscura/PW | Cross-origin submit times out on Lightpanda/AB. Same-origin frame textbox fill times out on Obscura/PW. Separate bootstrap exclusions are listed below. |
| Clean-profile bootstrap control | Lightpanda, Obscura and Kitesurf, all four paths | `Clean profile` is not observed. Every launch has verified fresh storage configuration; these timeouts do not establish a storage leak. |
| Calendar/date controls | Lightpanda/PW in apps | Date-button clicks time out in calendar/travel workflows; the later form and commit steps are not reached in those attempts. |
| Inbox and tab-contained controls | Moli/all four; Lightpanda/AB, MCP and PW; Obscura/AB, CDP and PW; Kitesurf/CDP | MiniWoB stops at inbox-search, food/reply/forward buttons or tab/search-result links. Moli/CDP resolves `Search inbox` with zero-width native geometry and false hit/visibility. Kitesurf/CDP also stops at form `Yes` clicks. |
| Autocomplete options and keyboard slider focus | Obscura/AB and CDP | Option clicks time out in 42 attempts per path; slider `press` readiness times out in six attempts per path. |
| Box-model response decoding | Obscura/AB | 48 MiniWoB link actions fail because the pinned CLI rejects a floating-point `DOM.getBoxModel` field where its decoder expects `i64`. |
| WebShop search inputs | Kitesurf/AB and MCP; Lightpanda/MCP; Obscura/AB, CDP and MCP | Search fill or search-button click times out before product selection. Lightpanda/CDP is separately blocked by native point hit-testing. |
| WebShop product and feature controls | Moli/CDP; Kitesurf/CDP; Lightpanda/PW | Product-link or feature/option-button clicks time out in 138 Moli/CDP and 150 Kitesurf/CDP attempts. Lightpanda/PW stops at `Record matching features` in three attempts. |
| Completed food-order outcome | Lightpanda/AB | Two MiniWoB food-order episodes complete native steps but fail the server goal in all three repeats: six semantic state failures. |
| Offline replay proxy/trust launch | Obscura and Kitesurf, all four paths | The harness records 1,140 `unsupported` attempts per engine before driver execution because the registered launch configurations lack qualified proxy and trust settings. The v4 score counts those rows as nonpasses. All archives are present. |
| Frozen 3DM initial observation/readiness | Moli, all four paths | Twelve attempts terminate with SIGABRT, three per path. Traces fail during document/snapshot or element-readiness acquisition before keyboard dispatch. No keyboard-input cause is inferred. |
| Native role/name uniqueness | Lightpanda, all four paths, frozen NetEase workflow | The requested link resolves ambiguously, producing 12 semantic failures. Native paths expose multiple matches for the same role/name. |
| Archived document and target lifecycle | Moli/CDP and MCP | Six initial-navigation timeouts occur on Wikipedia workflows. Later CDP AX reads report that a frame does not belong to the target; MCP tab enumeration and a CDP key command also report navigation-changing-document errors. |
| Archived model search and combobox input | Moli/CDP, MCP and PW; Moli/AB; Lightpanda/all four | Moli fill operations time out on captured Hugging Face comboboxes; AB instead stops at the later model-result button. Lightpanda stops on the initial model-search button. |
| Archived link activation | Moli/all four; Lightpanda/all four | Wikipedia, quotes and news workflows have link-readiness or follow-up navigation timeouts. Lightpanda's frozen 3DM keyboard-activation steps time out before completion on all four paths. |
| Captured heading, select and popup goals | Lightpanda/AB, MCP and PW; Lightpanda/CDP for a popup; Moli/AB, MCP and PW | Lightpanda misses Python-documentation headings and quotes select goals; AB reports an absent/ambiguous select option. Captured popup titles time out on Lightpanda paths and Moli/AB, while Moli/MCP reports the lifecycle error above. Moli/PW also misses selected documentation/comment follow-up goals. |
| Captured terminal navigation | Moli/AB, Wikipedia AI workflow | All three repeats complete native steps but finish at `Computer_science` instead of the captured `Artificial_intelligence` URL; the expected terminal document receipt also fails. |

## Bootstrap exclusions and successful receipts with observation breaks

There are **27 `infra/l3_navigate` attempts**, all in the known-child-document
bootstrap of the core frame episode: Moli/CDP, Lightpanda/CDP, Obscura/AB,
CDP and MCP, and Kitesurf/all four paths. These nine triples are excluded from
candidate denominators. Those candidate attempts did not reach the child-document
controls. There are no missing rows or grading-state retrieval infra faults.

Separately, **426 MiniWoB passes retain a terminal `Outcome recorded`
observation timeout**: Lightpanda/MCP 216, Obscura/AB 93 and Obscura/CDP 117.
Their validated server receipts pass. Chrome has none.

## Failure attribution and performance

The v4 ledger contains these raw failure counts.

| Status | Failure class / origin | Attempts |
|---|---|---:|
| unsupported | engine_unsupported / l3_oracle | 857 |
| unsupported | engine_unsupported / l3_replay_transport | 2,280 |
| timeout | timeout / l3_oracle | 5,202 |
| timeout | timeout / l3_navigate | 6 |
| fail | cdp_semantic / l3_oracle | 155 |
| fail | cdp_semantic / l3_state | 9 |
| crash | infra / engine_process | 12 |
| infra | infra / l3_navigate | 27 |

The 12 process crashes remain scored nonpasses despite their failure class
being `infra`; exclusion is determined by status `infra`. Fifteen Moli replay
artifacts record an error reading the final URL. Nine already report an oracle
step failure, and six report an engine crash.

The run uses 24 workers and completes in 4:02:19. Oracle wall time covers native
navigation and DSL execution, excluding engine launch. Attempt duration and
harness overhead are separately labelled. Per-step latency, peak PSS, memory
curves and crash-rate columns are unscored. Concurrent memory measurements do
not constitute calibrated resource comparisons.

## Qualification scope and verification

All ten shop AB bindings carry the same documented iframe-teardown lifecycle
skip across engines. The misrecorded MiniLM autocomplete episode is excluded
uniformly pending recapture. Existing driver skips remain explicit. The
[status and reproduction commands](STATUS.md) distinguish the historical
Phase A/B scopes and diagnostic runs from this complete final measurement.
No rows from those runs enter the final report.

The [reproduction guide](STATUS.md) describes the archived measurement and the
[240-attempt smoke run](../evidence/l3-smoke/report.md) on the publication branch.
Only the latter uses the updated launch configuration and grading diagnostics.
