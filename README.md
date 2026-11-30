# Product Pricing Intervention Dashboard

Monthly decision support for an online gift retailer: which products to discount, leave alone, or review for bundling/clearance, based on a predicted "stall" next month. See [SPEC.md](SPEC.md).

## Live site
**http://pricing-dashboard-102364304304.s3-website.eu-north-1.amazonaws.com**

> Temporary link (S3 static website, HTTP only). The AWS account is waiting for AWS Support verification before CloudFront can be used. Once approved, the site moves to a private bucket behind CloudFront (HTTPS) and this link will be replaced.
>
> The site currently shows **placeholder data** (yellow banner on every page).

## Pages
Overview · Segments · Predict & what-if · Action list · Model card

## Repo layout
| Path | What |
|---|---|
| `src/` | Numbered Python scripts, run in order (`python src/01_load.py`, ...) |
| `site/` | Static dashboard (HTML/CSS/JS, Chart.js vendored), data in `site/data/*.json` |
| `scripts/deploy.sh` | Upload `site/` to S3 (+ CloudFront invalidation once it exists) |
| `artifacts/`, `reports/figures/` | Model outputs and charts |
| `DATA_CARD.md`, `BUILD_LOG.md` | Data documentation and build history |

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
DISTRIBUTION_ID=
```
then run `./scripts/deploy.sh` (sign in first with `aws login --profile pricing-dashboard` if the session expired).

## Data
UCI Online Retail II, CC BY 4.0. Customer IDs are never published. See [DATA_CARD.md](DATA_CARD.md).
