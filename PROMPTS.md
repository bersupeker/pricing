# Claude Code prompts: Project 2 (run one at a time)

## Before you start
1. The project folder is **`~/Desktop/pricing-dashboard`**. It already contains SPEC.md, CLAUDE.md and this file. Claude Code reads CLAUDE.md automatically in every session.
2. In VS Code, use **File → Open Folder → Desktop/pricing-dashboard**. Open the terminal (Ctrl+`), check it is in the right place with `pwd` (it should end in `/Desktop/pricing-dashboard`), then run `claude`.
3. For each prompt:
   - For bigger prompts (3, 4, 6, 7, 8), press **Shift+Tab** to enter plan mode first. Read the plan, then approve it.
   - When Claude finishes, use the **"You check"** list under the prompt. Anything wrong goes into BUILD_LOG.md: that's your "what Claude got wrong" section.
   - Run `/clear` before the next prompt. SPEC.md, CLAUDE.md and BUILD_LOG.md carry the context, so you don't need the old conversation.
4. **For the 1 December deadline:** prompts 1 and 2 give you a live link tonight, with placeholder data. Everything after that fills it in.

---

## Prompt 1: Setup and data
```
We are working in ~/Desktop/pricing-dashboard (it already contains SPEC.md, CLAUDE.md and PROMPTS.md; keep them at the root). All files you create go inside this folder. Read SPEC.md and CLAUDE.md. Set up the project:
1. git init, a .gitignore (data/raw, data/processed, .venv, __pycache__, .DS_Store, *.env), and the folder layout from CLAUDE.md.
2. Create .venv and requirements.txt with pandas, pyarrow, openpyxl, numpy, scikit-learn, lightgbm, matplotlib. Install them.
3. src/01_load.py: download Online Retail II from the UCI page in SPEC.md into data/raw/ (if the download fails, stop and tell me to download it manually). Read BOTH Excel sheets, concatenate them, fix dtypes (StockCode and Invoice as string, InvoiceDate as datetime), and save data/processed/transactions_raw.parquet.
4. Print: row count, date range, number of unique StockCodes, % of cancellation invoices, % of rows with Quantity<=0 or Price<=0, and the 20 most common StockCodes that do NOT match ^\d{5}[A-Za-z]*$.
5. Create DATA_CARD.md (source, licence as stated on the UCI page, size, columns, time span, known issues, personal-data handling) and an empty BUILD_LOG.md with a header.
Then commit.
```
**You check:** about 1.06M rows, dates from 2009-12-01 to 2011-12-09, licence CC BY 4.0. The Excel read is slow (a few minutes), which is normal.

---

## Prompt 2: Dashboard skeleton and first deploy (for 1 December)
```
Build the static dashboard skeleton in site/ so I can deploy a first live version today. Use plain HTML/CSS/JS and vendor Chart.js into site/vendor/.
- One index.html with hash routing for the 5 pages in SPEC.md: Overview, Segments, Predict & what-if, Action list, Model card. Add a top nav bar.
- Each page loads its data from site/data/*.json. For now, create clearly labelled PLACEHOLDER JSON files (with a "placeholder": true flag, shown as a banner on the page).
- The Overview page shows the decision sentence from SPEC.md.
- Clean, readable styling: works on a laptop and a phone, no frameworks.
Then help me deploy to AWS the same way as Project 1: a private S3 bucket + CloudFront with Origin Access Control, default root object index.html.
- First check `aws sts get-caller-identity` and `aws budgets describe-budgets` to confirm the zero-spend budget alert exists.
- Show me every AWS command BEFORE running anything that creates resources.
- Write a scripts/deploy.sh that runs `aws s3 sync site/ s3://BUCKET --delete` and a CloudFront invalidation.
Give me the CloudFront URL at the end, put it in README.md, and commit.
```
**You check:** the link opens all 5 pages on your phone, and the budget alert exists. **Send this link to your instructor on 1 Dec.**

---

## Prompt 2b: Make S3 website hosting the final setup (no CloudFront)
```
Change of plan: my AWS account is not verified for CloudFront, and my lecturer approved hosting without it. The S3 static website we already set up becomes the FINAL hosting. SPEC.md is already updated.
1. Show me, then (after I approve) delete the unused Origin Access Control E27IARNYOOBSGB. Do not create anything new.
2. Keep the bucket as a public-read S3 website. Confirm the bucket policy only allows s3:GetObject on this bucket, and that it contains only the site files (no data/, artifacts/ or Customer IDs).
3. Simplify scripts/deploy.sh: S3 sync only, remove the CloudFront invalidation and DISTRIBUTION_ID.
4. README.md: remove the "temporary" note, keep the S3 website link as the live link, and add one line: "Hosted on S3 static website hosting without CloudFront (account not verified for CloudFront; approved by the lecturer)."
5. BUILD_LOG.md: replace the "Still to do (resume here)" CloudFront list with a dated entry recording this decision and why.
6. Run scripts/deploy.sh, check the live link still loads, and commit.
```
**You check:** open the link on your phone (it's http, not https, which is expected). Remember to tell your lecturer the hosting change in the memo or README.

---

## Prompt 2c: Pink-and-white restyle (optional, run now so the 1 Dec link already looks right)
```
Restyle the current dashboard skeleton to follow the new "Look and feel" section of SPEC.md: VERY pink and VERY white. White page background, soft-pink cards and table stripes, strong-pink nav bar, buttons and KPI accents, pink chart colours, and text in deep plum / dark rose so it stays readable (white text only on strong-pink backgrounds). Put every colour in CSS variables at the top of site/style.css. Check text contrast meets WCAG AA, check laptop and phone widths, then run scripts/deploy.sh and commit.
```
**You check:** open the live link. If any text is hard to read, tell Claude Code which one and note it in BUILD_LOG.md.

---

## Prompt 3: Clean, panel, features, target, split
```
Write src/02_panel.py, following SPEC.md exactly.
1. Clean the transactions as described in SPEC.md (cancellations, non-product codes, Quantity/Price <= 0, duplicates, drop Dec 2011). Print how many rows each step removes.
2. Build the product x month panel (StockCode, month), including zero-sales months after a product's first sale.
3. Compute every feature listed in SPEC.md, using ONLY months <= t (plus calendar facts about t+1). Use Customer ID only to count distinct customers, then drop it.
4. Compute eligibility, baseline_units, and the target `stall` for month t+1.
5. Add a `split` column (train / validation / test / live) using the month ranges in SPEC.md.
6. Save data/processed/panel.parquet.
7. Write a leakage self-test (tests/test_leakage.py): for a few random products, recompute features by hand from the raw transactions truncated at month t and assert they match.
Print: rows per split, stall rate per split, number of eligible products, and feature missing-value rates. Update DATA_CARD.md with the cleaning steps, then commit.
```
**You check:**
- The stall rate is plausible (roughly 20–45%) and similar across splits.
- The test split has thousands of rows.
- Open the parquet and check one product by hand against the raw data. If the numbers look off, write it in BUILD_LOG.md.

---

## Prompt 4: Baselines, LightGBM, calibration, EV threshold (no test data)
```
Write src/03_train.py. It must NOT load or use test rows. Assert this in code.
1. Baseline 1: the rule from SPEC.md. Baseline 2: logistic regression on 5-6 standardised core features.
2. Main model: LightGBM with numeric features only, max 300 trees and 31 leaves, early stopping on validation. Do a small tuning grid on validation (learning rate, num_leaves, min_data_in_leaf); keep it under ~20 combinations.
3. Calibrate the LightGBM probabilities on validation (try Platt and isotonic; pick by Brier score).
4. Compute the EV parameters from SPEC.md: estimate s from TRAIN data. Then on validation, compute EV per product and the total EV for policies: model, baseline 1, baseline 2, discount-nothing, discount-everything. Also plot an EV-vs-threshold curve.
5. Save validation metrics (PR-AUC, ROC-AUC, Brier) to artifacts/val_metrics.json, and the trained model + calibrator to artifacts/.
6. Save figures to reports/figures/: PR curves, calibration plot, EV-vs-threshold, feature importance.
Print a comparison table and explain in plain words whether the model beats both baselines on validation. If the validation PR-AUC looks too good to be true, investigate leakage before finishing. Commit.
```
**You check:**
- LightGBM beats both baselines on validation PR-AUC **and** on EV.
- The top features make business sense (recent units, trend, Q4/Christmas).
- If something like `units_t1` appears among the features, that's leakage: log it.

---

## Prompt 5: Segmentation
```
Write src/04_segments.py, following the Segmentation section of SPEC.md. Use only data before 2011-08.
1. Build one row per product with the listed features. Use a log transform where skewed, then standardise.
2. Run K-means for k=2..10 (n_init=10, fixed random_state). Save the elbow and silhouette charts to reports/figures/ and the values to artifacts/k_selection.json.
3. Suggest a k. Explain the trade-off between the charts and business usefulness, then STOP and ask me to confirm k before continuing.
4. After I confirm: fit the final model and profile each segment (size, revenue share, median of each feature). Propose a short name and one recommended pricing action per segment. Save artifacts/segments.json and product -> segment assignments.
Commit.
```
**You check:**
- The names actually match the profiles. For example, a "Christmas seasonals" segment should have a high Q4 share.
- Rename anything that sounds generic. Business sense is part of the grade.

---

## Prompt 6: Final test evaluation and exports for the site (run once)
```
Write src/05_evaluate_export.py. This is the ONLY script allowed to read test rows. It must write artifacts/TEST_USED.txt and refuse to run again unless --force is passed.
1. Evaluate on the test set, exactly once: model vs both baselines vs discount-nothing vs discount-everything. Report PR-AUC, ROC-AUC, Brier, a calibration plot and total EV at the SPEC.md default assumptions.
2. Error analysis ("where the model fails"): metrics by segment, new products (age < 6 months), Christmas items, price band (quartiles), and Q4 vs non-Q4. List the 10 biggest confident misses.
3. Score the LIVE month (2011-11 -> predicting Dec 2011) with the trained, calibrated model. For each product: probability, B_i, C_i, EV_i, action (discount / review: bundle or clear / hold), segment, and the top 3 drivers from LightGBM pred_contrib (SHAP).
4. Export for the site, replacing the placeholders in site/data/:
   - overview.json
   - segments.json (include the elbow/silhouette values)
   - products.json (live month, with the features the what-if page needs, segment medians, and display description)
   - model.json (LightGBM dump_model() + calibrator parameters + feature order)
   - model_card.json
   No Customer ID anywhere. Check this with a grep at the end.
5. Write MODEL_CARD.md: intended use, data, split, baselines, test results, EV assumptions, limits (including the wholesale quantity-tier price effect, the 2-year history, and the Q4 test period), and where it fails.
Commit.
```
**You check:**
- The test numbers are close to the validation numbers. A big drop means overfitting; write it up honestly.
- The size of `site/data/model.json` is reasonable (under a few MB).

---

## Prompt 7: In-browser model with a parity test
```
Write site/model.js: a small JavaScript evaluator for the LightGBM dump in site/data/model.json. It must handle numerical splits, missing values (default_left / missing_type) and the sigmoid, then apply the saved calibrator.
Then write a parity test: Python exports 200 live-month rows with their Python probabilities to tests/parity_rows.json, and a Node script tests/parity.test.js runs model.js on them and asserts the max absolute difference is < 1e-6.
Also add a function that, for any input row, returns the change in probability when each feature is reset to its segment median ("what moves this prediction"), for use on the what-if page.
Run the test, show me the result, and commit.
```
**You check:** the parity test passes. If it failed at first and Claude had to fix missing-value handling, that's a great build-log entry.

---

## Prompt 8: Full dashboard
```
Replace the placeholder pages with the real ones using the JSON in site/data/ and model.js. Follow the Dashboard section of SPEC.md:
1. Overview: decision sentence, KPI tiles (products scored, % at risk, revenue at risk, total EV of the plan, EV vs discount-nothing), filters for segment and Christmas items that update the numbers.
2. Segments: one card per segment (name, size, revenue share, recommended action) + elbow and silhouette charts.
3. Predict & what-if: search/select a product -> show probability, EV, action and the top drivers. Add sliders for price change %, discount d, margin m, recovery r, and last-month units -> probability, threshold and EV update live using model.js.
4. Action list: sortable table ranked by EV with segment/action filters, and a "Download CSV" button that exports exactly the filtered rows.
5. Model card: model vs baselines on test, calibration plot, EV by policy, where it fails, and the EV assumptions.
Style: follow the "Look and feel" section of SPEC.md exactly. The dashboard must be VERY pink and VERY white: white background, soft-pink cards, strong-pink nav/buttons/accents, pink chart colours, and text in deep plum/dark rose so everything stays readable (white text only on strong pink). Put all colours in CSS variables at the top of style.css, and check text contrast meets WCAG AA.
Remove the placeholder banners. Keep it fast and readable, and check it on a narrow (phone) width. Then run scripts/deploy.sh and commit.
```
**You check:**
- Click through every page on the live link.
- Download the CSV and open it in Excel.
- Move a slider and confirm the EV moves in the direction you'd expect. For example, a bigger discount should mean fewer products are worth discounting.

---

## Prompt 9: Final checks and docs
```
Final pass before submission:
1. Re-run src/01..04 from scratch in a clean venv to prove the pipeline reproduces (do NOT re-run 05 on test; just verify its outputs exist).
2. Check the site for console errors, broken links and that every page works on mobile width.
3. Check the AWS cost: list what we created (S3 bucket, zero-spend budget) and confirm nothing else is running (no CloudFront distribution, no leftover Origin Access Control). Show the current month's spend with `aws ce get-cost-and-usage` if allowed.
4. Tidy README.md: the live link, how to reproduce, the repo map, and links to SPEC/DATA_CARD/MODEL_CARD/BUILD_LOG.
5. Review BUILD_LOG.md and list anything still missing compared with the hand-in list in SPEC.md.
Commit and push to my private GitHub repo (create it with `gh repo create --private` if it doesn't exist; ask me first).
```
**You check:** add your own "what Claude got wrong" notes to BUILD_LOG.md, then share the repo with your instructor.

---

## Prompt 10: Two-page decision memo (PDF)
```
Write the two-page decision memo for the hand-in: memo/decision_memo.md (source) and memo/decision_memo.pdf (final). The reader is the pricing manager, not a data scientist: plain business language, no code, no jargon without a one-line explanation.

Content, in this order:
1. Title, my name, date, and the live dashboard link (https://bersupeker.github.io/pricing/).
2. Recommendation in 2-3 sentences at the top: what to do each month, for which products, and what NOT to do. Base it honestly on our results: the model plan beats discount-nothing and both baselines on the test set, discount-everything loses a lot of money, and the gain is modest and seasonal. So recommend a targeted, monthly discount list plus a small controlled pilot to measure the real discount effect before rolling out.
3. Money impact: a small table of EV by policy on the test set (model, logistic regression, rule, discount nothing, discount everything) and the live-month plan (Dec 2011): number of products to discount, revenue at risk, plan EV. Include one sentence on sensitivity from the what-if checks (e.g. discount 5% -> 50% and how the plan EV and product count change).
4. Segment actions: a compact table of the 5 segments with size, revenue share and recommended action.
5. Why trust it: PR-AUC / ROC-AUC vs baselines on the held-out test set (used once), calibration in one sentence, and that the threshold comes from expected value, not 0.5.
6. Limits: margin/discount/recovery are assumptions, not data; recovery r is not measured (no causal evidence of discount effect); wholesale quantity-tier pricing distorts price features; only 2 years of history; test period is Aug–Oct (pre-Christmas); trees are not monotonic; where the model fails (from MODEL_CARD.md).
7. Next steps: 3 bullets (pilot design, what to measure, when to retrain).

Rules:
- EVERY number must come from the repo files (MODEL_CARD.md, README.md, artifacts/, site/data/*.json, BUILD_LOG.md). Do not invent or round in a misleading way. Write memo/numbers_check.md listing each number in the memo with the file and field it came from.
- Exactly 2 A4 pages, no more. Body text 10.5-11 pt, margins at least 1.8 cm. If it doesn't fit, cut words, not font size. At most one small figure (reuse one from reports/figures/ only if it earns its space).
- Styling: print-friendly version of our look: white page, pink accents for headings and table headers (#E6007E / #8C0F4F), deep plum body text (#4A0E2E).
- Build the PDF from HTML with headless Chrome print-to-PDF (or pandoc if easier). Then verify: the page count is 2 (check with pypdf or pdfinfo), render both pages to PNG and look at them for overflow, cut tables or orphaned headings.
Append to BUILD_LOG.md and commit.
```
**You check:** read the PDF yourself. Does the first paragraph tell a manager what to do? Pick 3 numbers and confirm them in numbers_check.md. Make sure your name is right.

---

## Prompt 11: Private hand-in repo `bp.pricing.pv`
```
Create a PRIVATE GitHub repo named bp.pricing.pv for the hand-in. The existing public repo bersupeker/pricing must stay public and unchanged, because GitHub Pages (the live dashboard) needs it on a free account.
1. Check `gh auth status`. Show me the commands before running anything that creates a repo.
2. Run `gh repo create bersupeker/bp.pricing.pv --private` and add it as a second remote named `handin`. Push main with full history. Do NOT change or remove the `origin` remote.
3. Confirm the private repo contains: SPEC.md, DATA_CARD.md, MODEL_CARD.md, BUILD_LOG.md (with the "What Claude got wrong" summary at the top), README.md, memo/decision_memo.pdf, src/, site/, tests/, reports/figures/. Confirm it contains NO data/raw, data/processed, .venv, scripts/deploy.env, AWS credentials or Customer IDs (grep the pushed tree).
4. In README.md, add a short "Hand-in" section at the top: live dashboard link, that this private repo is the hand-in copy of the public hosting repo, and links to the four documents and the memo. Commit and push to BOTH remotes.
5. Print the private repo URL and append a dated entry to BUILD_LOG.md (commit + push to both remotes).
```
**You check:** open https://github.com/bersupeker/bp.pricing.pv while logged in. It should say "Private" and list the files. Share it with your lecturer yourself when you're ready (Settings → Collaborators).

---

## Prompt 12: Add my own catches and changes to the build log
```
Update BUILD_LOG.md with the things I (the user) caught or changed myself. Keep the existing 12-row table as it is, and use the same style. Mark the "How it was caught" column clearly as "Caught by me (user)". Where the mistake came from the chat assistant that wrote SPEC.md and PROMPTS.md rather than from you, say "Claude (chat, SPEC/PROMPTS)".

A) Add rows 13-16 to "Summary: what Claude got wrong and how it was caught":
13. SPEC.md "Repo deliverables" left out the two-page decision memo (PDF) and the presentation slides from the brief's hand-in list. Prompt 9's final check then reported the memo as "not in SPEC's list" instead of as missing. Caught by me (user) by re-reading the hand-in section of the brief. Fix: added the memo prompt (Prompt 10) and memo/ folder; add the memo and slides to SPEC.md "Repo deliverables".
14. The repo was left public, but the brief requires a private repo shared with the lecturer; the final check left it as "user decides". Caught by me (user). Fix: a separate private hand-in repo bp.pricing.pv (Prompt 11); the public repo stays only for GitHub Pages hosting.
15. The dashboard only shows 2011 months (test Aug-Oct 2011, live month Nov 2011 -> Dec 2011) and nowhere states the full data period, so it looked as if the data covered only 2011. Caught by me (user) asking whether the data is 2011 only. Checked: Dec 2009 - Dec 2011 (1,067,371 rows), training from Mar 2010. Fix: state the data period and the back-test framing on the Overview page, in the memo and in README.md.
16. The chat assistant suggested slide wording "I take the role of its pricing manager", which reads as if I pretend to be the manager. Caught by me (user) asking whether we are supposed to assume being a manager. Fix: wording is now "This dashboard is built for the pricing manager of this retailer; using its real 2009-2011 transactions I test what would have happened if they had used it" (memo, README, slides).

B) Add a short section right after the table: "Changes I asked for (not mistakes)", one line each with the reason and the commit/entry where it happened:
- Hosting: CloudFront blocked by AWS account verification -> S3 static website (lecturer approved) -> GitHub Pages (HTTPS) as the main link.
- Look and feel: the dashboard must be very pink and very white, with readable deep-plum text (SPEC "Look and feel").
- Brand name "BP Pricing" in the nav and tab title.
- "Today's money" toggle: amounts can be shown in Oct 2026 pounds using UK CPI (x1.53); display only, model and plan unchanged.
- Private hand-in repo named bp.pricing.pv.
- CSV format choice for Excel in a decimal-comma region (Turkey), checked by me in Excel.

C) Fix 15 on the site: add one line under the decision sentence on the Overview page: "Data: real transactions of a UK online gift retailer, Dec 2009 - Dec 2011 (UCI Online Retail II). Results are a back-test, as if the decision were made in late 2011." Same line in README.md. Deploy to GitHub Pages and check the page.

D) Fix 13 in SPEC.md: add "two-page decision memo (PDF)" and "slides for a 5-minute presentation with live demo" to "Repo deliverables".

Rules: use only facts that are in the repo or in this prompt; do not invent dates or numbers. If something is not done yet (e.g. the memo PDF or the private repo don't exist yet), write its status as "planned (Prompt 10/11)" rather than "done". Add a dated entry for this step at the end of BUILD_LOG.md, then commit (and push to every remote that exists).
```
**You check:** read the table. Every row marked "Caught by me (user)" should be something you actually did; delete any row you don't agree with. Make sure the status of the memo and private repo is correct.

---

## Prompt 13: Slides for the 5-minute presentation with live demo
```
Create the slides for my 5-minute presentation with a live demo: slides/bp_pricing_slides.pptx, plus slides/bp_pricing_slides.pdf if LibreOffice (soffice) is available. Use python-pptx in .venv (add it to requirements.txt). 16:9, our look: white background, strong pink (#E6007E) titles and accents, deep plum (#4A0E2E) text, large readable fonts (titles >= 32 pt, body >= 18 pt), at most ~25 words of text per slide. Put the detail in the speaker notes, not on the slides.

Main slides (about 5 minutes in total, demo included):
1. Title: "BP Pricing: which products to discount each month". My name, date, live dashboard link, private repo name bp.pricing.pv.
2. The decision: who decides (the pricing manager of a real, anonymous UK online gift retailer), how often (monthly), what a wrong call costs (missed stall = lost sales and dead stock; unneeded discount = margin given away). One line: "Real transactions Dec 2009 - Dec 2011 (UCI Online Retail II); results are a back-test as if decided in late 2011."
3. Data and method: product x month panel, stall target (next month < 50% of the 3-month average), time split with the test set used once, leakage test, baselines vs LightGBM, threshold from expected value (53%), not 0.5. A simple diagram, not a wall of text.
4. Segments: the 5 segments with revenue share and one action each (small table or cards).
5. Does it work? A pink bar chart of EV by policy on the test set (model, logistic regression, rule, discount nothing, discount everything) plus ROC-AUC/PR-AUC vs baselines in one line. Make the chart with matplotlib and save it to reports/figures/ev_by_policy.png.
6. LIVE DEMO (a slide that just says "Live demo" and shows the link and a QR code for it). In the notes, the demo script, about 90 seconds: Overview (KPIs, segment filter) -> Segments -> Predict & what-if (pick one product, move the discount slider, show the plan count change) -> Action list (filter, download CSV) -> Model card (where it fails).
7. Recommendation and money impact: the Dec 2011 plan (discount / review / hold counts, plan EV, also in today's money via the CPI factor), "don't discount everything", next step = a small controlled pilot to measure the real discount effect.
8. Limits and what I learned: 3 limits (assumed margin/discount/recovery, wholesale price tiers, 2 years of history and a pre-Christmas test period), plus 2 highlights from BUILD_LOG.md of what Claude got wrong and how I caught it.

Backup slides (after a "Backup" divider): screenshots of the 5 dashboard pages, taken with headless Chrome at laptop width, in case the internet fails during the demo. Also the calibration plot and the "where it fails" table.

Rules:
- EVERY number must come from the repo (MODEL_CARD.md, site/data/*.json, memo/numbers_check.md if it exists, BUILD_LOG.md). Do not invent numbers.
- Speaker notes on every main slide, with a time budget per slide adding up to about 5:00.
- Write slides/SPEAKER_NOTES.md with the full talk track and the demo script, so I can rehearse from it.
- Render every slide to PNG (via the PDF, or LibreOffice) and look at each one: no text overflow, nothing cut off, fonts readable. Fix anything that fails.
Append to BUILD_LOG.md and commit (push to every remote).
```
**You check:** open the .pptx in PowerPoint or Keynote and rehearse once with a timer. Cut text if you go over 5 minutes. Practise the demo with the real link.

---

## Prompt 14: Final hand-in check and submission email
```
Final check before submitting today. Do not change the model or the test set.
1. Check each hand-in item from the brief and report PASS/FAIL with evidence:
   a) Live dashboard link (https://bersupeker.github.io/pricing/): returns 200, all 5 pages load with no console errors, no placeholder banners, and the latest commit is deployed.
   b) Private repo bersupeker/bp.pricing.pv: it is private, it is in sync with the local main, and it contains SPEC.md, DATA_CARD.md, MODEL_CARD.md and BUILD_LOG.md (with the "What Claude got wrong" table, including my rows), README.md, memo/ and slides/. It contains no raw data, .venv, credentials or Customer IDs.
   c) Memo: memo/decision_memo.pdf exists, has exactly 2 pages, and has a recommendation, money impact and model limits.
   d) Slides: slides/bp_pricing_slides.pptx (and .pdf) exist, with a live demo slide and backup screenshots.
   e) Cost: confirm no AWS resources were added since the build log's last AWS entry (from the log; don't sign in to AWS unless I ask). GitHub Pages is free.
2. Create a git tag v1.0-submission and push it to both remotes.
3. Write SUBMISSION.md: the four hand-in items with links/paths, the date, and a one-line status each.
4. Draft (do NOT send) a short submission email to my lecturer in SUBMISSION.md, with: the live dashboard link, the private repo link, and the memo PDF and slides attached. Say one sentence about the hosting change (GitHub Pages instead of S3 + CloudFront because the AWS account was not verified for CloudFront, as approved).
Commit and push. Then print the PASS/FAIL table and anything I still need to do by hand.
```
**You check:** send the email yourself and attach the memo PDF and the slides. Open the live link one last time on your phone.
