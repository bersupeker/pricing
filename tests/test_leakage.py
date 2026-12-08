"""Leakage self-test for src/02_panel.py.

Run: python tests/test_leakage.py   (also works under pytest)

For a few random (product, month t) rows from train/validation (never test):
  1. Hand check: recompute features directly from the cleaned transactions
     truncated at month t, with plain pandas, and compare to panel.parquet.
  2. Truncation check: rebuild the panel from transactions truncated at month t
     and assert every feature (and eligibility/baseline) is unchanged. If any
     feature used data after t, cutting that data off would change it.
"""
import importlib.util
import math
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("panel_mod", ROOT / "src" / "02_panel.py")
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)

N_SAMPLES = 8
SEED = 42
ALLOWED_SPLITS = ["train", "validation"]   # test rows are only for src/05_evaluate_export.py

_cache = {}


def _data():
    if not _cache:
        raw = pd.read_parquet(P.RAW_PATH)
        sales, cancels = P.clean(raw, verbose=False)
        panel = pd.read_parquet(P.OUT_PATH)
        panel = panel[panel["split"].isin(ALLOWED_SPLITS)]
        rows = panel[panel["eligible"]].sample(N_SAMPLES, random_state=SEED)
        _cache.update(sales=sales, cancels=cancels, rows=rows)
    return _cache


def _close(a, b, tol=1e-9):
    a, b = float(a), float(b)
    if math.isnan(a) or math.isnan(b):
        return math.isnan(a) and math.isnan(b)
    return abs(a - b) <= tol * max(1.0, abs(a), abs(b))


def _hand_features(sales, cancels, sc, t):
    """Recompute a set of features with plain pandas, from data truncated at month t."""
    s = sales[(sales["StockCode"] == sc) & (sales["m"] <= t)]
    c = cancels[(cancels["StockCode"] == sc) & (cancels["m"] <= t)]
    units = s.groupby("m")["Quantity"].sum()
    u = lambda k: float(units.get(t - k, 0.0))            # noqa: E731
    w3 = s[s["m"] >= t - 2]
    units_3m = w3["Quantity"].sum()
    rev_3m = (w3["Quantity"] * w3["Price"]).sum()
    canc_3m = -c[c["m"] >= t - 2]["Quantity"].sum()
    in_t = s[s["m"] == t]
    prev3 = s[(s["m"] >= t - 3) & (s["m"] <= t - 1)]["Price"]
    last12 = s[s["m"] >= t - 11]["Price"]
    p_t = in_t["Price"].median() if len(in_t) else np.nan
    mean_3m = units_3m / 3
    return {
        "units_t": u(0), "units_lag1": u(1), "units_lag2": u(2),
        "mean_3m": mean_3m,
        "trend": u(0) / mean_3m if mean_3m > 0 else np.nan,
        "months_with_sales_6m": sum(u(k) > 0 for k in range(6)),
        "age_months": t - s["m"].min(),
        "log_revenue_3m": np.log1p(rev_3m),
        "invoices_t": in_t["Invoice"].nunique(),
        "customers_3m": w3["Customer ID"].dropna().nunique(),
        "countries_3m": w3["Country"].nunique(),
        "uk_share_3m": w3.loc[w3["Country"] == "United Kingdom", "Quantity"].sum() / units_3m,
        "bulk_share_3m": w3.loc[w3["Quantity"] >= 24, "Quantity"].sum() / units_3m,
        "cancel_rate_3m": canc_3m / (units_3m + canc_3m) if units_3m + canc_3m > 0 else np.nan,
        "price_median_t": p_t,
        "price_change_vs_prev3": p_t / prev3.median() - 1 if len(prev3) else np.nan,
        "price_vs_12m_median": p_t / last12.median() - 1,
        "next_month_of_year": (t + 1) % 12 + 1,
        "christmas_item": int(s["Description"].fillna("").str.upper().str.contains("CHRISTMAS|XMAS").any()),
        "baseline_units": mean_3m,
        "eligible": units_3m >= 10,
    }


def test_hand_recomputed_features_match():
    d = _data()
    failures = []
    for _, row in d["rows"].iterrows():
        hand = _hand_features(d["sales"], d["cancels"], row["StockCode"], int(row["m"]))
        for f, v in hand.items():
            if not _close(row[f], v):
                failures.append(f"{row['StockCode']} {row['month']} {f}: panel={row[f]} hand={v}")
    assert not failures, "Hand-computed features differ:\n" + "\n".join(failures)


def test_features_unchanged_when_future_is_cut_off():
    d = _data()
    cols = P.FEATURES + ["eligible", "baseline_units", "units_3m_sum", "revenue_mean_3m"]
    failures = []
    for _, row in d["rows"].iterrows():
        sc, t = row["StockCode"], int(row["m"])
        s = d["sales"][(d["sales"]["StockCode"] == sc) & (d["sales"]["m"] <= t)]
        c = d["cancels"][(d["cancels"]["StockCode"] == sc) & (d["cancels"]["m"] <= t)]
        cut = P.build_panel(s, c, last_month=row["month"])
        cut_row = cut[cut["m"] == t].iloc[0]
        for f in cols:
            if not _close(row[f], cut_row[f]):
                failures.append(f"{sc} {row['month']} {f}: full={row[f]} truncated={cut_row[f]}")
    assert not failures, "Features change when data after t is removed (leakage):\n" + "\n".join(failures)


def test_no_customer_id_in_panel():
    cols = pd.read_parquet(P.OUT_PATH).columns
    assert not any("customer id" in c.lower() or c.lower() == "customer" for c in cols)


if __name__ == "__main__":
    tests = [test_hand_recomputed_features_match, test_features_unchanged_when_future_is_cut_off,
             test_no_customer_id_in_panel]
    d = _data()
    print("Sampled rows:", ", ".join(f"{r.StockCode}@{r.month}" for r in d["rows"].itertuples()))
    for fn in tests:
        fn()
        print(f"PASS {fn.__name__}")
