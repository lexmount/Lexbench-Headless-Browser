> Integration note: the acceptance records below come from the replay worktree.
> They preserve acquisition provenance. Current integrated qualification is the
> normal four-subset runner gate described in STATUS.md and runs/. The retained
> tools/l3_replay/qualify.py is a development index, not qualification evidence.

# Frozen real-site replay

`l3.real_replay` records real sites with pinned Chrome, keeps the captures
locally, and runs one role/name oracle through all four L3 driver paths. The
repository contains recipes, episode definitions, provenance and checksums.
Captured HTML, JavaScript, CSS, responses, cookies, screenshots and observations
stay in gitignored `build_artifacts/l3_archives/` or `runs/`.

The prior HN mirror contains third-party stories and comments. Its HTML was
not copied. `rr_hn_top_story_comments` records a new live path instead. The
eight synthetic capability mirrors belong outside this subset. The prior
99 headline tasks were driver expansions, rather than 99 independent chains;
the imported source ledger is `config/l3_replay/prior_sources.json`.

## Qualification and coverage

**95 active episodes / 380 driver bindings / 1,140 Chrome trials** across **13 sites**.
The language split is 83 English and 12 Chinese. Qualification requires identical
server-state SHA-256 across the three repeats and every bound driver. 24 recipe
cases are excluded with reasons. The current integrated gate is recorded in STATUS.md.

The source breakdown is 4 prior WARC workflows, 13 prior server-rendered snapshot
workflows, 1 fresh HN mirror replacement, and 77 additional goal instances in those
families. The ledger covers all twelve executable prior WARC paths; the thirteenth WARC
config was a duplicate judge-only variant. Blocked or defective originals are explicitly
excluded, not counted as retained.

The corpus gate is Chrome k=3 on **every bound driver**. Any failed trial disqualifies
the whole episode; there are no Chrome waivers. All included episodes bind
`cdp_use`, `agent_browser`, `chrome_devtools_mcp` and `playwright`.
`config/l3_replay/qualification.json` pins the spec, recipe and archive digests
to the complete passing triples. State hashes must agree across all three
trials and all four drivers. Latency and ungraded background-request counts
can vary; neither enters the deterministic state receipt.

The qualification tool accepts runs in chronological order and uses the latest
matching complete selection, including its failures. It cannot choose an older
passing matrix over a newer failing one. This acceptance also supplies
`--mcp-observation-run` evidence: three current MCP observations must match the
complete four-driver state hash. That check supplements the full episode gate.

| Site | Episodes | English / Chinese | Native actions / all steps | Interaction share |
|---|---:|---:|---:|---:|
| 163 News | 1 | 0 / 1 | 2 / 5 | 40.0% |
| 3DM | 1 | 0 / 1 | 4 / 7 | 57.1% |
| arXiv | 1 | 1 / 0 | 0 / 4 | 0.0% |
| Books to Scrape | 25 | 25 / 0 | 47 / 122 | 38.5% |
| CCTV | 1 | 0 / 1 | 3 / 6 | 50.0% |
| Gamersky | 1 | 0 / 1 | 2 / 5 | 40.0% |
| Hacker News | 6 | 6 / 0 | 10 / 28 | 35.7% |
| Hugging Face | 4 | 4 / 0 | 12 / 24 | 50.0% |
| Python docs | 27 | 21 / 6 | 39 / 120 | 32.5% |
| Quotes to Scrape | 16 | 16 / 0 | 30 / 78 | 38.5% |
| Sina Finance | 1 | 0 / 1 | 2 / 5 | 40.0% |
| English Wikipedia | 10 | 10 / 0 | 10 / 40 | 25.0% |
| Xinhua | 1 | 0 / 1 | 4 / 7 | 57.1% |
| **Total** | **95** | **83 / 12** | **165 / 451** | **36.6%** |

Interaction share counts native actions and tab selection. No active episode
uses a hover DSL operation; that unused runtime operation is removed. The table includes the implicit entry navigation in its step
denominator. Oracle-only counts are also recorded in the coverage receipt.
These condensed role oracles combine the prior selector/read/evaluate helper
steps, so their density is not directly comparable to the prior 21.1% metric.
Additional cases vary category/product, tag/author, documentation topic and
model/dataset search goals. They share workflow families; they do not add
that many independent browser capabilities or sites.

## Transport

```mermaid
flowchart LR
  D[Four native driver paths] --> E[Engine launched by harness]
  E --> P[Fixture-owned loopback HTTP proxy]
  P --> A[SHA-256-verified local archive]
  P --> R[Harness request receipt]
  E --> O[Native step goals and final URL]
  R --> G[Python grader]
  O --> G
```

`runner/l3_replay.py` owns the exact matcher and HTTP(S) proxy. Each attempt
gets a separate listener and fresh browser process/profile; fixture shutdown
owns cleanup. CONNECT terminates TLS locally using a temporary certificate.
The proxy has no upstream forwarding code. HTTP(S) misses close the connection
and appear in per-attempt `replay.json`, including method, URL, destination and
request-body digest. There is no path/query fallback or URL rewriting.

The request key is the exact method, full URL and SHA-256 of request bytes
(including POST bodies). Redirects remain recorded 3xx responses with Location
and empty bodies. Stored bodies are decoded bytes. Serving strips
content-encoding, content-length, transfer-encoding and hop-by-hop headers,
sets the actual body length, and keeps the first line of duplicate headers.
Valid UTF-8 HTML without an HTTP charset gets `charset=utf-8`, preserving the
prior repair for stale GB2312 meta declarations. Non-UTF-8 bodies and explicit
HTTP charsets are preserved.

Recording retains the first representation of a request key. Later live
variants have their hashes retained as private diagnostics. A variant that
changes a required goal cannot qualify through the replay gate. Images,
fonts, media, octet-stream responses and external Google font styles are
omitted. Same-site styles, scripts and XHR/fetch responses remain executable.
This measures DOM interaction rather than pixel fidelity. Streaming responses
and service-worker-dependent flows are not a general site-mirroring feature.

No replay driver installs `page.route`, CDP Fetch interception, a service
worker, a clock shim or a page-side grader. The recorder uses Playwright
routing solely to enforce live navigation robots policy; that code is absent
from the replay launch and adapters.

| Engine | Replay launch configuration |
|---|---|
| Chrome 159 | `--proxy-server=<loopback>`, loopback bypass, temporary certificate SPKI pin; existing DNS blackhole retained. `--window-size=1280,987` yields the recorder's 1280×900 content viewport on this pin. |
| Moli 1.1.31 | `--http-proxy <loopback> --ca-cert <temporary.pem> --insecure-disable-tls-host-verification`; proxy-side URLs retain their original hosts. |
| Lightpanda 1.0.7 | The same native proxy/CA/hostname-verification flags, confirmed in `serve --help`. |
| Obscura 0.2.9 | Unsupported: `serve --proxy` exists, but the registered launch exposes no qualified CA/SPKI trust configuration for the local HTTPS leaf. |
| Local Kitesurf | Unsupported for this launch profile: the pinned launcher has no verified per-attempt HTTP(S) proxy/trust configuration. No Fetch interception fallback is installed. |

Profiles missing the required transport return `infra/l3_replay_transport`
before the driver runs. Missing or mismatching archives take precedence and
return `infra/l3_archive`. See [the v4 reporting policy](RESULTS.md) for
historical rows.

## Grading and archive integrity

Every episode references an `archive_id`, exact SHA-256, relative archive file
and recipe. Preflight checks bytes, archive format, recipe digest, recorder pin,
gold bindings and recorded step equality. Missing, corrupt, mismatching or
unprepared archives are `infra`; there is no live fallback.

Dynamic accessible names are stored privately in the checksummed archive.
Public steps use `{{gold:name_0}}` bindings, resolved before the driver starts.
Each target is then found in a fresh native observation by exact role/name
and optional ordinal. The script never substitutes a CSS fallback. The
cdp-use serializer walks AX child order. All native paths flatten Unicode
whitespace consistently; MCP reads its native structured AX tree, retaining literal
quotes, backslashes and multiline names, and the pinned Playwright YAML parser accepts
YAML-quoted rows. CDP reobserves a detached identity only before input dispatch.
Native pointer actions wait for hit-testable geometry without clicking through
an overlay.

The fixture server produces a positive receipt for the recorded document
request: URL, method and body hash. A form goal therefore requires the
recorded POST bytes, rather than merely revisiting a URL. An SPA may use its
archived entry document as this receipt. The harness separately requires all
native steps, the frozen accessible goal and the observed final URL. URLs are
read through each driver. MCP uses the structured selected-page URL from its
native page list; L3 enables the pinned server's structured-content flag.
Fragments are excluded from HTTP URL comparison.
Pages cannot append replay receipts or declare success. No LLM judge or
in-page reward participates in grading.

Only the expected receipt enters deterministic server state. Other requests,
redirects, aborts and live-response variants remain diagnostics. This avoids
grading Chrome background traffic or timing-dependent analytics. The run
manifest and every attempt retain the expected and actual archive digests.

## Recording and running

Use the Node and Python dependencies in [README.md](README.md), plus OpenSSL
for the local TLS certificate. Select binaries with `LEXBENCH_ENGINE_SET`;
no engine directory or `ENGINE_DEFS` edit is needed. The local acceptance set
is `runs/replay_engine_set.json`, pointing read-only at Chrome for Testing
159.0.8154.59 in the main checkout, SHA-256
`e357836ae85a62af3f1c6fcbfaed34d3542b337119ed9d98f8ea060ae14c8636`.

```bash
export PATH="$PWD/.venv/bin:$PATH"
export LEXBENCH_ENGINE_SET=$PWD/build_artifacts/active-set.json
python -m tools.l3_replay.rebuild \
  config/l3_replay/recipes/rr_quotes_author_filter.json --freeze
python -m runner.run run --subset l3.real_replay --engines chrome --k 3 \
  --jobs 1 --seed l3-replay --run-id replay_chrome_gate
python -m tools.l3_replay.qualify runs/replay_chrome_gate \
  --write config/l3_replay/qualification.json
python -m runner.run validate
python -m pytest -q
```

Recipes pin Chrome's binary digest/version and the recorder's source digest.
The [recorder registry](../../config/l3_replay/recorder_pins.json) lists the
original source digests. The rebuild command verifies the bundled sources,
assembles the matching recorder in a temporary directory and applies the
current episode schema before publishing a candidate. This works in shallow
checkouts. Recording verifies the Playwright package pin, observes targets natively,
keeps original navigation/popup behavior and records the resulting responses.
CSS in a recording recipe is authoring-time discovery, not a replay target.
The UTF-8 site registry preserves the prior robots and anti-bot notes. Current
robots rules are checked, including wildcard/end-anchor and longest-Allow
handling. A challenge or robots transport/rate-limit failure stops further
captures of that site in a batch. There is no CAPTCHA bypass or login flow.

`--replace` explicitly permits recapturing an existing local archive.
`--freeze` writes a candidate episode with its new checksum; it does **not**
certify the Chrome gate. Run qualification before committing that episode.
`tools.l3_replay.batch` records different sites concurrently and serializes
recipes within a site. Keep browser qualification and pytest separate from
capture load, especially tests that measure process cleanup deadlines.

Live sites change. A later capture can produce different bytes even with the
same pinned tool. Existing specs reject those bytes. A replacement requires
an explicit new checksum and a complete Chrome gate, rather than silently
changing a frozen environment. A fresh clone with no private archives
validates normally, but replay attempts remain infrastructure results until
matching archives are available.

## Exclusions and retained limitations

`config/l3_replay/exclusions.json` records every recipe without a shipped
episode, including live access failures and Chrome task defects. Source
recipes remain reviewable. The imported ledger also records deduplicated
judge-only variants, the history flow outside the core DSL, and the HN mirror
conversion. There are no live-only scored tasks.

Current robots policy/rate limits or live challenges exclude arXiv search, CNR, Chinese
Wikipedia and the PyPI family. Douban reached its author page but did not expose the
required other-work list within the native recording budget. The essential Chinanews
list URL changes with the minute and cannot satisfy exact matching at another time.
GitHub hydration and Guancha tab/heading defects failed the Chrome matrix. A new HN
profile recipe had no required comment-author target at capture time. The book-cover,
native Enter, HN timestamp, Hub query-readiness and active-tag-link repairs remain
explicit in recipe notes. Three additional Hub instances remained unstable after their
readiness repair and are excluded as whole episodes. The integrated five-engine
run also exposed rr_hf_model_minilm: its wait target is the default suggestion
unsloth/Qwen4-35B-A3B-GGUF, while the exact query response contains MiniLM results.
Two of three Chrome CDP repeats waited 15 seconds for a suggestion that disappears
when the query result arrives. Both requests were archive hits (HTTP 200). The
episode is excluded uniformly pending recapture with a query-specific native
wait; the frozen archive is unchanged. No blocked site is bypassed, and no
failed Chrome binding is waived.

Archives cover one recipe path rather than arbitrary browsing. Exact matching
deliberately aborts volatile uncaptured URLs and content-negotiated variants;
the Chrome gate determines whether any are essential. Visual assets and
uncaptured live services can change layout or background activity. Any effect
on a required native goal disqualifies the episode. The coverage table makes
the concentration in documentation and public scraping sandboxes explicit.

## Historical subset acceptance evidence

These records describe the earlier 96-episode author-worktree scope. They are
acquisition history, not current integrated qualification. The integrated run
excludes MiniLM for the timing-dependent prerequisite below.

| Qualification source | Retained episodes | Passing trials used |
|---|---:|---:|
| Broad matrix (partial run) | 86 | 1,032 |
| Hub readiness repair | 1 | 12 |
| Active tag goals | 5 | 60 |
| FAQ and Wikipedia | 2 | 24 |
| Sina native URL observation | 1 | 12 |
| Result delivery recheck | 1 | 12 |
| **Total** | **96** | **1,152** |

The broad matrix logged 1,187 of 1,188 attempts before a Chrome startup
readiness error. Its postprocessing receipt
records standard core aggregation of the observed rows, with native outcomes
and state unchanged and no invented trial. The incomplete Chinese FAQ episode
received a fresh full four-driver matrix. Eleven defective recipes were
changed and recaptured; only complete triples matching current digests count.
The Sina final-URL observation was repaired through native MCP metadata and
verified in a fresh full matrix.

The current MCP observation matrix
ran 288 trials: 287 passed and one large result was truncated during adapter
shutdown. The L3 adapter now awaits stdout flush, covered by a slow-consumer
pipe test. The affected 163 News episode received a fresh **12/12**
full gate. Every retained episode
has three current MCP observations matching its complete four-driver state
hash. The partial driver check supplements the full episode gate.

Recompute this acceptance receipt from the local evidence, in chronological
order, with:

```bash
python -m tools.l3_replay.qualify \
  runs/l3_replay_final_chrome \
  runs/l3_replay_reactive_chrome \
  runs/l3_replay_quote_goals_chrome \
  runs/l3_replay_keyboard_chrome \
  runs/l3_replay_sina_native_metadata_chrome \
  runs/l3_replay_mcp_delivery_chrome \
  --mcp-observation-run runs/l3_replay_mcp_observation_chrome \
  --mcp-observation-run runs/l3_replay_mcp_delivery_chrome \
  --write config/l3_replay/qualification.json
```

Live capture receipts are `runs/replay_locked_capture.json`,
`runs/replay_repairs_capture.json`, `runs/replay_last_capture.json`,
`runs/replay_reactive_fix_capture.json` and `runs/replay_quote_fix_capture.json`,
plus the Sina and Wikipedia keyboard capture logs. All response bodies remain
private.

Validation and
full pytest are green: **799 passed,
11 skipped**. The checked-in [qualification receipt](../../config/l3_replay/qualification.json)
and [coverage receipt](../../config/l3_replay/coverage.json) contain no page content.

Unit tests in `test/test_l3_replay.py` cover recipe/pin parsing, exact request
matching, redirects, header/charset repair, HTTP and CONNECT/TLS serving,
archive/provenance infrastructure failures, native goal/URL grading, schema
validation and qualification integrity without engine binaries. Oracle
regressions cover YAML-quoted names, AX order, whitespace, stale frame reads and native
scroll settling, structured native URL metadata and slow-pipe output delivery.
L1/L2 compatibility is checked against integration baseline `905da18`; see
STATUS.md and the byte-for-byte legacy guard receipts under runs/.
