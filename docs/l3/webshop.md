# Frozen WebShop comparison episodes

WebShop is served and graded by the core L3 runner. There are 50 episodes in
`tasks/L3/webshop/`, each bound to cdp-use, agent-browser, Chrome DevTools MCP,
and Playwright. Each oracle observes the current driver surface, resolves an
exact role and accessible name, and acts through that driver. There is no
model, selector fallback, or browser-script action in an episode.

## Acquired catalog

Merchant product text is not included in the current source tree. The pinned
acquisition recipe is `tools/l3_webshop/fetch_catalog.py`. It writes only to
this checkout's gitignored `build_artifacts/l3_data/webshop/`; shared engine
artifacts are never modified. Serving and scoring make no outbound requests.

```bash
python3 tools/l3_webshop/fetch_catalog.py
python3 tools/l3_webshop/fetch_catalog.py --check
python3 tools/l3_webshop_episodes.py --check
```

The acquisition pins [Princeton WebShop software](https://github.com/princeton-nlp/WebShop/tree/64fa2a5c15c7daa698b9ac93f5bb5437b634c9bd)
and the [small-data mirror revision](https://huggingface.co/datasets/HongbangYuan/webshop/tree/0129d4a81dbdb827e76afd20a1e2c38b61098613).
The source filenames, revision URLs and full checksums are recorded in
`fixtures/l3/webshop/data/provenance.json` and the normalizer. Both downloads
must match before normalization. There is no live or unpinned fallback.

| Input | SHA-256 |
|---|---|
| `items_shuffle_1000.json` | `30a4765c3a327af72d9a9a95a6b2486d516f0fa1d3ecd83681901ce82a21b269` |
| `items_ins_v2_1000.json` | `f88a36314a397b53b3d9c3fa5878e5f7b26d35019a51ec83fbedeca61a948f6f` |
| Normalized `products.json` | `f5ccad0bb5ca5b94ea61329d525dcd13ef67cbdfe478151a670cd99aaa5eaf7e` |

The normalized catalog is byte-identical to the previous 1,000-product
subset. NFKC/whitespace normalization, sorted ASINs, midpoint prices rounded
half up to cents, lowercase options, missing-price fallback, and disabled
reviews remain deterministic. `products.sha256` records the resulting digest
beside the local data. The committed selection manifest contains product ids
and hashes, plus candidate ids/hashes and a goal hash for each episode.
Goals and their instructions are materialized from verified data at runtime;
no descriptions, merchant titles, attributes, or option values are copied
into committed goals or specs. Oracle control names are our product-id labels
and numbered option choices; each numbered choice is displayed beside its
original value. Search terms are short generic taxonomy terms.

Each spec declares the exact catalog digest and acquisition recipe in
`env.data`. Core preflight verifies the digest before creating its session.
Missing, unreadable, mismatched or escaping data yields `infra`, with no
browser actions or successful order. Run manifests record expected and actual
data digests. `validate` and pytest require neither downloads nor engines.

WebShop's software and local missing-image asset retain their MIT notice in
`fixtures/l3/webshop/LICENSE.MIT` and `THIRD_PARTY_NOTICES.md`. That software
license is not asserted to grant rights to merchant content. No merchant
photographs, reviews, demonstrations or model weights are redistributed.

## Consequential workflow

Episodes have 28–34 steps, including a final confirmation observation. There
are 20 fashion, 10 beauty, 8 garden, 8 electronics and 4 grocery goals. The
instruction requests feature and option constraints and a price ceiling,
identifies three candidates to compare, and does not name a winning product.

1. Search and apply category and price filters. Filters change the result set
   and are required when recording comparisons.
2. Open each candidate, inspect its feature details, and record whether its
   features satisfy the instruction. An incorrect assessment is rejected.
3. Select its actual option values and check the configuration's availability.
   Changing a selection invalidates that check. Inventory is an explicitly
   synthetic, frozen local policy; the first candidate is out of stock.
4. Add the checked candidate to a server-owned comparison sheet. Another
   candidate fails the feature constraints. The qualifying candidate requires
   navigating to page 2, 3 or 4. The sheet must contain all three candidates
   from at least two result pages.
5. Choose an eligible comparison entry, review its retained options at
   checkout, place one order, and `wait_for` the heading `Order confirmed`.

These are state dependencies, not a minimum event-count gate. Direct purchase,
missing comparisons, invented feature assessments, unchecked or changed
options, stock failures and ineligible comparison choices cannot create an
order. Empty Reviews views and optional tab tours are absent from the oracle.
A full-page response acknowledges each server action. Every click declares
the exact acknowledgement status it must observe before the next step, within
the same step deadline. Confirmation appears only after the server appends
its order receipt.

BM25 search uses fixed `k1=1.2`, `b=.75`, normalized ASCII tokens, sorted unique
query terms, rounding at 1e-9 and ASIN tie-breaking. The original weighted
attribute/option/price reward remains an adaptation: token/phrase matching
replaces fuzzy NLP, type similarity uses title/query/category overlap, and
options match within their dimension. Prices come from the verified catalog.
The core requires three server comparisons, one order, reward exactly 1.0,
`comparison_complete: true`, and `in_stock: true`.

## Core integration and qualification

`fixtures/l3/webshop/server.py:mount(registry)` registers its scoped routes and
lazy session backend in the shared core registry. The core owns attempt
lifecycles; the existing WebShop state machine validates shopping transitions
and supplies the grader receipt. Generic orders/events/submissions writes are
rejected. There is no wrapper installation protocol or standalone verifier.

Fixture provenance excludes `__pycache__`, `.pyc` and `.pyo`. A regression
imports and compiles a fixture module, confirms its digest is unchanged, then
changes source and confirms the digest changes.

Use the active pinned engines without modifying their artifact directory:

```bash
export LEXBENCH_ENGINE_SET=$PWD/build_artifacts/active-set.json
export PATH="$PATH"  # local Node 24
.venv/bin/python -m runner.run validate
.venv/bin/python -m pytest -q
.venv/bin/python -m runner.run run --subset l3.webshop --engines chrome \
  --jobs 8 --k 3 --resource-profile baseline --seed l3-webshop-review \
  --run-id l3_webshop_review_complete
```

Relative binaries in an external `build_artifacts/active-set.json` resolve
against the checkout that owns that set. Binary pins and transport identity
checks remain mandatory. The standalone verifier and its old report were
retired and supply no qualification evidence. The scored oracle uses one
monotonic step deadline across observations and actions, with integer remaining
budgets for native APIs. The parent's process watchdog covers adapter startup,
execution, pipe draining and cleanup and terminates its process group on
expiry. Each attempt has independent evidence, preserving prior attempts.
Regression tests cover delayed operations, stalled startup/cleanup, inherited
pipes, and stale observations before input.

The parallel profiler-off qualification run is functional evidence. Its
timings are diagnostic and cannot qualify as a serial resource comparison.
Memory curves use separate `--jobs 1` baseline and engine rounds over the same
pilot and seed, with `--resource-calibration-baseline` pointing to that
baseline. Fixed k=3 remains below the resource protocol's k≥5 comparison bar;
neither parallel timings nor the pilot's memory samples are scored.

## Verification record

The [core evidence snapshot](webshop-core-verification.json) records
`runs/l3_webshop_review_complete`: Chrome **159.0.8154.59**, engine set
`latest-20261211`, functional k=3 on all four bound drivers. The core's
`l3_gate.json` passes all **50 episodes**; all **600/600 attempts** pass.
The source was committed at `9fe39ab` and the worktree was clean at launch.

An audit of the core artifacts confirms **18,336 completed oracle steps**,
**15,936 observed server acknowledgements**, every final confirmation wait,
zero oracle breaks, and identical server-state hashes within all 200
(driver, episode) triples. The snapshot retains the core gate and records
source, fixture, schema, recipe, generator, catalog, spec and raw-artifact
checksums. It contains no merchant product text. Its runner and fixture
checksums match the final implementation; imported bytecode does not affect
the fixture checksum.

Earlier pilots and interrupted diagnostic runs remain under `runs/` and are
not qualification evidence. The complete core run above is the qualification
record. No episode or bound driver was waived or dropped.

`validate` reports **2,132 tasks / 20 nonempty subsets**: the original
1,928 L1/L2 tasks, four core demo bindings, and 200 WebShop bindings.
The full suite passes **798 tests, 11 skipped**. L1/L2 task bytes, their
manifest registrations, and published reports are unchanged from
`experiment/l3-l4`; their task-tree digest remains
`70eb675cc5ecc2dcdf3342972579a92bdb4ac63c61810a76dc99c439745bc0d2`.
The acquisition and episode `--check` commands pass without changing bytes.

The serial `webshop_001` resource pilot uses the same four drivers and k=3:
`runs/l3_webshop_review_resource_baseline` and
`runs/l3_webshop_review_resource_engine`. Both rounds pass 12/12 with no oracle
breaks. The profiled round retains 12 nonempty memory curves / 1,614 samples.
Calibration passes with complete pairing and matching source, fixture, pin,
corpus and host provenance. The resource report remains **ineligible for a
formal comparison**: it has one selected engine, k<5, and baseline-checked
ordering. These curves and timings are unscored diagnostics.
