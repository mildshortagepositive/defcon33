# Code Review — `main` @ `8c7c1ad`

Repo: `mildshortagepositive/_test` (DEF CON 33 Intigriti coin / JAB-code decode pipeline + a large Cursor/Claude hooks runtime in `.cursor/` and `scripts/`).

Scope reviewed: every tracked file on `main` (215 files, ~17.7K LOC of Python + JS + shell, plus three large committed binaries).

---

## 1. Overall code-quality score — **4 / 10**

### Why not lower
- The JAB pipeline modules (`jab_coin_decode.py`, `jab_decode.py`, `jab_png.py`, `jab_vision.py`) are small, single-purpose, decently documented, and the recent commits added real docstrings, type hints, and tests.
- `scripts/lib/utils.js` shows defensive design: stdin size cap, timeouts, `runCommand` allow-list + metachar rejection, `commandExists` argv-only `spawnSync`, ANSI stripper, etc. Someone has clearly thought about hardening.
- Tests exist (`pytest.ini`, `tests/test_jab_acceptance.py`, `tests/test_session_start_mode.js`, `tests/test_hooks_session_start.py`) and the Python ones distinguish vision/decode markers cleanly.
- `npm audit` (against the lock-installed tree) returns **0 vulnerabilities** for production deps.

### Why it lands at 4
- The repo is two unrelated projects stapled together: a tiny JAB puzzle solver and a >10K-LOC Cursor-hook ECC runtime vendored straight into `scripts/lib/` and `.cursor/hooks/`. There is no `package.json` script, no README section, no ownership note explaining what half the tree is for.
- ~28 MB of binary artefacts are committed (`coin.png` 13 MB, `jabcode_repo.zip` 10 MB, `node_modules.zip` 3.7 MB) plus 96 generated PNGs under `jab_output/`. No `.gitignore` at all.
- `package.json` is the npm init default (`"name": "_test"`, `"description": "testing"`, `license: ISC`, `"main": "index.js"` for a file that does not exist) — nothing reflects the real project.
- The `scripts/lib` tree references modules that do not ship (`./install/request`, `./install/apply`, `./install-targets/registry`, `./state-store/migrations`, etc.). Loading `install-executor.js` or `session-start.js` at runtime will throw `MODULE_NOT_FOUND` for several code paths. The runtime is effectively dead code in this repo.
- Python deps are unpinned (`numpy>=1.20`, `playwright>=1.40`, `ollama>=0.3`, `pytest>=7.0`) and the JS runtime is **inside the repo as a zip** rather than installed from the lockfile.
- macOS-only hard dependencies (`security find-generic-password`, `defcon33-gh-pat` keychain entry) in `scripts/gh_token.sh` with no fallback.

---

## 2. Top 10 issues (code quality / maintainability)

1. **Committed binaries and generated artefacts** — `coin.png` (13 MB), `jabcode_repo.zip` (10 MB), `node_modules.zip` (3.7 MB) and 96 `jab_output/jab_4dir_rot*_perm*.png` are checked in. No `.gitignore`. Cloning costs ~28 MB and re-running the pipeline mutates tracked files.
   *Fix:* add `.gitignore` (`node_modules/`, `node_modules.zip`, `jab_output/`, `*.zip`, large media), use Git LFS for `coin.png`, regenerate PNGs on demand.

2. **`package.json` is a placeholder** — name `_test`, description `testing`, `main: index.js` (missing), no `scripts` for lint/test/audit, repo URL points at `mildshortagepositive/_test`. Anybody installing this gets a misnamed package and no entry points.
   *Fix:* rename, add `scripts.test` (`pytest && node --test tests/test_session_start_mode.js`), `scripts.lint`, `scripts.audit`.

3. **Broken/dead Cursor runtime imports** — `scripts/lib/install-executor.js` requires `./install/request`, `./install/apply`, `./install-targets/registry`; `install-lifecycle.js`, `install-manifests.js`, `state-store/queries.js`, `skill-evolution/`, `skill-improvement/`, `session-adapters/`, `install/`, `install-targets/`, `state-store/` are referenced but most of those folders are empty or partial. Running the hooks beyond the trivial ones will crash.
   *Fix:* either delete the unused runtime or vendor it as a real dependency with its own `package.json`, version pin, and tests.

4. **Two unrelated projects in one repo** — DEF CON coin solver and the full “Everything Claude Code” hook stack are unrelated. The hook stack adds 10K+ LOC of complexity (cost-tracker, observer sessions, install lifecycle, tmux orchestrator…) that no documentation explains.
   *Fix:* split into a separate repo or a sub-tree with its own README and an opt-in hook config.

5. **Unpinned Python deps + no constraints file** — `requirements-jab.txt` uses only lower bounds. Pull a 6-month-newer Playwright and the API can drift; combined with a Playwright that is auto-downloading browsers, builds are non-reproducible.
   *Fix:* pin exact versions (or use `pip-tools`/`uv lock`), commit a real lockfile.

6. **Hard-coded paths, env knobs, and platform assumptions** — `scripts/gh_token.sh` uses macOS `security find-generic-password` with no Linux/Windows path; `jab_coin_decode.py` resolves `coin.png` relative to the script; multiple `scripts/lib/*` files depend on `HOME`/`USERPROFILE`. `before-shell-execution.js` skips its tmux logic entirely on `win32`. No CI matrix to catch this.
   *Fix:* portable token loader (env var first, secret store second), centralised config, CI on Linux/macOS/Windows.

7. **Oversized modules / spaghetti** — `scripts/lib/install-lifecycle.js` 1226 LOC, `scripts/hooks/session-start.js` 723 LOC, `scripts/lib/install-executor.js` 738 LOC, `tmux-worktree-orchestrator.js` 598 LOC. Several violate the “one screen, one purpose” rule and have deep nesting + mixed concerns (parsing, FS IO, business logic). The 1 K-line rule is broken in multiple files.
   *Fix:* split by responsibility, extract pure helpers, add unit tests per helper.

8. **Silent error swallowing in hook glue** — Every `.cursor/hooks/*.js` does `try { … } catch {}` and prints nothing; many `runExistingHook` calls eat non-status-2 stderr. Errors in hook pipelines vanish, which is exactly the worst place for them.
   *Fix:* at minimum log to a hook-debug file or stderr at `ECC_DEBUG=1`.

9. **`vendor/extract_screenshots.py` is irrelevant to the project** — it processes a security-metrics dashboard from `files/*.zip`, references legacy dates (`20260304.zip`), and is imported only as a comment by `jab_vision.py`. It looks like accidentally copied code from another repo.
   *Fix:* remove or move to a clearly-labelled `examples/` folder.

10. **Documentation drift / mixed audience** — `README.md` is mostly an AI-prompt diary + walk-through; `JAB_DECODE_README.md` is the real README; `steps.md` is yet another. No CONTRIBUTING, no LICENSE file (despite `package.json` claiming ISC and `jpeg-js` BSD-3-Clause), no description of the hook runtime. New contributors can’t tell what to read first.
    *Fix:* one canonical `README.md`, add `LICENSE`, link the other docs, delete the prompt logs.

### Honourable mentions
- `jab_coin_decode.py`’s CLI parsing (`argv = [a for a in sys.argv[1:] if not a.startswith("-")]; flags = set(sys.argv[1:])`) is hand-rolled and brittle; use `argparse`.
- `decode_payload_playwright` opens a browser per matrix and `page.wait_for_timeout(1500)` for every of 96 candidates — slow and flaky; should poll for an actual result selector.
- `runCommand` in `utils.js` is called with a `cmd` string that is then `execSync`’d under a shell. Even with the allow-list and metachar reject, mixing `execSync` with a “safe” wrapper invites future regressions; prefer `execFileSync('git', ['rev-parse', …])` everywhere (this is already done in `commandExists`).
- `_extract_urls`/`extractUrls` use a permissive regex and only trim `)]),` — URLs with trailing punctuation in `.`, `;`, `>` survive. Minor but they’re security-sensitive (open-redirect risk if displayed/clicked).
- `before-mcp-execution.js` does `JSON.parse(raw)` with no guard for empty stdin (other hooks do `raw || '{}'`).

---

## 3. Security review

Tooling actually run on the tree:

| Tool | Result |
|---|---|
| `npm audit --omit=dev` (against installed lock tree) | **0 vulnerabilities** across 5 prod deps |
| `pip-audit -r requirements-jab.txt` | Could not run (sandbox lacks `python3-venv`); see manual notes below |
| `rg`/`grep` for `sk-`, `ghp_`, `AKIA*`, private keys | **No hard-coded secrets** found in the working tree |
| `rg` for `eval(`, `new Function(`, `child_process.exec(` | One `execSync` site (`utils.js#runCommand`) protected by allow-list + metachar reject |

### Security score — **6 / 10**

No exposed secrets, no remote-code-execution vectors I could trigger, and the hook glue is largely benign (logs + pass-through). The score is held back by attack surface and supply-chain hygiene rather than a smoking gun.

### Top security issues (in priority order)

1. **Network-side decode trusts third-party HTML** *(jab_scan_upload.js, jab_decode.py)*
   Both scripts upload generated PNGs to `https://jabcode.org/scan/` and harvest URLs straight from the response body / `<a href>`. The script then prints, returns, and (in tests) asserts on those URLs. A compromised/MitM’d jabcode.org could feed arbitrary URLs into your pipeline; in the test path that URL becomes acceptance data. There is no TLS pinning, no expected-prefix filter beyond `https?://`, no signature.
   *Fix:* parse JAB locally with the C reader (already mentioned in `JAB_DECODE_README.md` option B), and at minimum constrain the accepted URL prefixes / domains.

2. **`scripts/gh_token.sh` exports a GitHub PAT into a shared shell env** — `set -euo pipefail` is good but the script exports both `GH_TOKEN` and `GITHUB_TOKEN` for the *entire* parent shell session, which is then inherited by every subsequent command (including any test that calls out to network services or any Playwright browser launched in that shell). Combined with the unfiltered third-party scrape above, that is a real exfil path on a compromised dev machine.
   *Fix:* `eval "$(./scripts/gh_token.sh)"` style, scope to a subshell, or use `gh auth status` / `GH_TOKEN_FILE` env.

3. **Unpinned dependencies (Python) + zipped vendored `node_modules`** — `node_modules.zip` is a snapshot of whatever was installed at the time it was zipped and is not in the lockfile flow. Anyone who runs `unzip node_modules.zip` instead of `npm ci` will pick up a stale tree that `npm audit` has never re-checked. Likewise `>=` constraints in `requirements-jab.txt` mean two installs can pull different vulnerable versions.
   *Fix:* delete `node_modules.zip`, document `npm ci`, pin Python deps.

4. **`runCommand` shell-allow-list is a partial mitigation, not a defence** — `runCommand('git diff --name-only HEAD')` is fine, but the function still calls `execSync` (shell true) and the allow-list is by string prefix. Any future caller that does `runCommand(\`git log --grep=${userInput}\`)` would defeat it (the grep payload could be entirely quoted but still hit the metachar reject on `$`/`\``). Today no caller does that, but the foot-gun is loaded.
   *Fix:* switch every internal call to `spawnSync('git', [...])` (you already have that pattern in `commandExists`) and delete `runCommand`.

5. **Hook stdin → `JSON.parse` with no schema validation** — `.cursor/hooks/before-mcp-execution.js`, `after-mcp-execution.js`, etc. parse arbitrary stdin from Cursor with `JSON.parse(raw)` then index into nested fields. If Cursor ever ships a payload variant with non-string `command`/`prompt`, the `.test()`/`.match()` calls will throw and (via the empty `catch {}`) silently drop the input — including legitimate stdin forwarded downstream. Two hooks (`before-mcp-execution`, `after-mcp-execution`, `subagent-*`, `before-read-file`, `before-submit-prompt`, `before-tab-file-read`) do not coerce `raw || '{}'` like the others, so an empty stdin throws `SyntaxError`.
   *Fix:* shared safe-parse helper (`adapter.js` already has `readStdin` — add `safeJson(raw)`); validate expected keys; never silently swallow.

6. **`session-start.js` writes session content into `additionalContext` that becomes part of model prompt** — Persistent session summaries are loaded from `~/.cursor/ecc/session-data/*-session.tmp` and stripped only via `stripAnsi`. They are otherwise inserted verbatim into the prompt. If an attacker can write to that directory (any local user on the same machine can, no permission checks), they get a prompt-injection channel into every future Cursor session for that user. The “HISTORICAL REFERENCE ONLY” banner is a soft mitigation that depends on the model behaving.
   *Fix:* tighten directory permissions (`0700`), HMAC-sign session files, and/or treat their content as untrusted with a stronger wrapper.

7. **`before-submit-prompt.js` secret regexes are advisory only and let detection fall through** — Patterns match only well-known formats (`sk-…`, `ghp_…`, `AKIA…`, `xox?-…`, PEM). Missed: GCP service-account JSON, Azure SAS, Slack `xapp-`, Stripe `sk_live_`, GitLab `glpat-`, generic `Authorization: Bearer …`, JWTs, OpenAI project keys `sk-proj-…`. Worse, on a match the hook only logs to stderr — the prompt still goes through.
   *Fix:* expand patterns, exit non-zero to actually block, route to a redaction step before forwarding.

8. **`before-read-file.js` regex over-matches and is also advisory** — `\.env\.|credentials|secret` matches `eslint.config.env.js`, `customer-credentials-page.tsx`, `secret-santa.md`, etc., and again only logs. Tab-file-read hook is similar.
   *Fix:* tighten patterns, gate on file basename, and exit `2` to actually block Tab.

9. **`vendor/extract_screenshots.py` extracts arbitrary zips with `zip_ref.extractall(extract_dir)`** — classic zip-slip. The script enumerates `files/*.zip` and extracts into `extracted_screenshots/`. A crafted zip with `../../etc/cron.d/x` entries will write outside the directory. Even though this file appears dead in this repo, it is on `main` and importable.
   *Fix:* iterate entries and validate `os.path.realpath(target).startswith(os.path.realpath(extract_dir))`, or use `tarfile.data_filter`/`zipfile.Path` with manual checks.

10. **Vendored Playwright auto-downloads Chromium at install** — Playwright 1.58.x pulls binaries from `playwright.azureedge.net` outside the npm registry trust chain. There is no `PLAYWRIGHT_BROWSERS_PATH` lockdown and the lockfile cannot pin those binary hashes. For an offline / restricted environment that is a supply-chain hole.
    *Fix:* document `npx playwright install --with-deps` separately, or pre-fetch and check hashes; consider `@playwright/test`-style headless-only browser bundles.

### Notes that did *not* qualify as findings
- I could not run `pip-audit` end-to-end (sandbox missing `python3-venv`); given the unpinned `numpy>=1.20, ollama>=0.3, pytest>=7.0, playwright>=1.40`, latest versions are clean as of 2026-06-05, but the lack of a lockfile means each `pip install` could regress.
- `coin.png` is a real image, not a steganographic payload that I could see in a quick `file`/visual pass; no embedded URLs found in `strings`.
- `decode_payload_playwright` launches Chromium with `channel="chrome"` first — fine, but on a corporate machine that hits the system Chrome with the user’s default profile if a non-default `executablePath` is later added.

---

## 4. TL;DR

| Axis | Score |
|---|---|
| Code quality / maintainability | **4 / 10** |
| Security posture | **6 / 10** |

**The 3 highest-impact fixes:**
1. Add a real `.gitignore`, delete `node_modules.zip` / `jabcode_repo.zip`, move `coin.png` to LFS, regenerate `jab_output/` on demand.
2. Decide what the Cursor-hook runtime under `scripts/` is doing in this repo — vendor it properly (own `package.json` + lockfile + tests) or remove it; today it half-works because of missing internal modules.
3. Replace the third-party `jabcode.org/scan` round-trip with a local decoder, and harden `gh_token.sh` + the “advisory” secret-scanning hooks (exit `2` to actually block, not just warn).
