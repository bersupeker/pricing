# Project rules for Claude Code

Read `SPEC.md` before any task. It is the source of truth. If something in a prompt conflicts with SPEC.md, stop and ask.

## Layout
Project root: `~/Desktop/pricing-dashboard`. All paths below are relative to it. Never write files outside this folder.
```
data/raw/            # original download (gitignored)
data/processed/      # parquet files (gitignored)
src/                 # numbered Python scripts, run in order
artifacts/           # trained model, metrics, JSON for the site
reports/figures/     # PNG charts for the memo/slides
site/                # static dashboard (index.html, app.js, style.css, model.js, data/)
```

## Rules
- Python 3.11+ in `.venv`. Pin packages in `requirements.txt`.
- Use scripts, not notebooks. Each script is runnable as `python src/NN_name.py`.
- **Test set:** rows with `split == "test"` may only be read by `src/05_evaluate_export.py`. That script writes `artifacts/TEST_USED.txt` and refuses to run again unless `--force` is passed. No other script may touch test rows.
- **No leakage:** features use only months ≤ t (plus calendar facts about t+1).
- **No personal data:** never write Customer ID to any file in `artifacts/` or `site/`.
- **No paid services:** no SageMaker, EC2, RDS, NAT gateways, QuickSight or paid AI APIs. Ask me before creating or deleting any AWS resource.
- Never commit `data/raw`, `data/processed`, `.venv`, or AWS credentials.
- Keep the site static: plain HTML/CSS/JS. Vendor Chart.js into `site/vendor/` (no build step).
- After each task:
  1. Print a short summary of the key numbers.
  2. Append a dated entry to `BUILD_LOG.md`: what was done, decisions made, and anything you were unsure about.
  3. `git commit` with a clear message.
- If a result looks surprisingly good (e.g. AUC > 0.95), suspect leakage and investigate before continuing.
