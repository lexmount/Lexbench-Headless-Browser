#!/bin/sh
# Lexbench launcher for a local Kitesurf (github.com/cloudflare/kitesurf):
# the engine bundle served by workerd, the same runtime and config shape as
# the project's Docker image (docker/entrypoint.sh), without Docker or Node.
#
#   kitesurf --version
#   kitesurf serve --host 127.0.0.1 --port 9226 [--allow-private-network]
#
# The tree under ../lib is pinned by lib/MANIFEST.sha256, whose own sha256 is
# fixed below. Every launch verifies it, so the sha256 of this launcher pins
# workerd, the workerd config and the engine bundle together.
set -eu

KITESURF_COMMIT="37751df86276f428887c723b5a94dbd7b8dab8f7"
KITESURF_VERSION_STRING="kitesurf 0.0.1+37751df86276 workerd 1.20261123.1"
MANIFEST_SHA256="b8c4b51cce8fecb470b9ac2a6e9d04e46d5a902f54486d26f5134dd3a24e0c25"

self="$(readlink -f "$0")"
lib="$(cd "$(dirname "$self")/../lib" && pwd)"

die() { echo "kitesurf: $*" >&2; exit 1; }

verify() {
  actual="$(sha256sum "$lib/MANIFEST.sha256" | cut -d" " -f1)"
  [ "$actual" = "$MANIFEST_SHA256" ] || die "MANIFEST.sha256 mismatch: $actual"
  (cd "$lib" && sha256sum --quiet --strict -c MANIFEST.sha256) >&2 \
    || die "pinned tree under $lib does not match MANIFEST.sha256"
}

cmd="${1:-}"
case "$cmd" in
  --version|version)
    echo "$KITESURF_VERSION_STRING"
    exit 0
    ;;
  serve) shift ;;
  *) die "usage: kitesurf --version | kitesurf serve --host H --port P [--allow-private-network]" ;;
esac

host=127.0.0.1
port=8787
allow_private=""
while [ $# -gt 0 ]; do
  case "$1" in
    --host) host="$2"; shift 2 ;;
    --port) port="$2"; shift 2 ;;
    --allow-private-network) allow_private=1; shift ;;
    *) die "unknown serve option: $1" ;;
  esac
done

verify

# The engine vars' defaults (generated env.sh), under any the caller sets.
# Like the Docker image, CDP evaluation runs on V8 (local runtime only).
: "${KITESURF_NATIVE_EVAL=1}"
: "${KITESURF_VERSION=$KITESURF_COMMIT}"
# Benchmark fixtures are runner-owned and loopback-only; Kitesurf refuses
# private addresses unless this narrow permission is explicit.
if [ -n "$allow_private" ]; then
  KITESURF_ALLOW_PRIVATE_NETWORK=1
fi
export KITESURF_NATIVE_EVAL KITESURF_VERSION
[ -z "${KITESURF_ALLOW_PRIVATE_NETWORK+set}" ] || export KITESURF_ALLOW_PRIVATE_NETWORK
. "$lib/env.sh"

cd "$lib"
exec "$lib/workerd" serve --experimental \
  --socket-addr "http=$host:$port" \
  "$lib/config.capnp"
