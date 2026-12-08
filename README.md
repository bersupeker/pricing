# BP Pricing — Product Pricing Intervention Dashboard

Monthly decision support for an online gift retailer: which products to discount, leave alone, or review for bundling/clearance, based on a predicted "stall" next month. See [SPEC.md](SPEC.md).

## Live site
**https://bersupeker.github.io/pricing/** (GitHub Pages, HTTPS — share this one)

AWS mirror: http://pricing-dashboard-102364304304.s3-website.eu-north-1.amazonaws.com

Hosted on S3 static website hosting without CloudFront (account not verified for CloudFront; approved by the lecturer). Because S3 website hosting has no HTTPS and browsers now try HTTPS first, the main link is GitHub Pages.

> The site currently shows **placeholder data** (yellow banner on every page).

## Pages
Overview · Segments · Predict & what-if · Action list · Model card

## Repo layout
| Path | What |
|---|---|
| `src/` | Numbered Python scripts, run in order (`python src/01_load.py`, ...) |
| `tests/` | Self-tests: `python tests/test_leakage.py`; JS/Python model parity: `python tests/export_parity_rows.py` then `node tests/parity.test.js` (or serve the repo root and open `/tests/parity.html`) |
| `site/` | Static dashboard (HTML/CSS/JS, Chart.js vendored), data in `site/data/*.json` |
| `scripts/deploy.sh` | Upload `site/` to the S3 website bucket |
| `.github/workflows/pages.yml` | Publishes `site/` to GitHub Pages on every push to `main` |
| `artifacts/`, `reports/figures/` | Model outputs and charts |
| `DATA_CARD.md`, `MODEL_CARD.md`, `BUILD_LOG.md` | Data and model documentation, build history |

## Run locally
```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python src/01_load.py
python3 -m http.server 8000 -d site   # then open http://localhost:8000
```

## Deploy
Create `scripts/deploy.env` (gitignored):
```
AWS_PROFILE=pricing-dashboard
BUCKET=pricing-dashboard-102364304304
```
GitHub Pages updates itself when you `git push` changes to `site/`. For the S3 mirror, run `./scripts/deploy.sh` (sign in first with `aws login --profile pricing-dashboard` if the session expired).

## Data
UCI Online Retail II, CC BY 4.0. Customer IDs are never published. See [DATA_CARD.md](DATA_CARD.md).
