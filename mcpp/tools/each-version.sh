#!/usr/bin/env bash
# usage: each-version.sh <script> [args...]
#
# Runs `<script> <version> [args...]` for every version in $VERSIONS, in a log group
# each, and fails at the end if any of them did, naming which.
failed=
for V in $VERSIONS; do
  echo "::group::OpenSSL $V"
  "$1" "$V" "${@:2}" || failed="$failed $V"
  echo "::endgroup::"
done
if [ -n "$failed" ]; then echo "::error::failed for$failed"; exit 1; fi
