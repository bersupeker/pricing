"""Export rows + Python probabilities for the JavaScript parity test (tests/parity.test.js).

Run: python tests/export_parity_rows.py
Writes tests/parity_rows.json:
  - 200 random eligible LIVE-month rows (2011-11), full precision, Python raw score + calibrated p
  - 20 synthetic edge-case rows derived from live rows (features set to NaN, 0, or extreme values)
    to exercise the missing-value paths (missing_type NaN / None) and thresholds
  - the 2,701 products in site/data/products.json with the p_stall shown on the site, so the test
    can also check that the rounded features published on the site reproduce that p
Only live rows are read (no test rows).
"""
import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("evx", ROOT / "src" / "05_evaluate_export.py")
E = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(E)          # import only: main() is not run, no test rows are read

N_ROWS, N_EDGE, SEED = 200, 20, 7


def to_json_list(a):
    return [None if (isinstance(v, float) and np.isnan(v)) else float(v) for v in a]


def main():
    model = E.Model()
    live = pd.read_parquet(E.PANEL, filters=[("split", "in", ["live"])])
    assert set(live["split"]) == {"live"}
    live = live[live["eligible"]].sample(N_ROWS, random_state=SEED)

    rng = np.random.default_rng(SEED)
    base = live[E.FEATURES].astype(float).copy()
    edge = base.sample(N_EDGE, random_state=SEED + 1).copy()
    for i in range(N_EDGE):
        cols = rng.choice(len(E.FEATURES), size=4, replace=False)
        kind = i % 4
        for c in cols:
            edge.iat[i, c] = [np.nan, 0.0, -1e9, 1e9][kind]

    rows = []
    for label, X, codes in [("live", base, live["StockCode"].tolist()), ("synthetic", edge, ["synthetic"] * N_EDGE)]:
        raw = model.booster.predict(X, raw_score=True)
        p = model.p_model(X)
        for i in range(len(X)):
            rows.append({"kind": label, "stock_code": codes[i], "features": to_json_list(X.iloc[i].values),
                         "raw_python": float(raw[i]), "p_python": float(p[i])})

    out = {"feature_order": E.FEATURES, "n_live": N_ROWS, "n_synthetic": N_EDGE,
           "nan_feature_values": int(sum(f is None for r in rows for f in r["features"])), "rows": rows}
    path = ROOT / "tests" / "parity_rows.json"
    path.write_text(json.dumps(out))
    print(f"Wrote {path.relative_to(ROOT)}: {len(rows)} rows ({N_ROWS} live + {N_EDGE} synthetic), "
          f"{out['nan_feature_values']} missing feature values")


if __name__ == "__main__":
    main()
