# Moli 0.1.1 failure cases and versioned follow-up

`benchmarks/moli-0.1.1-failure-cohort.json` defines all 372 tasks that did not pass all three Moli 0.1.1 attempts in the four-engine `four_engine_full_20260812` run. Chrome outcomes do not filter this Moli follow-up cohort, and the follow-up runner disables Chrome baseline checks. The profile binds the original results, task list, and benchmark manifest by SHA-256. This is a historical failure subset, not a fresh random sample or the full 1,928-task benchmark. Both `Browser.getBrowserCommandLine` and `Schema.getDomains` remain included; the latter uses the corrected page-target routing in the current harness.

The profile JSON records selection provenance and run settings. It pins the sorted case list in `benchmarks/moli-0.1.1-failure-task-ids.txt` and the original manifest in `benchmarks/moli-0.1.1-manifest.json` by SHA-256. The runner compares the current manifest with that snapshot, ignoring JSON formatting and entries for unselected engines. Adding a browser leaves the cohort intact. Changing the Moli entry or any other benchmark setting requires a new baseline profile.

Each receipt records the full SHA-256 of the manifest used for that run. The comparison and fixed-layout tools accept the original manifest or the verified checkout manifest. All runs in one comparison or summary must use the same full manifest hash.

Run on the **same prepared host** for both Moli versions. The runner records host identity, fixture and runner source hashes, adapter hashes, dependency pins, task contracts, seed, repetitions, concurrency, ChromeDriver, and resource settings. The comparator rejects a changed non-Moli condition. It cannot prove that external operating-system load or network conditions were identical; keep those stable and inspect infrastructure failures before interpreting a success-rate difference.

The tested macOS arm64 setup uses Python 3.11, Node 24, the pinned harness drivers, and ChromeDriver 150.0.7871.49. Resource profiling and host telemetry are disabled for functional comparisons. The general resource benchmark still requires Linux with cgroup v2.

The benchmark runner and cohort tool use realtime layout by default, starting Moli with `serve --realtime` to maintain geometry and run rendering callbacks as pages run. This requires a Moli build that supports `serve --realtime`. The reproduction commands explicitly retain `--moli-layout on` for on-demand layout to fix the mode across harness versions. Use `--moli-layout off` to measure Moli's lightweight mock-layout mode, which rejects coordinate mouse and touch dispatch. Optional visual/media resource fetching is separately task-scoped through `launch_profile=all_resources`. Compare version candidates with the same launch flags and frozen run profile; different layout modes test different runtime configurations.

Install this checkout with `pip install -e ".[drivers,dev]"`, as described in the running guide. Tool scripts reject a runner imported from another checkout.

```sh
python tools/run_moli_cohort.py /absolute/path/to/moli-v1 moli_v1_failures372 --moli-layout on
python tools/run_moli_cohort.py /absolute/path/to/moli-v2 moli_v2_failures372 --moli-layout on
python tools/compare_moli_cohort.py moli_v1_failures372 moli_v2_failures372
```

Each run writes a separate `<run-id>.conditions.engines.json` selection and passes it through `LEXBENCH_ENGINE_SET`; the shared active set and binary links are unchanged. Ruby and gem settings are inherited from `PATH`, `GEM_HOME` and `GEM_PATH`.

Each run produces 1,116 result rows under the ignored `runs/` directory and a sibling `<run-id>.conditions.json` receipt. The run tool refuses to overwrite an existing run, checks the frozen cohort and manifest before launch, records the Moli and ChromeDriver binary hashes, and verifies completion. The comparator checks every task and attempt, binds each result to its run, engine and measured binary hash, and compares all recorded non-Moli conditions. Report pass counts from `results.jsonl`, keeping `infra` and `unsupported` separate from task failure. A Moli upgrade may legitimately change task outcomes, timings, and its binary hash and version.


## Input cohort and run results

`moli-0.1.1-failure-task-ids.txt` is the 372-case input cohort derived from Moli 0.1.1 failures. Its profile records `source_moli_version: 0.1.1`. The same input cohort can test later versions; passing with another version does not rewrite this historical input list.

Each run's final verdicts remain in `results.jsonl`, with the tested version, binary identity and selected task scope in `run_manifest.json`. A partial regression run is not a new version-wide failure cohort.

If a future version needs a dedicated input cohort, record that source version and selection evidence in a separate profile and task list. Compare versions on the same input cohort and keep historical runs unchanged.
