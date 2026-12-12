# Five local engines for L3

The Linux x86-64 qualification set includes Chrome for Testing, Moli, Lightpanda, Obscura and the local Kitesurf engine on workerd. The [engine manifest](../../config/l3_engines.json) records binary digests, source revisions and build details. The [input checksums](../../config/l3_downloads.sha256) cover release downloads. The launcher verifies the [Kitesurf runtime files](../../config/l3_kitesurf.sha256) before every launch.

## Prepare the inputs

Use Bash, jq, GNU coreutils, Git, tar, unzip, npm, the Moli Rust toolchain and Bazelisk. Run from the benchmark root. The steps below use a fresh build directory. The benchmark does not redistribute browser binaries.

| Engine | Version | Input |
|---|---|---|
| Chrome for Testing | 159.0.8154.59 | Linux x64 Chrome and matching ChromeDriver |
| Moli | 1.1.31 | Release build from commit `4499215f` with Rust 1.100.0 |
| Lightpanda | 1.0.7 | Linux x86-64 release executable |
| Obscura | 0.2.9 | Standard executable and its sibling worker |
| Kitesurf | 0.0.1, commit `37751df8` | Bazel 9.3.0 engine bundle plus workerd 1.20261123.1 |

```bash
mkdir -p build_artifacts/l3-inputs/downloads
inputs="$PWD/build_artifacts/l3-inputs"
(
  set -e
  cd "$inputs/downloads"
  chrome=https://storage.googleapis.com/chrome-for-testing-public/159.0.8154.59/linux64
  curl -fLO "$chrome/chrome-linux64.zip"
  curl -fLO "$chrome/chromedriver-linux64.zip"
  gh release download 1.0.7 -R lightpanda-io/browser -p lightpanda-x86_64-linux
  gh release download v0.2.9 -R h4ckf0r0day/obscura -p obscura-x86_64-linux.tar.gz
  npm pack @cloudflare/workerd-linux-64@1.20261123.1
)
git clone https://github.com/lexmount/moli.git "$inputs/moli"
git -C "$inputs/moli" checkout --detach 4499215f528bd34c23f58d1becae10a2c0370f02
(cd "$inputs/moli" && cargo build --release -p moli)
git clone https://github.com/cloudflare/kitesurf.git "$inputs/kitesurf"
git -C "$inputs/kitesurf" checkout --detach 37751df86276f428887c723b5a94dbd7b8dab8f7
(cd "$inputs/kitesurf" && bazel build --lockfile_mode=error --strategy=EngineDist=local //docker:engine)
tools/prepare_l3_engines.sh "$inputs/downloads" "$inputs/moli/target/release/moli" "$inputs/kitesurf"
bash tools/select_engine_set.sh latest-20261211
```

The preparation script verifies all inputs and stages the set before activation. A compiler, dependency or platform change can produce a different binary digest. The script rejects those bytes for the measured set. For a separate build, record its own binary hashes in a separate local engine manifest as described in [the runner guide](README.md).

## Exercise the five engines

Install the [driver dependencies](../RUNNING.md#2-driver-dependencies) and the [L3 Python and Node packages](README.md). Use Node 24 and activate the Python environment. The following four bindings exercise the same checkout workflow on all five engines, with three attempts per binding.

```bash
export AB_BIN="$PWD/node_modules/agent-browser/bin/agent-browser-linux-x64"
export LEXBENCH_ENGINE_SET="$PWD/build_artifacts/active-set.json"
python3 -m runner.run doctor
python3 -m runner.run run --layer L3 --engines chrome,moli,lightpanda,obscura,kitesurf \
  --task l3_apps_demo_checkout__cdp_use --task l3_apps_demo_checkout__agent_browser \
  --task l3_apps_demo_checkout__chrome_devtools_mcp --task l3_apps_demo_checkout__playwright \
  --score-mode independent --k 3 --jobs 4 --run-id l3_checkout
```

The workerd launcher binds to the runner's local CDP port. Kitesurf uses a fresh process for each attempt. Obscura and Kitesurf receive the loopback permission for runner-owned fixtures. Their frozen replay profiles lack a verified proxy and trust configuration. Those bindings are listed as unavailable in the [results](RESULTS.md).
