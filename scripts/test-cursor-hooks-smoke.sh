#!/usr/bin/env bash
# Smoke-test .cursor/hooks/*.js with minimal stdin. Expect exit 0.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

HOOKS_DIR=".cursor/hooks"
FAIL=0
PASS=0

run_hook() {
  local name="$1"
  local payload="$2"
  local hook="$HOOKS_DIR/$name"

  if [[ ! -f "$hook" ]]; then
    echo "SKIP missing $hook"
    return
  fi

  if [[ "$name" == "adapter.js" ]]; then
    echo "SKIP $name (library, not a hook entrypoint)"
    return
  fi

  if printf '%s' "$payload" | node "$hook" >/dev/null 2>/dev/null; then
    echo "PASS $name"
    PASS=$((PASS + 1))
  else
    echo "FAIL $name (exit $?)"
    FAIL=$((FAIL + 1))
  fi
}

# Safe payloads — avoid commands blocked by before-shell-execution
run_hook "before-shell-execution.js" '{"command":"echo smoke-test"}'
run_hook "after-shell-execution.js" '{"command":"echo ok","output":"ok\n"}'
run_hook "before-read-file.js" '{"path":"README.md"}'
run_hook "before-tab-file-read.js" '{"path":"README.md"}'
run_hook "before-submit-prompt.js" '{"prompt":"hello smoke test"}'
run_hook "before-mcp-execution.js" '{"server":"test","tool":"ping"}'
run_hook "after-mcp-execution.js" '{"server":"test","tool":"ping","result":"ok"}'
run_hook "after-file-edit.js" '{"path":"README.md","file":"README.md"}'
run_hook "after-tab-file-edit.js" '{"path":"README.md","file":"README.md"}'
run_hook "session-start.js" '{"session_id":"smoke-test"}'
run_hook "session-end.js" '{"session_id":"smoke-test"}'
run_hook "subagent-start.js" '{"subagent":"explore"}'
run_hook "subagent-stop.js" '{"subagent":"explore"}'
run_hook "pre-compact.js" '{"session_id":"smoke-test"}'
run_hook "stop.js" '{"session_id":"smoke-test","transcript_path":""}'

echo ""
echo "Results: $PASS passed, $FAIL failed"
if [[ "$FAIL" -gt 0 ]]; then
  exit 1
fi
