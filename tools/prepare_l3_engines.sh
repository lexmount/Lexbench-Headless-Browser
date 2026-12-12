#!/usr/bin/env bash
# Stage an offline Linux x86-64 engine set from the release files and builds
# listed in docs/l3/ENGINES.md. Activation is a separate, explicit operation.
set -euo pipefail
if [[ $# != 3 ]]; then
  echo "usage: $0 <downloads-dir> <moli-executable> <kitesurf-source-dir>" >&2
  exit 2
fi
repo=$(cd "$(dirname "$0")/.." && pwd)
downloads=$(realpath "$1")
moli=$(realpath "$2")
kite=$(realpath "$3")
pins="$repo/config/l3_engines.json"
sets="$repo/build_artifacts/sets"
name=$(jq -er '.name' "$pins")
target="$sets/$name"
if [[ -e "$target" || -L "$target" ]]; then
  echo "Existing engine set at $target" >&2
  exit 1
fi
mkdir -p "$sets"
stage=$(mktemp -d "$sets/.l3-staging.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT

# Check the input archives before extraction.
(cd "$downloads" && sha256sum --strict -c "$repo/config/l3_downloads.sha256")
unzip -q "$downloads/chrome-linux64.zip" -d "$stage"
unzip -q "$downloads/chromedriver-linux64.zip" -d "$stage"
mkdir -p "$stage/chrome-for-testing" "$stage/chromedriver" "$stage/obscura/bin"
mv "$stage/chrome-linux64" "$stage/chrome-for-testing/bin"
mv "$stage/chromedriver-linux64" "$stage/chromedriver/bin"
install -Dm755 "$moli" "$stage/moli/bin/moli"
install -Dm755 "$downloads/lightpanda-x86_64-linux" "$stage/lightpanda/zig-out/bin/lightpanda"
tar -xzf "$downloads/obscura-x86_64-linux.tar.gz" -C "$stage/obscura/bin" obscura obscura-worker

lib="$stage/kitesurf/lib"
mkdir -p "$lib"
install -Dm755 "$repo/tools/l3_kitesurf.sh" "$stage/kitesurf/bin/kitesurf"
cp "$kite/LICENSE" "$kite/NOTICE" "$stage/kitesurf/"
cp -RL "$kite/bazel-bin/packages/engine/"{dist,public} "$lib/"
cp "$kite/bazel-bin/docker/env.sh" "$lib/"
sed 's|path = "/opt/kitesurf/public"|path = "public"|' "$kite/bazel-bin/docker/config.capnp" > "$lib/config.capnp"
tar -xzf "$downloads/cloudflare-workerd-linux-64-1.20261123.1.tgz" -C "$lib" --strip-components=2 package/bin/workerd
cp "$repo/config/l3_kitesurf.sha256" "$lib/MANIFEST.sha256"
(cd "$lib" && sha256sum --quiet --strict -c MANIFEST.sha256)

cp "$pins" "$stage/set.json"
jq -r '(.engines[], .harness_drivers[]) | .sha256 + "  " + ((.binary // .binary_path) | ltrimstr("build_artifacts/"))' "$pins" > "$stage/binaries.sha256"
(cd "$stage" && sha256sum --strict -c binaries.sha256)
mv -T "$stage" "$target"
echo "Prepared $target"
