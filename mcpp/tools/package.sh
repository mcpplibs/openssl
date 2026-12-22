#!/usr/bin/env bash
# usage: package.sh <version> <windows-variants|-> <out-dir>
#
# Generates the configurations that need only perl and a C compiler, adds the windows
# one from <windows-variants>/<version> (it needs nmake, so it is generated on
# Windows), then assembles, checks and packs the archive. Writes
# <out-dir>/overlay/<version>/ and <out-dir>/asset/.
#
# `-` leaves windows out and packs generic64 and the darwin configurations only: the
# archive the macOS job tests. `mcppossl.py branch` refuses to release it.
set -euo pipefail

V=$1
windows=$2
out=$(mkdir -p "$3" && cd "$3" && pwd)
T=$(cd "$(dirname "$0")" && pwd)/mcppossl.py
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT

host="generic64 darwin-x86_64 darwin-arm64"
if [ "$windows" != - ]; then host="linux-x86_64 linux-aarch64 $host"; fi

python3 -I "$T" fetch "$V" "$work/dl"
P="$work/dl/openssl-$V"
for profile in $host; do
  python3 -I "$T" configure --pristine "$P" --platform "$profile" \
    --work "$work/configure" --out "$work/variants/$profile" --perl perl --make make
done
profiles=$(echo "$host" | tr ' ' ,)
if [ "$windows" != - ]; then
  cp -R "$windows/$V" "$work/variants/windows"
  profiles=$profiles,windows
fi

mkdir -p "$out/overlay" "$out/asset"
python3 -I "$T" assemble --pristine "$P" --variants "$work/variants" --profiles "$profiles" \
  --out "$out/overlay/$V" --version "$V"
cp -R "$P" "$work/tree"
python3 -I "$T" overlay --overlay "$out/overlay/$V" --tree "$work/tree"
python3 -I "$T" check --tree "$work/tree" --pristine "$P" --overlay "$out/overlay/$V"
python3 -I "$T" pack --tree "$work/tree" --out "$out/asset/openssl-$V-mcpp.tar.gz"
mv "$out/asset/openssl-$V-mcpp.tar.gz.tar.sha256" "$out/asset/$V.tar.sha256"
