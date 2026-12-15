# L3 qualification and reproduction

The [full measurement](../evidence/l3-v4/report.md) covers 311 episodes and 1,099 episode/driver bindings. Five browsers completed 16,485 attempts. All 3,297 Chrome attempts passed. The 95 replay episodes produced matching Chrome receipt hashes across all three repeats on every bound driver.

The measurement predates the compatibility fixes and separate L3-a and L3-b reports. Its [evidence receipt](../evidence/l3-v4/evidence.json) records the original runner and fixture digests. The [attempt ledger](../evidence/l3-v4/attempts.csv) preserves the original statuses. The exporter groups those rows by lane and excludes unavailable replay configurations. Raw traces, the WebShop catalog and website captures stay local.

The [publication smoke run](../evidence/l3-smoke/report.md) exercised the updated runner, including all five locally installed engines, four drivers and four subsets. It covers checkout, MiniWoB tab selection, WebShop comparison and frozen pagination. All 48 Chrome attempts passed. The [smoke ledger](../evidence/l3-smoke/attempts.csv) includes all 240 attempts.

## Reproduce a run

Use a clean checkout to check L1/L2 compatibility against the PR base before activating a different engine set. Both trees use the default historical binary pins for this comparison.

```bash
python3 -m runner.run validate
python3 -m runner.run scenarios --check
python3 -m pytest -q
python3 tools/l3_legacy_guard.py --baseline f74e9a9 --out runs/l3_legacy_check
```

Prepare the [five engines](ENGINES.md) and [WebShop data](webshop.md). For L3-a, use the three fixture subsets. For L3-b, the [replay guide](real_replay.md) explains the checksummed local archive requirement. Recording a changed live page creates a different environment that needs a new qualification run.

```bash
export AB_BIN="$PWD/node_modules/agent-browser/bin/agent-browser-linux-x64"
export LEXBENCH_ENGINE_SET="$PWD/build_artifacts/active-set.json"
python3 -m runner.run run --layer L3 --engines chrome,moli,lightpanda,obscura,kitesurf \
  --subset l3.apps --subset l3.miniwob --subset l3.webshop \
  --score-mode independent --k 3 --jobs 24 --resource-profile engine \
  --resource-sample-interval-ms 1000 --seed l3-integrate \
  --l3-order reverse --run-id l3_fixtures
python3 -m tools.l3_evidence runs/l3_fixtures runs/l3_fixtures/export
```

With all 95 matching archives available, omit the three subset flags to include replay. Choose a fresh run ID and export path. The exporter verifies the task and engine checksums, attempt roster, isolation receipts and Chrome gate before writing a report, a CSV of attempt outcomes and a JSON receipt. Each CSV row represents one engine and one binding. Excluded triples have a blank `passed_all` field.

See the [feature-level analysis](RESULTS.md) for attribution details and the [core review](CORE_REVIEW_RESPONSE.md) for the regression checks.
