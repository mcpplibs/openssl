#!/usr/bin/env bash
# usage: consumer.sh <version> <asset-dir> <work-dir>
#
# Builds the consumer program against the archive of <version> in <asset-dir>.
# Environment: TOOLCHAIN (required); TARGET, a cross target; RUN=false to build
# only; PLAIN=true to build without the package's default features.
set -euo pipefail

V=$1
assets=$2
work=$3
here=$(cd "$(dirname "$0")" && pwd)

mkdir -p "$work/asset" "$work/consumer"
# No path is given to tar: it reads a drive letter as the name of a host.
(cd "$work/asset" && tar -xzf -) < "$assets/openssl-$V-mcpp.tar.gz"
asset="$work/asset/openssl-$V"
if command -v cygpath >/dev/null; then asset=$(cygpath -m "$asset"); fi

cp -R "$here/consumer/src" "$work/consumer/"
sed "s#@ASSET@#$asset#" "$here/consumer/mcpp.toml.in" > "$work/consumer/mcpp.toml"
if [ "${PLAIN:-}" = true ]; then
  # Without the `optimized` default feature the library follows the consumer's profile.
  sed -i 's#^\(compat.openssl = {.*\) }$#\1, default-features = false }#' "$work/consumer/mcpp.toml"
  grep -q 'default-features = false' "$work/consumer/mcpp.toml"
fi

cd "$work/consumer"
args=(--toolchain "$TOOLCHAIN")
if [ -n "${TARGET:-}" ]; then args+=(--target "$TARGET"); fi
if [ "${RUN:-true}" = true ]; then
  mcpp run "${args[@]}" -- "$V" | tee out.txt
  grep -q "^OpenSSL $V " out.txt
  grep -q '^ok$' out.txt
else
  mcpp build "${args[@]}"
fi
