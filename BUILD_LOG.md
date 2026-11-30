# Build Log

What was done at each step, decisions made, and what Claude got wrong and how it was caught.

## 2026-11-30 — Prompt 1: setup and data
- git repo, .gitignore, folder layout; `.venv` built from Anaconda Python 3.11.5 (system python3 is 3.9).
- `src/01_load.py` downloaded UCI Online Retail II and saved `data/processed/transactions_raw.parquet`.
- Checked: 1,067,371 rows, 2009-12-01 07:45 → 2011-12-09 12:50, 5,304 StockCodes, licence CC BY 4.0 (confirmed on the UCI page).
- Raw profile: cancellations 1.83% of rows (15.46% of invoices); Quantity/Price ≤ 0 2.41%; non-product codes 0.57%; missing Customer ID 22.77%; exact duplicates 34,335 (3.22%).
- Nothing found wrong in this step.

## 2026-11-30 — Prompt 2 (in progress): dashboard skeleton + AWS setup
**Done**
- `site/`: index.html with hash routing for the 5 SPEC pages, style.css, app.js, model.js (placeholder logistic model + SPEC EV formula), Chart.js 4.4.1 vendored in `site/vendor/`.
- `site/data/*.json`: overview, segments, predict, actions, model_card — all `"placeholder": true`, which shows a yellow banner on every page. Fake products are named PLACEHOLDER-1..3.
- Checked in headless Chrome at laptop width and at 390px (phone): all pages render, nav collapses to a menu, tables scroll inside their box.
- `scripts/deploy.sh`: `aws s3 sync site/ s3://$BUCKET --delete` + CloudFront invalidation; reads BUCKET and DISTRIBUTION_ID from `scripts/deploy.env` (gitignored by `*.env`).
- AWS: CLI 2.42.7 + uv installed in `~/.local/bin`; signed in with `aws login`, profile `pricing-dashboard`, region `eu-north-1` (new AWS experience, project account 102364304304).
- AWS Agent Toolkit installed (skills in `~/.claude/skills`, `aws-mcp` server in `~/.claude.json` with `AWS_MCP_PROXY_PROFILES=pricing-dashboard`). AWS starter rules appended to CLAUDE.md between markers.

**Mistakes caught**
- Negative money showed as "£-15"; fixed to "−£15".
- A first phone screenshot looked cut off. That was headless Chrome's minimum window width on macOS, not the site; re-tested inside a 390px iframe.

**Still to do (resume here)**
1. Ask the user's AWS help level (low/medium/high), required by the AWS rules in CLAUDE.md.
2. `aws sts get-caller-identity --profile pricing-dashboard` and `aws budgets describe-budgets --account-id 102364304304 --profile pricing-dashboard`; confirm the zero-spend budget alert exists.
3. Show every create command BEFORE running it: private S3 bucket in eu-north-1 + block public access, CloudFront Origin Access Control, distribution (default root object index.html), bucket policy allowing only that distribution.
4. Write `scripts/deploy.env`, run `scripts/deploy.sh`, put the CloudFront URL in README.md, commit.

**Unsure**
- Whether the new-experience project allows `aws budgets` from the CLI or only from AWS Settings — check in step 2.
- The toolkit wizard also added a SessionStart hook to `~/.claude/settings.json` (auto-updates AWS skills); the user was told and can ask for it to be removed.
