#!/usr/bin/env bash
set -euo pipefail
export GH_TOKEN="$(security find-generic-password -s "defcon33-gh-pat" -w 2>/dev/null || true)"
export GITHUB_TOKEN="${GH_TOKEN:-}"
if [[ -z "${GH_TOKEN}" ]]; then
  echo "defcon33-gh-pat not found in Keychain." >&2
  exit 1
fi
