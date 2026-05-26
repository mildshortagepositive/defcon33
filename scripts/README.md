# Scripts (ECC hook runtime)

Copied from `_test/scripts` so `.cursor/hooks` can delegate to `scripts/hooks/*.js` via `adapter.js`.

## Verify hooks

```bash
bash scripts/test-cursor-hooks-smoke.sh
```

Expect **15 passed**.

## Env

| Variable | Default | Purpose |
|----------|---------|---------|
| `ECC_HOOK_PROFILE` | `standard` | `minimal`, `standard`, or `strict` |
| `ECC_DISABLED_HOOKS` | (empty) | Comma-separated hook IDs to skip |

For puzzle-only work, try `ECC_HOOK_PROFILE=minimal`.

## GitHub token

`scripts/gh_token.sh` loads `GH_TOKEN` from Keychain (`defcon33-gh-pat`). Separate from hook scripts.
