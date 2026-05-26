# AI Vision JAB Decode — Runbook

Repeatable steps for the `feature/ai-vision` workflow: replace PIL/OpenCV matrix extraction with Ollama `llama3.2-vision`, gate on acceptance tests and dual Composer review.

---

## 0. Before the plan (mandatory)

Add the GitHub personal access token to **macOS Keychain** and verify access. Do not store the PAT in this repo, `.env`, or git.

```bash
security add-generic-password \
  -a "$(whoami)" \
  -s "defcon33-gh-pat" \
  -w "YOUR_GITHUB_PAT" \
  -U
```

Verify:

```bash
security find-generic-password -s "defcon33-gh-pat" -w | wc -c   # expect > 0
source scripts/gh_token.sh
gh api user -q .login
```

If Keychain lookup or `gh` fails, **stop** — fix Keychain before any other step.

---

## 1. Fetch reference script (`secdata-ai`)

```bash
cd /path/to/defcon33
source scripts/gh_token.sh
mkdir -p vendor
gh api repos/mildshortagepositive/secdata-ai/contents/extract_screenshots.py -q .content \
  | base64 -d > vendor/extract_screenshots.py
```

Adapt `llama-vision` patterns from `vendor/extract_screenshots.py` into `jab_vision.py`.

---

## 2. Ollama vision model

```bash
ollama pull llama3.2-vision
```

Confirm Ollama is running (`ollama list`).

---

## 3. Branch

```bash
git checkout main
git pull
git checkout -b feature/ai-vision
```

---

## 4. Run matrix extraction

Use the coin image (e.g. `coin.png` from commit `ef0b718`):

```bash
export JAB_COIN_IMAGE=/path/to/coin.png
pip install -r requirements-jab.txt
python -m playwright install chromium
python jab_coin_decode.py "$JAB_COIN_IMAGE"
```

Options:

- `--matrix-only` — write `jab_output/matrix_4dir.csv` only
- `--demo` — synthetic grid without Ollama (CI / no GPU)

Outputs: `jab_output/matrix_4dir.csv`, candidate PNGs under `jab_output/`.

---

## 5. Acceptance tests

| ID | Requirement |
|----|-------------|
| **a** | `matrix.shape == (21, 21)` |
| **b** | Decoded payload starts with `http` (first byte `h` = `0x68` = `01101000`; see [README.md](README.md)) |

```bash
pytest tests/test_jab_acceptance.py -v
```

**Env vars:**

| Variable | Default | Use |
|----------|---------|-----|
| `JAB_USE_GOLDEN_MATRIX` | `1` | `1` = golden decode test; `0` = skip golden decode |
| `JAB_COIN_IMAGE` | `coin.png` | Coin image for vision tests and `jab_coin_decode.py` |

With golden matrix only (no Ollama) — default for CI:

```bash
JAB_USE_GOLDEN_MATRIX=1 pytest tests/test_jab_acceptance.py -v
```

Golden matrix shape + decode (`test_payload_starts_with_http`):

```bash
JAB_USE_GOLDEN_MATRIX=1 pytest tests/test_jab_acceptance.py -m decode -v
```

Vision matrix shape only (requires running Ollama):

```bash
pytest tests/test_jab_acceptance.py -m vision -v
```

Vision matrix + decode E2E (Ollama + Playwright + network; both markers on one test):

```bash
pytest tests/test_jab_acceptance.py -m "vision and decode" -v
```

If **(a)** or **(b)** fails, return to step 4 (fix vision prompt/parsing/decode) and re-run.

---

## 6. Sub-agent code review (score ≥ 9)

Run **two parallel** reviews with different models:

| Agent | Model | Focus |
|-------|--------|--------|
| Reviewer A | `composer-2` | Correctness, acceptance, JSON contract, no PIL/OpenCV |
| Reviewer B | `composer-2.5` | Maintainability, deps, tests |

**Stop rule:** If **either** score &lt; **9**, do not merge — fix code and re-run steps 4–6.

---

## 7. Pull request

```bash
source scripts/gh_token.sh
git push -u origin feature/ai-vision
gh pr create --title "AI vision: replace PIL/OpenCV with llama3.2-vision" --body "$(cat <<'EOF'
## Summary
- Replace PIL/OpenCV bee orientation extraction with Ollama llama3.2-vision
- GitHub PAT from macOS Keychain (defcon33-gh-pat)
- Acceptance: 21×21 matrix + decoded payload prefix `http`

## Test plan
- [ ] Keychain + `scripts/gh_token.sh` verified
- [ ] `pytest tests/test_jab_acceptance.py`
- [ ] Composer 2 + Composer 2.5 review both ≥ 9

EOF
)"
```

---

## 8. Retry loop

```mermaid
flowchart TD
  keychain[Keychain_PAT]
  impl[Implement_or_fix]
  tests[Acceptance_a_and_b]
  review[Composer2_and_Composer2_5]
  pr[Open_PR]
  keychain --> impl
  impl --> tests
  tests -->|fail| impl
  tests -->|pass| review
  review -->|score_lt_9| impl
  review -->|score_gte_9| pr
```

---

## Files touched

| File | Role |
|------|------|
| `scripts/gh_token.sh` | Export `GH_TOKEN` from Keychain |
| `jab_vision.py` | Ollama vision matrix extraction |
| `jab_coin_decode.py` | CLI orchestration (no PIL/OpenCV) |
| `jab_decode.py` | Matrix → JAB scan → payload check |
| `tests/test_jab_acceptance.py` | Tests (a) and (b) |
| `requirements-jab.txt` | `ollama`, `pytest`, `numpy` |
| `vendor/extract_screenshots.py` | Reference from `secdata-ai` |

---

## Permissions

Run Ollama, Playwright, Keychain, and `gh` with full permissions when automating in Cursor (`required_permissions: ["all"]`).
