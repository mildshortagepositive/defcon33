# Code Review — `main` branch

Date: 2026-05-28 (automated)
Reviewer: Claude (Cloud Agent, cron-triggered)
Branch reviewed: `main` @ `8c7c1ad`
Working branch: `cursor/codebase-review-and-security-c06c`

---

## TL;DR

| Axis | Score (0–10) |
|---|---|
| Overall code quality / hygiene | **4.0 / 10** |
| Security posture | **5.0 / 10** |

The puzzle-solving Python pipeline (JAB decode) is small, readable, and reasonably well-documented. The repo is dragged down by ~30× larger volume of unrelated "ECC hook runtime" JavaScript scaffolding copied wholesale from another project, large committed binaries (PNGs, zips, even a zipped `node_modules`), a missing `.gitignore`, and a couple of real security smells in helper scripts. Nothing is catastrophic — there are no remote-code-execution sinks fed by user input — but the repo is not in a shippable shape.

---

## Scope

Files reviewed (significant ones):

- Python pipeline: `jab_coin_decode.py`, `jab_decode.py`, `jab_png.py`, `jab_vision.py`, `vendor/extract_screenshots.py`
- Node scanner: `jab_scan_upload.js`, `package.json`, `package-lock.json`
- Hooks runtime: `.cursor/hooks/*.js`, `.cursor/hooks.json`, `scripts/lib/utils.js`, `scripts/hooks/session-start.js`, `scripts/lib/install-executor.js` (sampled)
- Tests: `tests/test_jab_acceptance.py`, `tests/test_session_start_mode.js`, `tests/test_hooks_session_start.py`
- Scripts: `scripts/gh_token.sh`, `scripts/test-cursor-hooks-smoke.sh`
- Docs: `README.md`, `JAB_DECODE_README.md`, `steps.md`

Repo metrics:

- 215 files in git, **103 of them are generated PNGs** under `jab_output/`.
- Large binaries committed: `coin.png` (13 MB), `jabcode_repo.zip` (10 MB), `node_modules.zip` (3.9 MB).
- 56 `.js` files under `scripts/lib/` (≈11k LOC of hook runtime that is unrelated to the puzzle).
- `.gitignore` is **absent**.

---

## 1. Code Review

### Overall score: **4.0 / 10**

- +3 — JAB Python code (`jab_coin_decode.py`, `jab_decode.py`, `jab_png.py`, `jab_vision.py`) is short, typed, has docstrings, and isolated dependencies (`requirements-jab.txt`).
- +1 — Tests exist with sensible markers (`vision`, `decode`) and a golden-matrix CI path.
- +0.5 — Cross-platform Node hook utilities have inline rationale comments.
- −2 — Repo identity is unclear: `package.json` `"name": "_test"`, `"description": "testing"`, ISC license, points at a `_test` GitHub repo — looks abandoned.
- −1.5 — Massive amount of code (~11k LOC under `scripts/lib/`) clearly copied from a different "ECC" project; not used by the JAB pipeline but ships with it.
- −1 — Multiple committed binaries and a zipped `node_modules`.

### Top 10 issues (ranked)

1. **`node_modules.zip` committed to the repo (3.9 MB).** Versioning a zipped `node_modules` is the single clearest "do not do this" smell in JS projects. Remove and rely on `package-lock.json` + `npm ci`.

2. **No `.gitignore`.** The repo currently has nothing stopping `__pycache__/`, `.pytest_cache/`, `node_modules/`, `.venv/`, `*.log`, `.env`, OS junk, and scan artifacts from being committed. The 103 PNGs under `jab_output/` and the two large zips are direct consequences.

3. **Unrelated "ECC hook runtime" dwarfs the puzzle code.** 56 JS files / ~11k LOC of session-management, install-executor, manifest, and state-store scaffolding lives in `scripts/lib/` and is wired up by `.cursor/hooks/*` but has no relevance to the 21×21 JAB decode goal stated in the README. This blows up scope, security surface, and review cost. Either delete or move to its own package.

4. **`package.json` is mislabeled and lists unused dependencies.** Name `"_test"`, ISC license, no real description; `jpeg-js` and `pngjs` are declared but never `require`d anywhere (only `playwright` is used in `jab_scan_upload.js`). Drop unused deps, rename, set a real license and description.

5. **103 derived PNGs committed under `jab_output/`.** `jab_coin_decode.py` regenerates these on every run (`generate_candidate_pngs`). Build artifacts in git make diffs noisy and bloat clones. Add `jab_output/*.png` to `.gitignore` and only commit `matrix_4dir.csv` if it must be golden.

6. **Brittle external coupling: brute-force decode hits `jabcode.org/scan` for 96 candidates.** `jab_decode.py` and `jab_scan_upload.js` open Playwright, upload up to 96 PNGs, and parse the response DOM with regex. This is slow (96 × 1.5 s = ~2 min minimum), fragile to any UI change on jabcode.org, and an unstated dependency on a third-party service. The `JAB_DECODE_README.md` already mentions a local C reader — use it for CI.

7. **Cyclic / fragile cross-imports between top-level scripts.** `jab_decode.py` imports `matrix_to_color_image, rotate_matrix_90` from `jab_coin_decode`, and `jab_coin_decode.py` does a late `from jab_png import save_rgb` inside a function. The flat top-level layout (`jab_*.py`) is the root cause. Package these as `jab/decode.py`, `jab/vision.py`, etc. with a single shared `palette.py`.

8. **Silent `except` clauses lose useful errors.**
   - `.cursor/hooks/before-shell-execution.js` swallows the whole body with `} catch { /* noop */ }` after `JSON.parse`, masking real bugs.
   - `.cursor/hooks/stop.js` does `JSON.parse(raw || '{}')` without a try/catch and relies on the outer `.catch(() => process.exit(0))` to swallow parse errors — same outcome.
   - `vendor/extract_screenshots.py`'s `except Exception` blocks bury extraction errors as `print()` warnings.
   Replace with narrow exception handling and at least `console.error()` once before falling through.

9. **Documentation overshoot relative to code.** `README.md`, `JAB_DECODE_README.md`, and `steps.md` total ~600 lines for ~300 lines of actual JAB code; they redundantly explain the same pipeline. Consolidate into one README and prune the rest. `steps.md` even contains a numbered "Sub-agent code review (score ≥ 9)" gate that prescribes process inside the repo — it belongs in a CONTRIBUTING.md or wiki.

10. **`scripts/test-cursor-hooks-smoke.sh` is the only hook test infra and exit codes are noisy.** Inside the failing branch it prints `exit $?` after the `if/else`, but `$?` will read the most recent command, not the failing `node` exit code. Capture the status into a variable before printing. Also, the smoke script is bash-only on a codebase that markets itself as cross-platform — pair with a Node-based equivalent runnable on Windows CI.

#### Nice-to-haves (not in the top 10)

- Tests in `tests/` mix Python (pytest) and Node (`node --test`) discovery — `pytest.ini` declares only Python markers; a `package.json` `test` script that runs both would be welcome.
- `jab_vision.py` retries up to 3× with stricter prompts but never lowers temperature or pins seed — flaky in CI.
- `jab_decode.py` constant `PAGE_URLS` is a denylist that hard-codes `jabcode.org` URLs in two languages (also in `jab_scan_upload.js`) — factor out.
- Type hints exist on Python but not consistently (`vendor/extract_screenshots.py` uses `Dict[str, Any]` everywhere; the rest uses PEP 604 `int | None`).
- `runCommand` in `scripts/lib/utils.js` rejects shell metacharacters but still uses `execSync` with a shell. Prefer `execFileSync` everywhere.

---

## 2. Security Review

### Overall score: **5.0 / 10**

No critical RCE, SQLi, SSRF, or auth-bypass paths were found. The findings below are mostly handling/hygiene issues that would matter if any of these scripts were exposed to untrusted input. Adversarial input here is largely limited to: the coin image, a zip dropped in `files/`, a JSON payload from Cursor over a local pipe, and the contents of the rendered page at `jabcode.org`.

### Vulnerabilities / weaknesses (ranked)

1. **Zip Slip / unrestricted `zipfile.extractall` — `vendor/extract_screenshots.py:362, 390`.**
   ```python
   with zipfile.ZipFile(candidate, "r") as zip_ref:
       zip_ref.extractall(extract_dir)
   ```
   A crafted zip with `../` entries can write anywhere the process can write. Mitigate by validating each `ZipInfo.filename` against the destination root (`os.path.realpath(os.path.join(dest, name)).startswith(realpath(dest))`) before extracting. Severity: **Medium** (requires attacker-controlled zip dropped in `files/` or `file/`).

2. **`runCommand` still uses `execSync` with a shell (`scripts/lib/utils.js:447`).**
   It enforces a prefix allowlist (`git `, `node `, `npx `, …) and rejects shell metacharacters in the unquoted portion, which is good defense in depth, but the cleanest fix is to switch to `execFileSync(argv0, args)` and skip the shell entirely. The current regex (`/[;|&\n]/.test(unquoted)`) is not airtight against newlines hidden in argument values fed from `git` output (e.g. branch names with `\n` — unusual, but possible). Severity: **Low** in current usage (all callers pass hardcoded strings), **Medium** if a refactor ever passes user data.

3. **Symlink-following file write via `findProjectRoot`/`replaceInFile`.**
   `scripts/lib/utils.js:replaceInFile` and `writeFile` blindly `fs.writeFileSync` the resolved path. If an attacker can plant a symlink at a path the hook will write to (e.g. inside a checked-out repo), they can clobber another file. Hooks generally run inside the user's workspace, which limits exposure. Severity: **Low**.

4. **Sensitive-file detection is regex-only and bypassable.**
   `.cursor/hooks/before-read-file.js` and `before-tab-file-read.js` reject paths matching `/\.(env|key|pem)$|\.env\.|credentials|secret/i`. This will miss:
   - `.npmrc` (contains `_authToken`).
   - `id_rsa`, `id_ed25519` (SSH private keys).
   - `~/.aws/credentials` matches "credentials" — good — but `~/.config/gcloud/application_default_credentials.json` only matches via "credentials".
   - `wp-config.php`, `settings.py`, `.git-credentials`.
   Tighten the patterns or, better, switch to a deny-by-default model with a small allowlist for tab reads. Severity: **Low–Medium** (informational guards only; not a hard isolation boundary).

5. **Secret detection in `before-submit-prompt.js` is advisory and incomplete.**
   It detects `sk-…`, `ghp_…`, `AKIA…`, `xox[bpsa]-…`, and `BEGIN PRIVATE KEY`, but misses GitHub fine-grained PATs (`github_pat_…`), GitLab tokens (`glpat-…`), Stripe (`sk_live_…`), Slack new format, Anthropic (`sk-ant-…`), JWT-style bearer tokens, Google OAuth refresh tokens, Azure SAS, and base64-encoded blobs that wrap any of the above. It also only `console.error`s — does not block. Severity: **Informational**.

6. **`coin.png` (13 MB) and other binaries shipped without source/provenance.**
   The decoder pipeline blindly reads any `coin.png` from the working directory or `$JAB_COIN_IMAGE`. Pillow/OpenCV are not used (good — the project deliberately avoided them), but the Ollama call sends the local file path off to a model — usually local, **but if `OLLAMA_HOST` points at a remote server the image is exfiltrated**. Document this. Severity: **Informational**.

7. **`jab_scan_upload.js` and `jab_decode.py` upload local PNGs to `https://jabcode.org/scan/` for every candidate, then parse the rendered page with regex (`/https?:\/\/[^\s"'<>)\]]+/g`).**
   The decoded URL is treated as authoritative output and printed to the console. A malicious page response could inject confusing URLs; downstream automation must not auto-visit or auto-fetch. Severity: **Low**, but call it out in the README.

8. **`process.exit(2)` blocking exit propagated through `adapter.runExistingHook`.**
   `.cursor/hooks/adapter.js:54` does `if (e.status === 2) process.exit(2);`. Good — it preserves the blocking semantic. But child stderr is discarded, so the user never sees *why* a hook blocked. Capture and forward stderr before exiting.

9. **`scripts/gh_token.sh` exports GH PATs into environment.**
   It pulls from the macOS Keychain (`defcon33-gh-pat`) and `export`s `GH_TOKEN` and `GITHUB_TOKEN`. That's standard, but every subprocess in the same shell now sees the token, including any later `npm`/`gh`/CLI invocation. Use `gh auth login --with-token` or process-scoped env. Also note: `steps.md` instructs users to paste their literal PAT into a shell command — that's a leak vector in shell history files.

10. **Dependency surface and supply-chain.**
    - `package.json` pins to `^1.58.2` of Playwright, which downloads browsers via post-install scripts — known supply-chain consideration; pin with `package-lock.json` (done) and prefer `npm ci`.
    - `requirements-jab.txt` uses unbounded `>=` constraints (`numpy>=1.20`, `ollama>=0.3`, `pytest>=7.0`, `playwright>=1.40`). Pin upper bounds for reproducibility. Severity: **Low**.

### What I checked and did **not** find

- No `eval()`, `new Function(…)`, or `vm.runInNewContext(…)` anywhere in the JS.
- No `child_process.exec(${userInput})`-style injection; all `child_process` callers either use `execFileSync`/`spawnSync` with argument arrays or the constrained `runCommand` allowlist.
- No hardcoded credentials, API keys, or tokens in the repo (verified by grep over JS/PY/MD/SH; only references in regex patterns and documentation).
- No SQL — there is a `scripts/lib/state-store/` but I did not find direct query interpolation in the sampled files.
- No `http://` URLs used for security-relevant traffic; the few HTTP fetches use HTTPS.
- No obvious prototype-pollution sinks (`Object.assign({}, untrusted)`-style merges with attacker keys).

---

## Recommended next steps (ordered, smallest first)

1. Add a real `.gitignore` (Node + Python + macOS + `jab_output/*.png`).
2. Delete `node_modules.zip` from the repo. If the goal is offline install, document `npm ci --offline` plus a cache tarball instead.
3. Decide whether the `scripts/lib/` ECC hook runtime belongs here. If yes, give it its own README, version, and tests; if no, extract it.
4. Rename `package.json` (`name`, `description`, `license`, `repository`) and drop unused `jpeg-js`/`pngjs`.
5. Wrap `zipfile.extractall` calls in `vendor/extract_screenshots.py` with a path-traversal guard.
6. Capture and surface child-hook stderr in `adapter.runExistingHook` before re-exiting.
7. Pin Python requirement upper bounds.
8. Move the brute-force scan path off `jabcode.org` to a local C reader for CI; keep Playwright as an opt-in.

---

## Scoring rubric used

- **9–10:** Production-grade, low-friction onboarding, robust tests, hygiene, security-by-default.
- **7–8:** Solid for its niche, minor polish needed.
- **5–6:** Works, but visible smell and friction.
- **3–4:** Functional but with multiple structural issues; new contributors will stumble.
- **0–2:** Unsafe or non-functional.

This repo lands at **4.0** on code quality and **5.0** on security: the core pipeline is fine, but the surrounding scaffolding and committed artifacts pull both scores down.
