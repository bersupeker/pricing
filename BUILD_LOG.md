# Build Log

What was done at each step, decisions made, and what Claude got wrong and how it was caught.

## Summary: what Claude got wrong and how it was caught
Each item is described in full in the dated entry named in brackets.

| # | What went wrong | How it was caught | Fix |
|---|---|---|---|
| 1 | Negative money shown as "£-15" (twice: on the site, and later in MODEL_CARD.md) | Screenshots; `--dry-run` output (Prompt 2, Prompt 6) | Format as "−£15" |
| 2 | Pink restyle: white on strong pink at exactly 4.5:1, pink text on pink cards (4.1:1), amber text failing, form borders too faint (1.6:1) | WCAG contrast computed for every text/background pair (Restyle) | Bold text, darker pink #C2006A for text, amber only as a pill background, stronger input outline |
| 3 | Missing-value rates included burn-in rows | Reviewing the panel summary (Prompt 3) | Rates computed on train/validation/live only |
| 4 | Lag features named `units_t1`/`units_t2` looked like t+1 leakage | The user's Prompt 4 check | Renamed to `units_lag1`/`units_lag2`; leakage test and training rerun, results identical |
| 5 | Segment names didn't fit the profiles: "Christmas seasonals" included hot water bottles, and "mid-range" was above-average price | Checking product names and medians per segment; the user's Prompt 5 check | Renamed ("Christmas & winter seasonals", "Higher-price steady sellers", …); assertions now test each name against its profile |
| 6 | The Customer ID grep flagged MODEL_CARD.md (it only *mentions* Customer ID); products.json was 2.7 MB | `--dry-run` before touching the test set (Prompt 6) | Grep scoped to published/stored files (`site/`, `artifacts/`); features stored as lists |
| 7 | Rounding published inputs to 6 digits moved one product across a tree split (p off by 0.003) | Extra check in the parity test over all 2,701 published products (Prompt 7) | Full-precision features in products.json; `--refresh-live` rebuild without touching test |
| 8 | Segments page claimed the elbow "flattens after 4–5" | Reading the actual inertia values (Prompt 8) | Text now says no chart gives a clear k; k = 5 is a business choice |
| 9 | "Where it fails" compared slices by PR-AUC, which depends on each slice's stall rate. Every price band was flagged, and the Prompt 6 write-up wrongly said year-round bestsellers rank worse | Seeing all price bands flagged on the model card; comparing ROC-AUC per slice (Prompt 8) | Flags use ROC-AUC + calibration gap; MODEL_CARD.md and the site corrected |
| 10 | Pages deploy failed on first attempts (missing artifact), patched by re-runs three times before the cause was fixed | Watching every deploy until it was green (Hosting, Prompt 7, Prompt 8) | Separate build and deploy jobs (GitHub's template) |
| 11 | CSV used comma + dot, which Excel in a Turkish-region Mac splits wrongly; a browser "auto" detection didn't work | The user's Excel check; a locale test in Chrome (Prompt 8 checks) | Explicit "Excel, decimal-comma region" format; opened in Excel: 11 columns × 2,701 rows |
| 12 | My own UI test page had no charset, so "£" and "—" were misread and 3 checks failed | Failing checks investigated before trusting them (Prompt 8) | Test page fixed; all 18 checks pass |
| 13 | **Claude (chat, SPEC/PROMPTS):** SPEC.md "Repo deliverables" left out the two-page decision memo (PDF) and the presentation slides from the brief's hand-in list. Prompt 9's final check then reported the memo as "not in SPEC's list" instead of as missing | **Caught by me (user)**, by re-reading the hand-in section of the brief | Memo prompt (Prompt 10) and `memo/` folder: done (Decision memo). Memo and slides added to SPEC.md "Repo deliverables": done (User corrections). Slides themselves: planned |
| 14 | The repo was left public, but the brief requires a private repo shared with the lecturer; the final check left it as "user decides" | **Caught by me (user)** | Separate private hand-in repo `bp.pricing.pv` (Prompt 11): done (Private hand-in repo). The public repo stays only for GitHub Pages hosting |
| 15 | The dashboard only shows 2011 months (test Aug–Oct 2011, live month Nov 2011 → Dec 2011) and nowhere states the full data period, so it looked as if the data covered only 2011 | **Caught by me (user)**, asking whether the data is 2011 only. Checked: Dec 2009 – Dec 2011 (1,067,371 rows), training from Mar 2010 | Data period and back-test framing stated on the Overview page, in the memo and in README.md: done (User corrections) |
| 16 | **Claude (chat, SPEC/PROMPTS):** suggested slide wording "I take the role of its pricing manager", which reads as if I pretend to be the manager | **Caught by me (user)**, asking whether we are supposed to assume being a manager | Wording is now "This dashboard is built for the pricing manager of this retailer; using its real 2009-2011 transactions I test what would have happened if they had used it". Memo and README: done (User corrections). Slides: planned |

### Changes I asked for (not mistakes)
- **Hosting:** CloudFront was blocked by AWS account verification, so we moved to an S3 static website (lecturer approved), then to GitHub Pages (HTTPS) as the main link. Entries: "Decision: S3 static website is the final hosting", "Hosting: GitHub Pages added as the main link"; commits `db19f3c`, `25dff17`.
- **Look and feel:** the dashboard must be very pink and very white, with readable deep-plum text (SPEC "Look and feel"). Entry: "Restyle"; commit `f484928`.
- **Brand name "BP Pricing"** in the nav and the tab title. Entry: "Brand name"; commits `5b12a23`, `7709953`.
- **"Today's money" toggle:** amounts can be shown in Oct 2026 pounds using UK CPI (×1.53); display only, model and plan unchanged. Entry: "Optional 'today's money' view (CPI)"; commit `11b2370`.
- **Private hand-in repo named `bp.pricing.pv`.** Entry: "Private hand-in repo"; commits `b5cf5fd`, `5938380`.
- **CSV format choice for Excel in a decimal-comma region (Turkey),** checked by me in Excel. Entry: "Prompt 8 checks"; commits `4f72f42`, `c42a7af`.

Not mistakes, but worth knowing: CloudFront was blocked by AWS account verification (S3 website + GitHub Pages used instead); the test set was read exactly once (see `artifacts/TEST_USED.txt`).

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

## 2026-11-30 — Restyle: "Look and feel" (very pink, very white)
**Done**
- `site/style.css` rewritten: every colour is a CSS variable in `:root` (no hex values anywhere else in CSS, JS or HTML). White page, soft-pink cards/stripes (#FFF0F6 / #FFE3EF), strong-pink nav, buttons and KPI accents (#E6007E, hover #C2006A), plum text (#4A0E2E), rose headings (#8C0F4F), muted #7A4A63.
- Charts read their colours from the CSS variables (pink series, plum axes and "perfect" line, light-pink gridlines).
- Action labels are now status pills: discount = strong pink, review = amber #B45309, hold/leave alone = grey-plum #7A4A63 (white bold text on each).
- Nunito variable font vendored in `site/vendor/fonts/` (SIL OFL licence file alongside); falls back to ui-rounded / system-ui.
**Contrast check (WCAG AA 4.5:1 for text)** — computed for every text/background pair: plum 12.6–15.1, rose 7.6–9.2, muted 5.9–7.0, white on amber 5.0, white on grey-plum 7.0, pink-dark text 5.0–6.0. Placeholder text set to muted (7.0 on white).
**Problems found and how they were handled**
- White on strong pink #E6007E is only 4.50:1, right at the limit, so nav and button text is bold.
- Strong pink as normal text on pink cards fails (4.1 / 3.75), so pink text on light backgrounds uses #C2006A instead (KPI values, probability, pills).
- Amber text on #FFE3EF fails (4.18), so amber is only used as a pill background with white text.
- The light-pink border #F8BBD9 is 1.6:1, too faint for form controls (3:1 needed), so inputs/selects use a medium pink outline #D6589A (3.3:1 on pink cards, 3.7 on white).
- First screenshot showed the calibration legend's dashed swatch as a smudge; switched the legend to line markers.
**Checked** at 1280px (all 5 pages) and 390px (overview, predict, actions): nav collapses to a menu, tables scroll inside their box.

## 2026-11-30 — Brand name
- Top-left brand in the nav bar changed from "Pricing Intervention" to "BP Pricing" (user request). Browser tab title also changed to "BP Pricing".

## 2026-11-30 — Hosting: GitHub Pages added as the main link
**Problem:** people could not open the S3 link. Checked: the site answers over `http://` (200), but `https://` on the S3 website endpoint times out. S3 website hosting has no HTTPS, and browsers now try HTTPS first, so visitors hit a hang or warning. Only CloudFront could add HTTPS on AWS, and the account is not verified for it.
**Decision (user):** GitHub Pages becomes the main public link (HTTPS, free for a public repo); the S3 website stays as the AWS mirror.
**Done**
- `.github/workflows/pages.yml`: on push to `main` touching `site/`, uploads `site/` and deploys it to Pages (official actions: checkout, configure-pages, upload-pages-artifact, deploy-pages).
- SPEC.md hosting lines, README.md live links and deploy notes updated.
**Needs the user:** in the repo, Settings → Pages → Source = "GitHub Actions" (can't be set from the CLI without the `gh` tool).
- First run failed: Pages was not enabled yet (user enabled it). Re-run then failed at deploy-pages ("No artifacts named github-pages"), a known issue with re-running old runs; the actions were also outdated (Node 20 deprecation warning). Fix: bumped to checkout@v7, configure-pages@v6, upload-pages-artifact@v5, deploy-pages@v5 and pushed, which starts a fresh run.
- Fresh run succeeded. Verified https://bersupeker.github.io/pricing/ : all 11 files 200 over HTTPS, http:// redirects to https://, live app.js identical to local.

## 2026-12-08 — Prompt 3: cleaning, panel, features, target, split
**Done**
- `src/02_panel.py`: cleaning (5 steps, counts in DATA_CARD.md), product × month panel with zero-sales months after first sale, all SPEC features, eligibility, baseline_units, `stall`, `split`. Saves `data/processed/panel.parquet` (98,684 rows, 4,876 products). Runs in ~6 s.
- Eligible rows / stall rate: train 35,550 / 40.3% · validation 7,361 / 32.9% · test 7,718 / (not printed) · live 2,701 / no label. 4,355 products eligible at least once.
- `tests/test_leakage.py`: for 8 random eligible train/validation rows, (1) recomputes 21 values by hand from transactions truncated at t, (2) rebuilds the panel from data cut off at t and checks every feature is unchanged, (3) checks Customer ID is not in the panel. All pass.
- Checked the test itself: planted a leak (units_t + next month's units) — the truncation test caught it in 8/8 rows.

**Decisions (SPEC left these open)**
- Windows not given in SPEC: UK share, bulk share, cancellation rate, distinct customers and distinct countries all use t-2..t.
- Cancellation rate = cancelled units / (sold + cancelled units) over t-2..t.
- "Same month last year" = units in t-12 / mean units over t-14..t-12 (literal reading). NaN when that window is before the data or has no sales, so it is 71% missing on eligible train/val/live rows. Alternative worth considering: use t-11 (the same month as t+1 last year), which is also ≤ t.
- Price features use line-level unit prices (unweighted medians). `price_median_t` is NaN when there were no sales in t (8% of eligible rows).
- `mean_6m` and `cv_6m` average over the months available when the 6-month window reaches before the data start (only affects 2010-03/04).
- Christmas flag uses only descriptions seen up to month t.
- Kept `label_units_next` and `label_revenue_next` (month t+1) in the panel: the EV step needs next-month revenue to estimate the shortfall s. They are clearly prefixed and are not in FEATURES.
- `revenue_mean_3m` (R_i for EV) is stored but not a model feature (log_revenue_3m already carries it).

**Conflict handled**
- The prompt asked for the stall rate per split; CLAUDE.md says only `05_evaluate_export.py` may read test rows. The script prints test row counts but hides the test stall rate. The leakage test samples only train/validation rows.

**Unsure**
- Stall rates are high (33–40%): the "below half of the 3-month average" rule fires often for lumpy wholesale demand. Not a bug as far as checked, but worth keeping in mind for the threshold/EV step.

## 2026-12-08 — Prompt 3 checks
- **Stall rate:** train 40.3%, validation 32.9% — inside the plausible 20–45% range overall, but not identical. By month it is 23–45% except t = Nov–Jan (54–57%: the post-Christmas drop), which only occurs in train. Train without those three months ≈ 36%; the same months a year before validation (2010-05..07) were 37–41% vs 32–34% in 2011. So the gap is mostly seasonality, not a bug. Implication: a model should get the calendar features (next_month_of_year, next_is_q4) — it has them. Test stall rate deliberately not checked (CLAUDE.md test-set rule).
- **Test split size:** 14,160 rows, 7,718 eligible — OK.
- **Hand check against raw data:** 85123A (WHITE HANGING HEART T-LIGHT HOLDER) at t = 2010-10 (train), recomputed from `transactions_raw.parquet` with the cleaning rules applied by hand (not via `clean()`): units_t 4,580, baseline 4,557.3, customers 490, countries 14, UK share 0.880, bulk share 0.704, cancel rate 0.047, median price £2.95, next-month units 6,529 → stall 0. All 14 values match the panel exactly. Nothing looked off.
- **Caveat noticed:** median line price stayed £2.95 every month even though bulk lines get a lower price, because most lines are at list price. Price features based on the line median may barely move for some products; a quantity-weighted average price could be more sensitive. Not changed (SPEC says median).

## 2026-12-08 — Prompt 4: training on train, evaluation on validation
**Done**
- `src/03_train.py` reads `panel.parquet` with a parquet filter `split in (train, validation)`, so test rows are never loaded; asserts no `test` rows are present.
- Baseline 1 (rule `units_t < 0.5 × mean_3m`): fires on 22.8% of validation rows; validation hit rate 60.0% (24.9% when it doesn't fire) used as its probability, per SPEC.
- Baseline 2: logistic regression on 6 standardised features (log mean_3m, trend, cv_6m, months_with_sales_6m, log_revenue_3m, next_is_q4).
- LightGBM: 24 numeric features, ≤ 300 trees, early stopping (30 rounds) on validation; 12-combination grid (learning rate 0.03/0.1 × leaves 15/31 × min_data_in_leaf 20/100/300). Best: lr 0.03, 15 leaves, min_data 20, 278 trees. All 12 combos within 0.0067 PR-AUC of each other, so tuning barely matters.
- Calibration chosen by 5-fold out-of-fold Brier inside validation (grouped by product), because in-sample Brier always favours isotonic: Platt 0.1784 vs isotonic 0.1788 → Platt. The raw model was already well calibrated (0.1785).
- Validation results (rows 7,361, stall rate 32.9%):

| | PR-AUC | ROC-AUC | Brier |
|---|---:|---:|---:|
| Rule | 0.442 | 0.640 | 0.199 |
| Logistic regression | 0.523 | 0.664 | 0.206 |
| LightGBM calibrated | **0.627** | **0.751** | **0.178** |

- EV: s = 0.806 from 14,332 stalled train rows (mean of 1 − next revenue / R, clipped to [0, 1]). With m 0.40, d 0.15, r 0.50: per £1 of monthly revenue B = £0.132, C = £0.150 → **act if p > 0.532**, the same for every product because B and C are both proportional to R.
- Total realised EV on validation (3 months): model £10,099 (1,182 discounts) · rule £7,256 (1,679) · logistic regression £5,679 (1,497) · nothing £0 · everything −£166,897. EV-vs-threshold curve peaks at 0.50 (£12,274), close to the implied 0.532.
- Saved: `artifacts/lgbm_model.txt`, `calibrator.pkl`, `logreg.pkl`, `model_config.json`, `val_metrics.json`; figures `reports/figures/pr_curves.png`, `calibration.png`, `ev_vs_threshold.png`, `feature_importance.png`.

**Leakage check:** PR-AUC 0.63 vs base rate 0.33 and ROC-AUC 0.75 are moderate, not suspicious. Top features: trend 38%, next_month_of_year 17%, invoices_t 10% — all known at the start of month t (trend is covered by the leakage test).

**Caveats / unsure**
- Validation is used for early stopping, the grid, calibration AND the rule's probabilities, so all validation numbers are optimistic. Only the test set gives an unbiased estimate.
- Logistic regression has the worst Brier (0.206) because it is fitted on train (stall 40%) and validation's rate is 33% — it over-predicts. It is not recalibrated (SPEC doesn't ask for it).
- next_month_of_year is the 2nd most important feature, but train contains each calendar month only once or twice (2010-03…2011-04), so the model may be learning one year's seasonal pattern. Watch this in the test evaluation (Aug–Oct decision months).
- The EV margin is thin: B (£0.132) < C (£0.150) per £ of revenue, so a discount only pays when the model is fairly sure (p > 0.53). Small changes in d, r or m move the threshold a lot — worth showing in the what-if page.
- Figures use the SPEC chart palette; the dataviz palette validator could not be run (Node.js not installed). Identity is also carried by line style/markers and legends.

## 2026-12-08 — Prompt 4 checks
- **Beats both baselines:** yes. Validation PR-AUC 0.627 vs rule 0.442 and logistic regression 0.523; total EV £10,099 vs £7,256 and £5,679.
- **Top features make business sense:** yes. trend (38% of gain: momentum of recent units), next_month_of_year (17%: seasonality, incl. the post-Christmas drop), invoices_t (10%: breadth of recent demand), log_revenue_3m, cv_6m. next_is_q4 and christmas_item get ~0 gain because next_month_of_year already contains Q4 and the seasonal pattern.
- **"units_t1 in the features = leakage?"** Checked: NOT leakage. In this project `units_t1` / `units_t2` mean units in month **t−1** / **t−2** (SPEC: "units in t, t-1 and t-2"), built with shift(+1)/shift(+2). Verified on 85123A: units_t1 at 2010-09 = 4,704 = units_t at 2010-08; next month's units appear only in `label_units_next`, which is not a feature. The leakage test also recomputes units_t1 as month t−1 and passes.
- **What went wrong (naming):** the `_t1` suffix is easy to read as "t+1", and the checklist author read it that way. The name is ambiguous, but the data is correct. A rename (units_lag1/units_lag2) would make this unmistakable.

## 2026-12-08 — Rename units_t1/units_t2 → units_lag1/units_lag2
- Renamed the lag features so they cannot be read as "t+1" (see Prompt 4 checks). Changed in `src/02_panel.py` and `tests/test_leakage.py`; reran 02_panel, the leakage test (all pass) and 03_train. Results identical: validation PR-AUC 0.6273, ROC-AUC 0.7511, Brier 0.1784. Earlier log entries and PROMPTS.md keep the old name as history.

## 2026-12-08 — Prompt 5: product segmentation
**Done**
- `src/04_segments.py`: one row per product from cleaned sales in 2010-08..2011-07 only (nothing from 2011-08 on; asserted in code). Included: first sale by 2010-09 (so the product had a full Q4) and ≥ 10 units in the window → 3,070 products. Newer products get no segment.
- Features (SPEC): revenue, velocity (units/month), demand CV, median price, price CV, trend slope (OLS slope of log1p monthly units), bulk share, number of countries, Q4 share. Revenue and price always logged; velocity, price CV and countries logged because skew > 1. Then standardised.
- K-means k = 2..10 (n_init 10, random_state 42): silhouette 0.241, 0.226, 0.225, 0.185, 0.189, 0.183, 0.172, 0.175, 0.168; inertia falls smoothly (no clear elbow). Saved `artifacts/k_selection.json`, `reports/figures/segments_elbow.png`, `segments_silhouette.png`.
- **k = 5 chosen by the user** on my recommendation. Trade-off: k = 4 separates better (0.225 vs 0.185) but leaves one segment with 1,064 products and 79% of revenue, too broad for one pricing action; k = 5 splits it into bestsellers and steady mid-range. k = 6 only adds a 246-product bulk/volatile group.
- Final segments (size, revenue share, action):
  - Bestsellers — 738, 70% — protect margin; discount only on a model stall flag, short and small.
  - Christmas & winter seasonals — 479, 14% (67% of units in Q4, falling after) — full price before Christmas, clear from January.
  - Steady mid-range — 699, 12% — main target for model-driven discounts.
  - Cheap bulk lines — 481, 3% (£1.25, 74% bulk) — volume-tier pricing instead of discounts.
  - Long tail — 673, 1% (~2 units/month) — don't discount; bundle or delist.
- Saved `artifacts/segments.json` (profiles with medians, names, actions, k-selection values, scaler + centroids for assigning new products later) and `artifacts/product_segments.csv` (StockCode → segment; no personal data).

**What went wrong / changed**
- First name "Christmas seasonals" was too narrow: its top sellers include hot water bottles, and only 20% have CHRISTMAS/XMAS in the description. Renamed "Christmas & winter seasonals" after checking product names per segment.
- Names are assigned from profile medians (lowest velocity, highest revenue share, highest Q4 share, highest bulk share, remainder), not hard-coded cluster ids.

**Unsure**
- All silhouettes are low (< 0.25): products form a continuum, not tight clusters. Segments are useful summaries, not natural groups.
- SPEC doesn't define velocity, trend slope or Q4 share; definitions are in segments.json.

## 2026-12-08 — Prompt 5 checks: segment names vs profiles
Compared each segment's medians with the all-product median (velocity 37.8/month, price £1.95, bulk 33%, Q4 32%, demand CV 1.15, 4 countries):
- Christmas & winter seasonals: Q4 share 67% vs 32% (2.1×), steepest post-season decline (−0.36). Name fits — kept.
- Bestsellers → **Year-round bestsellers**: 234 units/month (6×), 10 countries, steadiest demand (CV 0.66), Q4 share 31% ≈ average. Old name fit but didn't say "not seasonal".
- Cheap bulk lines → **Budget bulk-order lines**: lowest price £1.25, bulk 74% (2.2×), lumpiest demand (CV 1.80), Q4 only 10%. "Cheap" sounded like low quality.
- Steady mid-range → **Higher-price steady sellers**: **what went wrong** — "mid-range" was inaccurate: median price £2.95 is *above* average (£1.95), with small orders (bulk 12%) and steady demand (CV 0.84). Top items look like homeware (cabinets, storage cubes, bread bin), but only 2% of the segment's names contain such words, so the name is based on the profile, not "homeware".
- Long tail → **Slow-moving niche items**: ~2.4 units/month (16× below average), one country, price never varies (price CV 0.01). "Long tail" was generic.
- `name_segments()` now asserts each name still fits its profile (e.g. seasonal Q4 share > 1.5× the median; budget bulk = lowest price and bulk > 60%; higher-price = price ≥ median and CV < 1; year-round = Q4 share within 10 points of the median). Segments and actions are unchanged; only names changed.

## 2026-12-08 — Prompt 6: one-time test evaluation, live scoring, site exports
**How the test set was protected**
- `src/05_evaluate_export.py` is the only script that reads test rows. It refuses to run if `artifacts/TEST_USED.txt` exists unless `--force` is passed (checked: second run exits with code 1 before reading any data).
- Added `--dry-run --out <folder>`: runs the whole pipeline with validation rows standing in for test and writes to a scratch folder, without reading test or writing TEST_USED.txt. Used it to debug before the real run; it reproduced the validation metrics exactly (PR-AUC 0.6275), confirming the saved model + calibrator load correctly.
- The real run read the test set once: 2026-12-08 14:20, commit 5d82773, 7,718 eligible rows.

**Bugs caught in the dry run (before touching test)**
- The Customer ID grep flagged MODEL_CARD.md because it *mentions* "Customer ID" in the data-handling sentence. Narrowed the check to what is published or stored: all of `site/` and `artifacts/` (with -I to skip binary files). Passes.
- products.json was 2.7 MB because every product repeated the 24 feature names; switched to a list in `feature_order` → 1.73 MB.
- Negative money printed as "£-166,897" in MODEL_CARD.md; fixed to "−£166,897".

**Test results (decision months 2011-08..10, stall rate 24.2% vs 32.9% on validation)**

| | PR-AUC | ROC-AUC | Brier | EV (act if p > 0.532) |
|---|---:|---:|---:|---:|
| LightGBM calibrated | **0.565** | **0.779** | **0.146** | **£3,741** (852 discounts) |
| Logistic regression | 0.480 | 0.687 | 0.177 | £616 |
| Rule | 0.364 | 0.652 | 0.170 | −£2,623 |
| Discount nothing | | | | £0 |
| Discount everything | | | | −£255,379 |

- **Overfitting?** No sign of it. PR-AUC fell 0.627 → 0.565, but the base rate fell too (0.329 → 0.242) and PR-AUC depends on it: lift over random rose from 1.91× to 2.33×. ROC-AUC, which doesn't depend on the base rate, rose 0.751 → 0.779; Brier improved 0.178 → 0.146. Calibration on test stays close to the diagonal.
- **EV is much smaller than on validation** (£3.7k vs £10.0k): the test months are the pre-Christmas peak, fewer products stall, so fewer discounts pay. The model is still the only policy clearly above "discount nothing"; the rule loses money.

**Where it fails (test)**
- New products (< 6 months): PR-AUC 0.31 vs 0.59 for established ones. 6 of the 10 most confident misses are launches in their first 1–2 months (e.g. the WALL ART range, Oct 2011): the launch month looks like strong growth (high trend), the model says "safe" (p ≈ 0.02–0.04), then sales halve after the first wholesale orders.
- Christmas & winter seasonals: over-predicted by 8 points (predicted 23%, actual 15%) and weaker ranking (PR-AUC 0.49); Christmas-named items: predicted 17%, actual 10%. Pre-Christmas months are exactly when these keep selling.
- Year-round bestsellers and new/unsegmented products rank worse (PR-AUC 0.47 / 0.43): low stall rates make stalls hard to find.
- Price bands barely matter (PR-AUC 0.42–0.46 in all quartiles); "no sales in month t" is easy (PR-AUC 0.87).

**Live month (2011-11 → Dec 2011), 2,701 products scored**
- Plan: 1,047 discount · 740 review (bundle or clear) · 914 hold; plan EV £15,188; 66% "at risk"; expected revenue at risk £468k. Mean p is 0.50 because December follows the wholesale Christmas peak (Nov→Dec 2010 stall rate was 55%).
- Top-3 drivers per product from LightGBM pred_contrib; checked that bias + contributions = raw score (max error 8e-15).

**Exports:** `site/data/overview.json`, `segments.json` (incl. elbow/silhouette), `products.json` (1.73 MB: features in model order, segment medians, B/C/EV, action, drivers, description), `model.json` (1.48 MB: LightGBM dump_model + Platt a/b + feature order + EV params), `model_card.json`. overview/segments/model_card keep the fields the current skeleton reads, so those pages already show real data; `predict.json` and `actions.json` placeholders stay until Prompt 8 rebuilds those pages. `MODEL_CARD.md` written. Customer ID grep over site/ and artifacts/: no matches.

**Decisions / unsure**
- "At risk" (for the review label and KPI) = calibrated p ≥ 0.40. SPEC doesn't define it. Because the EV threshold is 0.532 for every product, "review" = 0.40 ≤ p ≤ 0.532.
- 715 live products have no segment (first sold after Sep 2010) → "New / unsegmented". They are scored but get no segment action.
- Segment action vs model action can disagree (e.g. 31 slow-moving niche items get "discount" from the EV rule though the segment advice is "don't discount"). Prompt 8 should show both.

## 2026-12-08 — Prompt 6 checks
- **Test vs validation (overfitting?)** Ranking and calibration held up: PR-AUC 0.627 → 0.565, but the base rate fell 0.329 → 0.242, so lift over random rose 1.91× → 2.33×; ROC-AUC 0.751 → 0.779; Brier 0.178 → 0.146; mean predicted 24.3% vs actual 24.2%. Both baselines moved the same way (logreg lift 1.59× → 1.98×, rule 1.34× → 1.50×), so the shift comes from the test months, not from the model fitting validation. **Honest caveat:** EV per product-month fell by about two thirds (£1.37 → £0.48; £10,099 → £3,741) — the pre-Christmas test months have fewer stalls, so the business value is modest and seasonal. Added a hand-written "Validation vs test" section to MODEL_CARD.md (not produced by the script, since rerunning it would need --force).
- **model.json size:** 1.48 MB raw, 0.27 MB gzipped (GitHub Pages serves gzip) — fine. products.json 1.73 MB raw / 0.35 MB gzipped.

## 2026-12-08 — Prompt 7: in-browser LightGBM evaluator + parity test
- `site/model.js` (`StallModel`, works in the browser and in Node): walks the 278 trees of the `dump_model()` JSON. Numerical splits follow LightGBM's `NumericalDecision`: NaN → 0 unless `missing_type` is "NaN"; missing values (NaN for "NaN", |x| ≤ 1e-35 for "Zero") follow `default_left`; otherwise `x <= threshold`. The dump has only `<=` splits, missing_type None (3,398) and NaN (494), no categorical splits; anything else throws. Then sigmoid and the Platt calibrator: p = sigmoid(a·logit(clip(sigmoid(raw), 1e-6)) + b).
- `whatMoves(model, row, segmentMedians)`: for each feature, resets it to the product's segment median and reports p(current) − p(reset), sorted by size. These are one-at-a-time effects, so they don't add up to the total (unlike the SHAP drivers in products.json). Also `expectedValue()`, plus `predict()` kept for the placeholder Predict page until Prompt 8.
- `tests/export_parity_rows.py` → `tests/parity_rows.json`: 200 random eligible live rows (seed 7) at full precision with Python raw scores and calibrated p, plus 20 synthetic edge rows (features set to NaN, 0, ±1e9; 104 missing values in total). Reads live rows only.
- `tests/parity.test.js`: asserts max |p_js − p_python| < 1e-6, plus the raw score, the published products, and whatMoves. **Node.js is not installed**, so I ran the identical file in headless Chrome via `tests/parity.html` (same V8 engine). Result: **max |p_js − p_python| = 1.1e-16** (raw score difference 0).
- **Bug found by the extra check:** product 22761 came out 0.0028 off on the site. Its `cv_6m` = 0.74535599249992**99** sits next to a split at 0.74535599249993**07**; rounding to 6 digits in products.json moved it across the split. Fix: products.json now publishes model inputs at full precision (1.73 → 1.95 MB; 0.35 → about 0.4 MB gzipped). Added `05_evaluate_export.py --refresh-live`, which rebuilds products.json from live rows only. It does not read test rows, so TEST_USED.txt was not involved, and the test evaluation was not rerun. Checked that nothing but feature precision changed. After the fix all 2,701 published products reproduce their p_stall (max diff 5e-7, which is the 6-digit rounding of p itself).

## 2026-12-08 — Prompt 7 check
- **Parity test passes:** max |p_js − p_python| = 1.1e-16 on 220 rows; the raw scores match exactly; all 2,701 published products reproduce their p_stall.
- **Missing-value handling passed on the first run. Nothing needed fixing there.** I inspected the dump before writing `model.js`: 494 splits with missing_type "NaN" (default_left decides), 3,398 with "None" (NaN treated as 0), and no "Zero" or categorical splits. I implemented LightGBM's `NumericalDecision` rules exactly. The 20 synthetic rows (NaN, 0, ±1e9 in random features) cover both paths, and they match exactly (difference 0).
- **The failure the test did catch was different:** a 6-significant-digit rounding of a published input (22761, `cv_6m`) crossed a split threshold 8e-16 away. The fix is full-precision features in products.json (see the Prompt 7 entry above). Lesson: when a tree model runs in another language, round only what is displayed, never the model inputs.
- Not done exactly as asked: the check was run in headless Chrome via `tests/parity.html`, not with `node`, because Node.js isn't installed on this Mac. `tests/parity.test.js` supports both.

## 2026-12-08 — Prompt 8: real dashboard pages
All five pages now read the real JSON and `model.js`. The placeholder banner, `predict.json`, `actions.json` and the old placeholder `predict()` in model.js are removed.
- **Overview:** the decision sentence; 5 KPI tiles (products scored, % at risk, revenue at risk, total EV of the plan, EV vs discount-nothing, with "discounting everything" for contrast); plan tiles (discount / review / hold); a by-segment table. Segment and Christmas filters recompute everything in the browser from products.json. With no filter, the numbers equal overview.json exactly.
- **Segments:** one card per segment (size, revenue share, typical product, recommended action); elbow and silhouette charts with chosen k highlighted, plus a table view. **Wording corrected:** inertia falls steadily with no sharp elbow, and the silhouette is low (≈ 0.2) and highest at k = 2–4. The page says plainly that k = 5 was a business choice, not something the charts show.
- **Predict & what-if:** search by code or name (URL `#/predict?code=…`, also linked from the Action list); probability, EV, threshold and action; SHAP top drivers; a live "what moves this prediction" table (segment medians). Sliders: price change %, units this month, discount d, margin m, recovery r.
  - The units slider recomputes every dependent feature (mean_3m, mean_6m, trend, cv_6m, months_with_sales_6m; price features become missing at 0 units). I checked the formula against values recomputed from the actual 6 months on 300 random validation-month changes: max error 4e-13.
  - The price slider scales price_median_t and the two price ratios.
  - Revenue, customers and orders stay at their actual values, and the page warns that the price effect is a learned association, not an elasticity.
- **Action list:** sortable (click headers, aria-sort), with segment/action/Christmas/search filters and an EV total for the shown rows. "Download CSV" exports exactly the filtered rows in the current sort order, with B and C included (UTF-8 BOM so Excel shows £ and accents).
- **Model card:** test metrics vs both baselines plus random; validation vs test note; calibration plot; EV by policy; where it fails; 10 confident misses; EV assumptions with the formula; limits.
- **Correction to Prompt 6 (where it fails):** my first version flagged slices by PR-AUC, which marked every price band as "weaker". PR-AUC depends on each slice's stall rate, so it can't be compared across slices. The page now flags by ROC-AUC (more than 0.05 below the overall 0.779) and by calibration gap (more than 5 points).
  - Real weak spots: new products (ROC-AUC 0.71), higher-price steady sellers (0.72), the top price quartile (0.72), and no-sales-in-t rows (0.71, under-predicted by 5 points).
  - Christmas items rank fine but are over-predicted by 7–8 points.
  - The earlier statement that year-round bestsellers and new/unsegmented products "rank worse" was a PR-AUC artifact (their ROC-AUC is 0.77 / 0.75). Corrected in MODEL_CARD.md ("Reading the table").
- **Phone width (390 px):**
  - The Predict result moves above the sliders.
  - The Action list hides revenue, segment and Christmas columns (the CSV keeps them) and shows the code under the description.
  - Tables wrap text but not numbers.
  - The KPI tiles go to 2 columns.
- **Checks:** automated headless-Chrome UI test, 18/18 pass. It covers: KPIs = overview.json; filters; action + segment filter = 285 rows; the CSV holds exactly those 285 rows in the current sort; sorting; sliders; the threshold reacting to d and r; and search, p and action matching the export for 51 products. Also checked: no page errors, screenshots of all pages at desktop and phone width.
- Not done: re-running the parity test after removing `predict()` from model.js. The tool permission check blocked the re-run, and the evaluator code itself didn't change.

## 2026-12-08 — Pages workflow fix
- The Pages deploy failed on its first attempt 3 times ("No artifacts named github-pages were found"); each time a re-run worked. Cause: upload-pages-artifact and deploy-pages ran in the same job, so deploy sometimes looked for the artifact before GitHub had finalised it. I split it into `build` and `deploy` jobs (`needs: build`), as in GitHub's Pages template.
- The S3 mirror was not updated for Prompt 8 (the AWS session had expired, and the user said AWS isn't needed). It still serves an older version of the site; GitHub Pages is the main link.

## 2026-12-08 — Prompt 8 checks (live link, CSV in Excel, slider directions)
- **Live link:** every deployed file is byte-identical to the tested local site (SHA-1 compared for HTML, JS, CSS, all data JSON, Chart.js). All 5 live pages load in headless Chrome with no errors or placeholder text. Clicking through on a real screen and opening Excel are left to the user (not done by me).
- **Slider directions** (browser sweep on product 22761, plus a new whole-plan line on Predict & what-if):
  - Discount d 5% → 50%: products worth discounting 2,615 → 56, threshold 24.8% → 88.6%, plan EV £57,800 → £439.
  - Higher margin or higher recovery → more products worth discounting (r = 0: a discount never pays).
  - All monotonic in the expected direction.
  - Cutting units this month to a quarter raises stall p vs doubling them for 84 of 94 sampled products. The other 10 go the other way: the trees aren't monotonic.
  - Added to the page: "Across all 2,701 products at these settings: N worth discounting, plan EV £X". Before this, the discount slider only showed its effect on one product.
- **CSV and Excel:** this Mac's region is en_TR (decimal comma). Excel there separates columns with ";", so the comma CSV would likely open in one column, with "0.407659" read wrongly. A browser can't reliably see the OS region (headless Chrome with --lang=tr-TR still formatted numbers as en-US), so auto-detection was dropped. There is now a "CSV format" choice: Standard (comma, 1.5) or Excel in a decimal-comma region such as Turkey (semicolon, 1,5). Both files have a UTF-8 BOM and CRLF line endings, and were parsed back to 2,701 rows × 11 columns with every value and description identical to products.json, including 52 descriptions with commas.
- **Excel confirmed (2026-12-08):** the semicolon/decimal-comma CSV opened in Microsoft Excel on the user's Mac (en_TR) as 11 columns × 2,701 product rows plus the header, with p_stall read as a number. The user confirmed it on screen. Purely numeric StockCodes (e.g. 23243) become numbers in Excel; codes with letters stay text.

## 2026-12-08 — Prompt 9: final pass
**1. Reproducibility (clean venv, from scratch).** I cloned the repo into a scratch folder and moved the committed artifacts aside. Then I built a new venv from `requirements.txt` (Python 3.11.5, pandas 3.1.1, LightGBM 4.7.0, scikit-learn 1.9.1), downloaded the data again from UCI and ran 01 → 02 → leakage test → 03 → 04 → 04 --k 5. It took 3 minutes with no errors, and the leakage test passed.
- Byte-identical to the originals: the raw xlsx, transactions_raw.parquet, panel.parquet, lgbm_model.txt, calibrator, logreg, model_config, val_metrics, product_segments.csv and all 6 figures 01–04 make.
- segments.json and k_selection.json differ only in the last float digits (every value equal to 1e-9 relative).
- 05 was not re-run. Its outputs exist (TEST_USED.txt, the 5 site JSON files, MODEL_CARD.md, the 2 test figures), and running it without `--force` still exits with code 1 before reading data.

**2. Site checks (live link).**
- All 5 pages, a product deep link and an unknown route (falls back to Overview) were loaded in headless Chrome: 0 console messages. Logging was first checked with a page containing a deliberate error, which was caught.
- Links: every asset, data file and external link returns 200 (11 URLs); all 2,706 in-site links point at real pages, and the 2,701 product links at real products.
- Mobile (390 px): no page scrolls sideways (wide tables scroll inside their box); charts fit (316 px); the ☰ menu opens, navigates and closes; on Predict the result sits above the sliders.

**3. AWS.** From this log: created the `zero-spend` budget, the S3 bucket `pricing-dashboard-102364304304` (website hosting + public-read policy) and an Origin Access Control (deleted). **No CloudFront distribution was ever created** (`CreateDistribution` → AccessDenied). The live inventory and `aws ce get-cost-and-usage` were **not run**: the AWS session has expired and needs the user to sign in.

**4. README** rewritten: live link, page guide, key test results, document links, reproduce steps (including 05's guard, `--dry-run`, `--refresh-live`, the parity test), repo map, hosting, data/privacy.

**5. Hand-in list (SPEC "Repo deliverables") vs repo:**
- SPEC.md, DATA_CARD.md, MODEL_CARD.md: present and current.
- BUILD_LOG.md: present; added a summary table at the top, "What Claude got wrong and how it was caught" (12 items, each pointing to its dated entry).
- README.md with the live link: present.
- **Still open:**
  - (a) The S3 mirror still serves the placeholder site (needs AWS sign-in + `./scripts/deploy.sh`, or accept GitHub Pages only); the README says so.
  - (b) The AWS cost check is not done (needs sign-in).
  - (c) The prompt asked for a *private* repo, but `bersupeker/pricing` is public, and GitHub Pages on a free account needs a public repo; visibility not changed, the user decides.
  - (d) `node tests/parity.test.js` has never been run with Node (not installed); the same file passes in Chrome.
  - (e) Any memo/slides for the hand-in are not in SPEC's list and not in the repo (figures for them are in `reports/figures/`).
- **User decisions on the open items (2026-12-08):** keep the repo **public** (needed for GitHub Pages on a free account). **No further AWS work:** the S3 mirror stays on the old placeholder version (the README says so and points to GitHub Pages), and the live AWS inventory and the `aws ce get-cost-and-usage` check are skipped. The last confirmed AWS state is from this log: one budget, one S3 bucket, no CloudFront; Free plan with a zero-spend alert.

## 2026-12-08 — Optional "today's money" view (CPI)
- **CPI values checked at the source before use:** the ONS D7BT CSV (CPI INDEX 00: ALL ITEMS, 2015=100) gives Nov 2011 = 94.6 and Oct 2026 = 144.9. Oct 2026 is the latest published month (released 18 Nov 2026). Factor = 144.9 / 94.6 = 1.5317, stored in full in `site/data/money.json` (JSON can't hold the expression `144.9/94.6`).
- **Nav toggle** "£ 2011" (default) / "£ today (×1.53, CPI)" (short "£ 2011 / £ 2026" on phones). The choice is remembered in the browser; switching keeps the current filters and slider positions.
- **Only display formatters convert.** `fmtGBP`/`fmtPrice`, plus price-band names in the model card. Every converted number carries "(2026 £)" ("in 2026 £" under the big KPI numbers). Converted: KPIs, revenue at risk, EV, B/C/R, plan EV, table money, typical segment prices, price features in the driver tables, test-set EV by policy. The B and C "per £1" ratios are unit-free and unchanged.
- **Model inputs stay in 2011 £.** Predict & what-if has a new "…or type the price this month" box next to the % slider. A price typed while the toggle is on is divided by the factor before it becomes a price change for model.js. Changes below 1e-9 snap to 0, so float noise can't nudge a value across a tree split (see Prompt 7).
- **CSV:** the 2011 £ columns are unchanged; with the toggle on, `revenue_mean_3m_2026gbp`, `B_2026gbp`, `C_2026gbp` and `ev_2026gbp` are added.
- **Model card page and MODEL_CARD.md:** added "Money can be shown in Oct 2026 pounds using UK CPI (factor 1.53). This rescales amounts only; predictions, threshold and the plan do not change, and demand is still 2009–2011."
- **Test `tests/money_toggle.html`** (browser test; serve the repo root): 17/17 pass.
  - Overview counts and plan identical on/off; money = 2011 × factor and labelled.
  - P(stall) and action identical for all 2,701 Action-list rows.
  - The CSV keeps its 11 columns and adds 4 converted ones (2011 values unchanged, converted = × factor).
  - p, threshold and action identical when toggling for 31 products, and a +20% price typed in 2026 £ gives exactly the same p and plan as the same price in 2011 £.
  - CPI note present; segment prices and price bands labelled only when on.
- **Mistake caught by the test:** its first tolerance ignored that displayed 2011 figures are already rounded to £1 (error up to £0.50 × 1.53 + £0.50). One check failed on rounding, not on the site, and the tolerance was fixed with that reasoning written in the test.
- **Layout fixes from screenshots:** the "(2026 £)" tag wrapped onto its own line in the big KPI numbers (now a small "in 2026 £" line), and the price box label was split by the slider grid (now one line).
- **Re-run:** the earlier 18 UI checks, slider directions, and the mobile check (390 px) with the toggle both off and on: all pass, no sideways scrolling.

## 2026-12-08 — Private hand-in repo
- Created the **private** repo `bersupeker/bp.pricing.pv` with `gh repo create --private` (commands shown to and approved by the user first), added it as the second remote `handin` and pushed `main` with full history. `origin` (public `bersupeker/pricing`, GitHub Pages) was not changed or removed and stays public.
- The first push was rejected: the `gh` token had no `workflow` scope, and the history contains `.github/workflows/pages.yml`. The user ran `gh auth refresh -s workflow`, then the push succeeded.
- GitHub Actions is **disabled in the private repo only**, so the Pages workflow doesn't run (and fail) there; Pages needs a public repo on a free account.
- **Pushed-tree checks:**
  - Present: SPEC, DATA_CARD, MODEL_CARD, BUILD_LOG (summary at the top), README, `src/` (5), `site/` (13), `tests/` (6), `reports/figures/` (9).
  - Never committed anywhere in history: `data/raw`, `data/processed`, `.venv`, `scripts/deploy.env`.
  - No AWS key IDs or secret keys.
  - Customer IDs: none. All 14 pushed data files (artifacts, site/data, tests JSON) were checked; the only customer-related field is the aggregate count feature `customers_3m`. "Customer ID" appears only as text in docs and code describing how the column is dropped.
- README: a "Hand-in" section at the top (live link, hand-in repo, the four documents, memo). Worded so it is true in both repos, since the same README is pushed to both.
- **Still missing:** `memo/decision_memo.pdf` does not exist yet. The README already links to it.

## 2026-12-08 — Decision memo
- Drafted `memo/decision_memo.pdf` (2 A4 pages), with source `memo/decision_memo.html` rendered by Chrome headless print-to-PDF and styled like the dashboard.
- **Recommendation:** use the model's December plan as a controlled pilot. Discount a random half of the 1,047 flagged products, hold the other half as a comparison group, review products under 6 months old by hand, and measure the recovery rate r before a full rollout.
- **Numbers recomputed for the memo, not copied from memory:**
  - Recovery-rate sensitivity from `site/data/products.json`: r = 25% → 273 discounts, £1,564; r = 50% → 1,047, £15,188; r = 75% → 1,715, £44,256.
  - Products under 6 months old: 217 of the discounts, £5,143 (34%) of the plan EV.
  - Everything else matched against MODEL_CARD.md and BUILD_LOG.md.
- **Mistake caught before commit:** the first draft's "From" line used a name guessed from the GitHub username. That name isn't in any project file, so it was replaced with a `[Your name]` placeholder for the user to fill in.
- **Layout fixes after reading the rendered PDF:** wrapped headers and number cells in the two test tables.
- Later the same day: the user gave the author name ("Bersu"); the memo's From line was updated and the PDF re-rendered.

## 2026-12-08 — User corrections: rows 13–16 and "Changes I asked for"
- Added rows 13–16 to the summary table: mistakes the user caught. Rows 13 and 16 came from the chat assistant that wrote SPEC.md and PROMPTS.md, not from Claude Code. Also added the "Changes I asked for (not mistakes)" list after the table.
- **Fix 15:** a line under the decision sentence on the Overview page, in README.md and in the memo: "Data: real transactions of a UK online gift retailer, Dec 2009 - Dec 2011 (UCI Online Retail II). Results are a back-test, as if the decision were made in late 2011." The period was checked against this log (Prompt 1: 1,067,371 rows, 2009-12-01 → 2011-12-09) and DATA_CARD.md (train from 2010-03).
- **Fix 16:** the user's wording about the pricing manager was added to README.md and the memo. The memo PDF was re-rendered and is still 2 pages. The slides don't exist yet (planned).
- **Fix 13:** SPEC.md "Repo deliverables" now lists the two-page decision memo (PDF) and the slides for a 5-minute presentation with live demo.
- Statuses in the table: the memo (Prompt 10) and the private repo (Prompt 11) already existed, so they are marked done; the slides are marked planned.
