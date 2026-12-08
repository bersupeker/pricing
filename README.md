# BP Pricing — product pricing intervention dashboard

## Hand-in
- **Live dashboard:** https://bersupeker.github.io/pricing/
- **Hand-in copy:** the private repository `bersupeker/bp.pricing.pv`. It holds the same files and full commit history as the public hosting repo [`bersupeker/pricing`](https://github.com/bersupeker/pricing), which stays public because GitHub Pages needs a public repository on a free account.
- **Documents:** [SPEC.md](SPEC.md) · [DATA_CARD.md](DATA_CARD.md) · [MODEL_CARD.md](MODEL_CARD.md) · [BUILD_LOG.md](BUILD_LOG.md) (starts with "What Claude got wrong and how it was caught")
- **Decision memo:** [memo/decision_memo.pdf](memo/decision_memo.pdf)

At the start of each month, the pricing manager of an online gift wholesaler decides which products to **discount**, which to **hold**, and which to **review for bundling or clearance**. This project predicts which products' sales will *stall* next month (units below half of their 3-month average) and turns that into an expected-value plan.

This dashboard is built for the pricing manager of this retailer; using its real 2009-2011 transactions I test what would have happened if they had used it.

Data: real transactions of a UK online gift retailer, Dec 2009 - Dec 2011 (UCI Online Retail II). Results are a back-test, as if the decision were made in late 2011.

## Live dashboard
**https://bersupeker.github.io/pricing/** (GitHub Pages, HTTPS)

| Page | What it shows |
|---|---|
| Overview | The decision, KPIs (products scored, % at risk, revenue at risk, plan EV, EV vs discount-nothing), segment and Christmas filters |
| Segments | 5 product segments with size, revenue share and recommended action; elbow and silhouette charts |
| Predict & what-if | Search a product: stall probability, EV, action, top drivers; sliders for price, units, discount, margin, recovery. The LightGBM model runs in the browser |
| Action list | All 2,701 scored products ranked by EV, sortable and filterable, CSV download (standard or Excel decimal-comma format) |
| Model card | Test results vs baselines, calibration, EV by policy, where the model fails, EV assumptions, limits |

A **£ 2011 / £ today** switch in the nav bar shows money in Oct 2026 pounds (UK CPI ×1.53, `site/data/money.json`). It changes displayed amounts only; the model, threshold and plan stay in 2011 £.

AWS mirror (S3 static website, HTTP only): http://pricing-dashboard-102364304304.s3-website.eu-north-1.amazonaws.com. It is updated by hand with `scripts/deploy.sh`; GitHub Pages is the main link. See "Hosting" below.

> **The S3 mirror is out of date:** it was last uploaded before the real data existed, so it still shows the placeholder dashboard. Use the GitHub Pages link.

## Key results (test set, Aug–Oct 2011 decision months, evaluated once)
| | PR-AUC | ROC-AUC | Brier | EV of policy |
|---|---:|---:|---:|---:|
| **LightGBM (calibrated)** | **0.565** | **0.779** | **0.146** | **£3,741** |
| Logistic regression | 0.480 | 0.687 | 0.177 | £616 |
| Rule (units < 50% of 3-month mean) | 0.364 | 0.652 | 0.170 | −£2,623 |
| Discount nothing / everything | | | | £0 / −£255,379 |

There's no sign of overfitting, but the money is modest and seasonal. Details and failure analysis: [MODEL_CARD.md](MODEL_CARD.md).

## Documents
| File | Contents |
|---|---|
| [SPEC.md](SPEC.md) | The project specification (source of truth) |
| [DATA_CARD.md](DATA_CARD.md) | Data source, licence, cleaning steps, panel summary |
| [MODEL_CARD.md](MODEL_CARD.md) | Intended use, split, baselines, test results, EV assumptions, limits, where it fails |
| [BUILD_LOG.md](BUILD_LOG.md) | Dated build history, including what Claude got wrong and how it was caught (summary at the top) |
| [CLAUDE.md](CLAUDE.md), [PROMPTS.md](PROMPTS.md) | Rules and prompts used to build the project with Claude Code |

## Reproduce
Requires Python 3.11+. Data is downloaded from UCI (about 45 MB; reading the Excel file takes a few minutes).

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python src/01_load.py              # download + read raw data   → data/processed/transactions_raw.parquet
.venv/bin/python src/02_panel.py             # clean, product × month panel, features, target, split
.venv/bin/python tests/test_leakage.py       # leakage self-test (train/validation rows only)
.venv/bin/python src/03_train.py             # baselines + LightGBM, tuned and calibrated on validation
.venv/bin/python src/04_segments.py          # k selection (elbow, silhouette)
.venv/bin/python src/04_segments.py --k 5    # final segments
```

`src/05_evaluate_export.py` is the **only** script that reads the test set, and it has already been run once; `artifacts/TEST_USED.txt` records when. It refuses to run again unless `--force` is passed. Two safe modes:
- `--dry-run --out <folder>`: rehearses everything with validation rows standing in for test.
- `--refresh-live`: rebuilds `site/data/products.json` from live-month rows only.

Run the site locally:
```bash
python3 -m http.server 8000 -d site          # open http://localhost:8000
```

Check the browser model against Python:
```bash
.venv/bin/python tests/export_parity_rows.py
node tests/parity.test.js                    # or: python3 -m http.server 8001, then open /tests/parity.html
```

## Repo map
| Path | What |
|---|---|
| `src/01_load.py … 05_evaluate_export.py` | Pipeline scripts, run in order |
| `tests/` | Leakage self-test; JS/Python parity test (`parity_rows.json`, `parity.test.js`, `parity.html`); money-toggle test (`money_toggle.html`) |
| `artifacts/` | Trained LightGBM model, calibrator, baselines, configs, validation metrics, segments, `TEST_USED.txt` |
| `reports/figures/` | PNG charts (PR curves, calibration, EV vs threshold, feature importance, elbow, silhouette, test curves) |
| `site/` | Static dashboard: `index.html`, `app.js` (pages), `model.js` (in-browser LightGBM + EV), `style.css`, `data/*.json`, `vendor/` (Chart.js, Nunito font) |
| `scripts/deploy.sh` | Upload `site/` to the S3 mirror |
| `.github/workflows/pages.yml` | Publishes `site/` to GitHub Pages on every push to `main` |
| `data/` | Raw and processed data (not committed; recreated by `01`/`02`) |

## Hosting
- **GitHub Pages:** updates itself when `site/` changes are pushed to `main`.
- **S3 mirror:** sign in with `aws login --profile pricing-dashboard`, create `scripts/deploy.env` with `BUCKET=pricing-dashboard-102364304304`, then run `./scripts/deploy.sh`.
- **CloudFront:** not used, because the AWS account is not verified for it (approved by the lecturer).
- **Cost:** AWS Free plan with a zero-spend budget alert; target under $1.

## Data and privacy
UCI Online Retail II (Daqing Chen, 2012), CC BY 4.0. Customer IDs are used only to count distinct customers; they are never written to `artifacts/` or `site/` (checked with a grep in `05_evaluate_export.py`). Raw and processed data are not committed.
