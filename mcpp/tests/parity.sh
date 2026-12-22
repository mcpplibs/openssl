#!/usr/bin/env bash
# usage: parity.sh <version> <asset-dir> <work-dir>
#
# Compares the archive of <version> in <asset-dir> with OpenSSL's own build of that
# version (parity.py). Environment: TOOLCHAIN and MIN_RATIO.
set -euo pipefail

V=$1
assets=$2
work=$3/$V
here=$(cd "$(dirname "$0")" && pwd)

python3 -I "$here/../tools/mcppossl.py" fetch "$V" "$work/dl"
mkdir -p "$work/asset"
tar -xzf "$assets/openssl-$V-mcpp.tar.gz" -C "$work/asset"
python3 -I "$here/parity.py" --pristine "$work/dl/openssl-$V" --asset "$work/asset/openssl-$V" \
  --work "$work/build" --toolchain "$TOOLCHAIN" --min-ratio "$MIN_RATIO"
