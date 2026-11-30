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

**Unsure**
- Whether the new-experience project allows `aws budgets` from the CLI or only from AWS Settings — check in step 2.
- The toolkit wizard also added a SessionStart hook to `~/.claude/settings.json` (auto-updates AWS skills); the user was told and can ask for it to be removed.

## 2026-11-30 — Prompt 2 (continued): AWS deploy
**Done**
- AWS help level set to MEDIUM (saved in the CLAUDE.md AWS rules block).
- Checks: identity OK (account 102364304304). `describe-budgets` returned **no budgets**, so the zero-spend alert did NOT exist on this account (Project 1 was on a different account). Account is on the AWS Free plan ($100 credits until 2027-05-30), so no card charges are possible.
- With approval, created: `zero-spend` budget (alert when actual monthly spend > $0.01, emails the user), private bucket `pricing-dashboard-102364304304` in eu-north-1 with all public access blocked, Origin Access Control `E27IARNYOOBSGB`.
- `CreateDistribution` failed: *AccessDenied: Your account must be verified before you can add new CloudFront resources.* New accounts need AWS Support to verify before using CloudFront.
- User chose a temporary fallback to get a link for 1 Dec: S3 static website hosting + public-read bucket policy (ACL blocks kept on). Live: http://pricing-dashboard-102364304304.s3-website.eu-north-1.amazonaws.com — checked all files return 200 with correct content types.
- `scripts/deploy.sh` now skips the CloudFront invalidation when `DISTRIBUTION_ID` is empty, and defaults `AWS_PROFILE` to pricing-dashboard. `scripts/deploy.env` (gitignored) holds the bucket name.

## 2026-11-30 — Decision: S3 static website is the final hosting (no CloudFront)
**Decision:** the public S3 static website set up above is now the final hosting. CloudFront is dropped.
**Why:** the AWS account is not verified for CloudFront (`CreateDistribution` → AccessDenied, needs AWS Support verification), and the lecturer approved hosting without it. SPEC.md (Dashboard and Cost sections) was updated by the user to match.
**Done**
- Deleted the unused Origin Access Control `E27IARNYOOBSGB` (no distribution ever used it). Nothing new created in AWS.
- Bucket policy statement renamed from `TemporaryPublicReadUntilCloudFront` to `PublicReadForStaticWebsite`; permissions unchanged: only `s3:GetObject` on `arn:aws:s3:::pricing-dashboard-102364304304/*`. Public ACLs stay blocked.
- Checked bucket contents: only the 10 site files (index.html, app.js, model.js, style.css, vendor/chart.umd.min.js, data/*.json placeholder files from `site/data/`). No raw/processed data, no artifacts/, no Customer IDs ("customer" appears nowhere in the site's JSON/JS/HTML).
- `scripts/deploy.sh` simplified to S3 sync only (CloudFront invalidation and DISTRIBUTION_ID removed).
- README.md: "temporary" note removed; S3 website link is the live link.
**Trade-offs accepted:** HTTP only (no HTTPS), and the bucket is public-read, so anything put in `site/` becomes public. Rule from now on: never put Customer IDs or raw data in `site/`.
