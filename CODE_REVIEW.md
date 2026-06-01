# Code Review — `main` branch

_Date: 2026-06-01 (UTC) — automated cron review_
_Repo HEAD reviewed: `8c7c1ad` "Harden session hooks with shared stdin reader and Cursor stdout forwarding."_

---

## Scope and high‑level read

The repository is two projects fused together:

1. **The actual project** — a JAB-Code coin decoder for the Intigriti DEFCON33 bug‑bounty coin. ~500 LoC of Python + a Playwright uploader in JS.
   - `jab_coin_decode.py`, `jab_decode.py`, `jab_vision.py`, `jab_png.py`, `jab_scan_upload.js`, `vendor/extract_screenshots.py`, `tests/test_jab_acceptance.py`.
2. **Vendored "ECC" Cursor‑hook runtime** — ~11 kLoC under `scripts/lib/` and `scripts/hooks/` plus `.cursor/hooks/*` that wire Cursor IDE events to Claude‑Code‑style hooks. Almost none of it is exercised by the JAB pipeline; it is dead weight from the JAB project's perspective.

Net counted code: `12,672` lines (excluding `node_modules/`, the bundled zips, and the 100 generated candidate PNGs).

## Overall code‑quality score: **4 / 10**

Justification: the JAB pipeline code itself is clean, small, and reasonably documented (≈ 7/10 in isolation), but the repository as a whole is dragged down by misleading package metadata, large binaries in git, ~11 kLoC of unused vendored infrastructure, no `.gitignore`, no CI, and tests that only run end‑to‑end against a third‑party site.

### Top 10 code‑quality issues

| # | Severity | Issue |
|---|----------|-------|
| 1 | High | **`package.json` metadata is wrong** — `name: "_test"`, `description: "testing"`, `repository.url: github.com/mildshortagepositive/_test`. None of it matches the JAB decoder. Will break npm publish, confuses tooling, makes the repo look abandoned. |
| 2 | High | **No `.gitignore`**. Anything dropped in the working tree (`venv/`, `.env`, scratch PNGs, IDE files) will be committed by accident. Already happened: `node_modules.zip` and `jabcode_repo.zip` are in git. |
| 3 | High | **~28 MB of binaries committed**: `coin.png` (13 MB), `jabcode_repo.zip` (11 MB), `node_modules.zip` (3.8 MB), 103 generated PNGs in `jab_output/` (most are deterministic and reproducible from `matrix_4dir.csv`). Use Git LFS for the coin photo and gitignore the rest. |
| 4 | High | **~11 kLoC of unused "ECC" runtime** under `scripts/lib/` (`install-executor.js` 738 LoC, `install-lifecycle.js` 1,226 LoC, `tmux-worktree-orchestrator.js` 598 LoC, `session-manager.js`, `skill-evolution/`, `state-store/`, etc.). Nothing in the JAB pipeline imports it. Empty placeholder files exist (`scripts/lib/install`, `install-targets`, `session-adapters`, `skill-evolution`, `skill-improvement`, `state-store` — all zero bytes). Either move to a separate repo / git submodule or delete. |
| 5 | Medium | **Docs disagree with the code about permutation count.** `README.md` says "4 rotations × 24 permutations until one produces a decodable JAB image" (→ 96 images); `JAB_DECODE_README.md` says "4 rotations × 6 permutations = 24 images". Actual code (`itertools.permutations(range(4))`) emits 4·24 = **96** files, and `ls jab_output/*.png` returns 103. Fix the docs and the table. |
| 6 | Medium | **Tests are E2E only and depend on a live third party.** `tests/test_jab_acceptance.py::test_payload_starts_with_http` spins up Playwright, hits `https://jabcode.org/scan/`, and parses HTML text. There is no offline path, no mocked DOM, and the assertion `payload[:4].lower() == "http"` will trivially pass for any phishing URL the page might return. Add a unit test on the bit/byte mapping using a vendored JAB reference fixture. |
| 7 | Medium | **Unpinned Python deps.** `requirements-jab.txt` is `numpy>=1.20`, `ollama>=0.3`, `pytest>=7.0`, `playwright>=1.40` — lower bounds only, no upper pin or lockfile. Builds are not reproducible; a future major release of any of these will silently break the pipeline. Use a `requirements.lock` (`pip-compile`) or `uv lock`. |
| 8 | Medium | **Ad‑hoc CLI parsing in `jab_coin_decode.py`.** `flags = set(sys.argv[1:])` plus `argv = [a for a in sys.argv[1:] if not a.startswith("-")]` works but is brittle (e.g., `--matrix-only=true` would silently be ignored). Replace with `argparse`. Same critique applies to `jab_scan_upload.js`. |
| 9 | Low | **`jab_png.py` rolls its own PNG writer.** Acceptable since the dep budget is tight and the file is small (37 LoC), but `pngjs` is already in `package.json` and `numpy` ships nothing here. The custom writer skips dimension limits and uses `zlib.compress(raw, 9)` (maximum) on every call — wasteful for 252×252 images × 96 frames. Drop to level 6 or use Pillow if it's reintroduced. |
| 10 | Low | **No linter / formatter config in repo.** No `ruff.toml`, `pyproject.toml`, `.eslintrc`, `prettier`, or pre‑commit. The bundled ECC hooks reference formatters that aren't configured. Add `ruff` for Python and `eslint`/`prettier` for JS, and wire a minimal GitHub Action. |

### Honorable mentions (not in the top 10)

- `pytest.ini` registers `vision` and `decode` markers but no `addopts = -ra --strict-markers`. Easy free win.
- `scripts/gh_token.sh` is macOS‑only (`security find-generic-password`) but is recommended in the README without a Linux/Windows fallback.
- `jab_decode.py` and `jab_scan_upload.js` duplicate the URL‑extraction logic (regex + filter + dedupe). Move to a shared module or pick one implementation.
- `tests/__init__.py` is the only `__init__.py` and is empty — fine, but the package‑detection contract in `pytest` should be explicit via `tool.pytest.ini_options` or `conftest.py`.

---

## Security review

### Security score: **6.5 / 10**

The project is not network‑facing and runs as a one‑shot CLI on a developer machine, so the blast radius is small. `npm audit` returns **0 vulnerabilities** on the locked dependency tree (`jpeg-js@0.4.4`, `pngjs@7.0.0`, `playwright@1.58.2`). The remaining concerns are mostly defensive‑programming gaps that future contributors will likely trip on.

### Vulnerabilities and concerns (worst → least)

| # | CVSS‑ish | Where | Issue |
|---|----------|-------|-------|
| 1 | Medium (local) | `scripts/lib/utils.js` → `runCommand()` | Uses `execSync(cmd, …)` with implicit `shell:true`. Mitigation is a prefix allowlist (`git `, `node `, `npx `, `which `, `where `) plus a metacharacter regex (`/[;\|&\n]/` on unquoted parts, `/[\`$]/` everywhere). This is OK for the current call sites (all hardcoded), but the function is exported from `utils.js` and any future caller that forwards user input will be vulnerable. The "unquoted" detector is a regex, not a real shell parser, so escaped quotes can defeat it. Fix: replace with `spawnSync(bin, argv, { shell: false })` and remove the string‑command API entirely. |
| 2 | Medium | `jab_vision.py::_extract_json_from_content`, `vendor/extract_screenshots.py::_extract_json_from_content` | Regex `\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}` with `re.DOTALL` over arbitrary LLM output. Classic catastrophic‑backtracking shape on unbalanced/nested braces — an adversarial or just unlucky model response can hang the process. Fix: use a real bracket‑balanced scanner (single linear pass), or parse with `json.JSONDecoder().raw_decode` and slide a cursor. |
| 3 | Low | `scripts/hooks/session-end.js` | `transcript_path` is taken straight from stdin JSON or `CLAUDE_TRANSCRIPT_PATH`, then passed to `fs.existsSync()` / `readFile()` with no realpath check or sandbox. In‑process it is "trusted" Cursor input, but any process able to forge a hook payload (or set the env var) can cause arbitrary file reads into the session summary, which is then re‑injected into Claude's context. Fix: resolve to realpath and require the path to live under the user's transcripts root. |
| 4 | Low | `scripts/lib/install-executor.js`, `scripts/lib/install-state.js`, `scripts/lib/install-lifecycle.js` | These accept JSON state files from disk and execute install plans that touch `~/.cursor/…` and `~/.claude/…`. Currently unused by the JAB pipeline but the code paths are loaded by `require()` graph if a hook triggers them. Either gate them behind an explicit feature flag or remove. |
| 5 | Low | `scripts/gh_token.sh` | Pulls a GitHub PAT from macOS Keychain and exports it as `GH_TOKEN` / `GITHUB_TOKEN`. The token then propagates to every child process for the rest of the shell session and is visible in `/proc/<pid>/environ` to anyone on the same UID. Documented pattern, but should warn the user to `unset GH_TOKEN` after use, and avoid exporting if not needed. |
| 6 | Low | `jab_decode.py`, `jab_scan_upload.js` | The decoded "answer" is whatever URL the third‑party `jabcode.org/scan` page renders back. If that page were compromised, the test would happily return a phishing URL and `payload[:4].lower() == "http"` would still pass. Mitigation: verify against the known expected URL (`https://www.sit.fraunhofer.de/`) in the golden test, and consider linking the JAB C reader as Option B instead of the web scraper. |
| 7 | Low | `node_modules.zip` committed | Shipped binaries can drift from `package-lock.json` (today they match: 0 audit vulns), but a future contributor who unzips and uses the cached `node_modules/` will silently bypass `npm ci` and miss future security advisories. Delete the zip; rely on `npm ci`. |
| 8 | Info | `requirements-jab.txt` | No hash pinning, very loose `>=` bounds. A typosquat or compromised release of `ollama` or `playwright` (both transitive‑heavy) would be installed with no integrity check. Use `pip-compile --generate-hashes` (or `uv pip compile`). |
| 9 | Info | `jab_scan_upload.js` | Launches Playwright with `channel: 'chrome'` then falls back to the bundled Chromium. No certificate pinning on the `jabcode.org` request — fine for a local dev tool, worth noting if this ever ships server‑side. |
| 10 | Info | `.cursor/hooks/before-submit-prompt.js` | Secret‑in‑prompt detector only checks five patterns (`sk-`, `ghp_`, `AKIA`, `xox[bpsa]-`, PEM private keys). Misses `xoxe-`, `glpat-`, Slack v2 (`xoxe.xoxs-`), Stripe `sk_live_`, Google `AIza`, etc. Either extend the list or drop the false confidence; a regex sieve cannot replace `trufflehog`/`gitleaks`. |

### Tooling results

- `npm audit` (root `package.json` / `package-lock.json`): **0 vulnerabilities** across all severities, 5 prod deps + 1 optional.
- `pip-audit` could not run in this sandbox (no `python3-venv`), so the Python deps were not scanned. **Action item:** run `pip-audit -r requirements-jab.txt` in CI.
- No exposed secrets found in the working tree (`grep -i password|secret|token|api_key` hits only docs, hooks, and `gh_token.sh`, which references — not stores — a token).

---

## Suggested fix order

1. Write a `.gitignore` (`node_modules/`, `jab_output/jab_4dir_rot*_perm*.png`, `*.zip`, `__pycache__/`, `.venv/`, `.DS_Store`). Then `git rm --cached` the binaries.
2. Fix `package.json` metadata (name, description, repository, license) so the repo stops identifying as `_test`.
3. Pin Python deps (`pip-compile --generate-hashes`) and add a minimal GitHub Actions workflow that runs `pytest -m "not vision and not decode"` + `npm audit` + `pip-audit`.
4. Remove the unused `scripts/lib/install*`, `tmux-worktree-orchestrator.js`, `skill-evolution/`, `state-store/`, and empty placeholder files, **or** move them to a separate repository and consume as a dependency.
5. Replace `runCommand(cmd: string)` in `scripts/lib/utils.js` with `spawnSync(bin, argv)` and delete the allowlist regex.
6. Replace the brace‑matching regex in `jab_vision.py` with a linear scanner (also patch `vendor/extract_screenshots.py`).
7. Reconcile the README permutation count; switch `test_payload_starts_with_http` to an offline JAB reference decoder.
