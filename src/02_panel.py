"""Clean transactions, build the product x month panel, features, target and split.

Run: python src/02_panel.py
Input:  data/processed/transactions_raw.parquet   (from src/01_load.py)
Output: data/processed/panel.parquet

Follows SPEC.md. Every feature for decision month t uses only months <= t, except the
calendar facts about t+1. Columns prefixed `label_` (and `stall`) describe month t+1:
they are targets / evaluation inputs and must never be used as model features.
Customer ID is used only to count distinct customers and is not written to the output.
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_PATH = ROOT / "data" / "processed" / "transactions_raw.parquet"
OUT_PATH = ROOT / "data" / "processed" / "panel.parquet"

PRODUCT_RE = r"^\d{5}[A-Za-z]*$"
DATA_START = "2009-12"      # first month in the data
LAST_MONTH = "2011-11"      # last complete month (Dec 2011 is dropped)
SPLITS = [                  # (name, first decision month, last decision month)
    ("train", "2010-03", "2011-04"),
    ("validation", "2011-05", "2011-07"),
    ("test", "2011-08", "2011-10"),
    ("live", "2011-11", "2011-11"),
]
UK = "United Kingdom"
BULK_QTY = 24
ELIGIBLE_MIN_UNITS = 10
STALL_RATIO = 0.5

# Model features: numeric only, from months <= t (+ calendar facts about t+1).
FEATURES = [
    # demand
    "units_t", "units_lag1", "units_lag2", "mean_3m", "mean_6m", "trend", "cv_6m",
    "months_with_sales_6m", "age_months", "seasonal_ratio_ly",
    # revenue and customers
    "log_revenue_3m", "invoices_t", "customers_3m", "countries_3m",
    "uk_share_3m", "bulk_share_3m", "cancel_rate_3m",
    # price
    "price_median_t", "price_change_vs_prev3", "price_cv_3m", "price_vs_12m_median",
    # calendar and product
    "next_month_of_year", "next_is_q4", "christmas_item",
]
# Known at the start of month t but not model features (used for eligibility and EV).
INFO_COLS = ["eligible", "baseline_units", "units_3m_sum", "revenue_mean_3m"]
LABEL_COLS = ["label_units_next", "label_revenue_next", "stall"]


def month_index(s) -> int:
    """'YYYY-MM' -> integer month index (year*12 + month - 1)."""
    y, m = str(s)[:7].split("-")
    return int(y) * 12 + int(m) - 1


def month_label(idx: pd.Series) -> pd.Series:
    idx = idx.astype(int)
    return (idx // 12).astype(str) + "-" + (idx % 12 + 1).astype(str).str.zfill(2)


# ---------------------------------------------------------------------------
# 1. Cleaning
# ---------------------------------------------------------------------------
def clean(raw: pd.DataFrame, verbose: bool = True):
    """Return (sales, cancels): cleaned sales lines and cancellation lines.

    Steps (counts are rows removed from the sales stream):
      1. cancellations (Invoice starts with "C") -> moved to `cancels`
      2. non-product StockCodes
      3. Quantity <= 0 or Price <= 0
      4. exact duplicate rows
      5. December 2011
    Cancellation lines get steps 2, 4 and 5 too (they always have Quantity < 0).
    """
    df = raw.copy()
    df["m"] = df["InvoiceDate"].dt.year * 12 + df["InvoiceDate"].dt.month - 1
    log = [("raw rows", len(df), 0)]

    def step(name, keep_mask):
        nonlocal df
        before = len(df)
        df = df[keep_mask]
        log.append((name, len(df), before - len(df)))

    is_cancel = df["Invoice"].str.startswith("C", na=False)
    cancels = df[is_cancel].copy()
    step("1. cancellations removed (kept for cancel-rate feature)", ~is_cancel)
    step("2. non-product StockCodes", df["StockCode"].str.match(PRODUCT_RE, na=False))
    step("3. Quantity <= 0 or Price <= 0", (df["Quantity"] > 0) & (df["Price"] > 0))
    before = len(df)
    df = df.drop_duplicates()
    log.append(("4. exact duplicate rows", len(df), before - len(df)))
    step("5. December 2011 (incomplete month)", df["m"] < month_index("2011-12"))

    c0 = len(cancels)
    cancels = cancels[cancels["StockCode"].str.match(PRODUCT_RE, na=False)]
    cancels = cancels[cancels["Quantity"] < 0].drop_duplicates()
    cancels = cancels[cancels["m"] < month_index("2011-12")]

    if verbose:
        print("=== Cleaning (sales rows) ===")
        for name, n, removed in log:
            print(f"  {name:<58} removed {removed:>9,}   remaining {n:>9,}")
        print(f"  cancellation lines kept for the feature: {len(cancels):,} (of {c0:,})")
    return df.reset_index(drop=True), cancels.reset_index(drop=True)


# ---------------------------------------------------------------------------
# 2-5. Panel, features, target, split
# ---------------------------------------------------------------------------
def _window_expand(df: pd.DataFrame, offsets) -> pd.DataFrame:
    """Copy each row to every decision month t = m + k (k in offsets).

    A line from month m then contributes to the windows of the decision months
    it belongs to. Offsets are >= 0, so nothing from after t reaches month t.
    """
    parts = []
    for k in offsets:
        p = df.copy()
        p["m"] = p["m"] + k
        parts.append(p)
    return pd.concat(parts, ignore_index=True)


def _window_nunique(lines: pd.DataFrame, col: str, window: int) -> pd.Series:
    pairs = lines[["sc", "m", col]].dropna().drop_duplicates()
    exp = _window_expand(pairs, range(window)).drop_duplicates()
    return exp.groupby(["sc", "m"]).size()


def build_panel(sales: pd.DataFrame, cancels: pd.DataFrame, last_month: str = LAST_MONTH) -> pd.DataFrame:
    start, last = month_index(DATA_START), month_index(last_month)
    s = pd.DataFrame({
        "sc": sales["StockCode"].astype(str).values,
        "m": sales["m"].astype(int).values,
        "invoice": sales["Invoice"].values,
        "qty": sales["Quantity"].astype(float).values,
        "price": sales["Price"].astype(float).values,
        "customer": sales["Customer ID"].values,
        "country": sales["Country"].values,
        "desc": sales["Description"].fillna("").str.upper().values,
    })
    s["rev"] = s["qty"] * s["price"]
    s["bulk_qty"] = np.where(s["qty"] >= BULK_QTY, s["qty"], 0.0)
    s["uk_qty"] = np.where(s["country"] == UK, s["qty"], 0.0)
    s["xmas"] = s["desc"].str.contains("CHRISTMAS|XMAS", regex=True).astype(int)

    # Monthly aggregates per product
    g = s.groupby(["sc", "m"])
    monthly = pd.DataFrame({
        "units": g["qty"].sum(),
        "revenue": g["rev"].sum(),
        "invoices_t": g["invoice"].nunique(),
        "bulk_units": g["bulk_qty"].sum(),
        "uk_units": g["uk_qty"].sum(),
        "price_median_t": g["price"].median(),
        "xmas_seen": g["xmas"].max(),
    })
    c = cancels[cancels["StockCode"].astype(str).isin(set(s["sc"]))]
    cancel_units = (-c["Quantity"].astype(float)).groupby([c["StockCode"].astype(str), c["m"].astype(int)]).sum()
    cancel_units.index.names = ["sc", "m"]

    # Full calendar grid per product (DATA_START..last_month): months without sales = 0
    first_sale = s.groupby("sc")["m"].min()
    products = first_sale.index.values
    months = np.arange(start, last + 1)
    grid = pd.DataFrame({"sc": np.repeat(products, len(months)), "m": np.tile(months, len(products))})
    p = grid.merge(monthly.reset_index(), on=["sc", "m"], how="left")
    p = p.merge(cancel_units.rename("cancel_units").reset_index(), on=["sc", "m"], how="left")
    for col in ["units", "revenue", "invoices_t", "bulk_units", "uk_units", "cancel_units", "xmas_seen"]:
        p[col] = p[col].fillna(0.0)
    p = p.sort_values(["sc", "m"]).reset_index(drop=True)
    gp = p.groupby("sc", sort=False)

    def roll(col, w, fn="sum", min_periods=1):
        r = gp[col].rolling(w, min_periods=min_periods)
        return getattr(r, fn)().reset_index(level=0, drop=True)

    # --- Demand ---
    p["units_t"] = p["units"]
    p["units_lag1"] = gp["units"].shift(1)
    p["units_lag2"] = gp["units"].shift(2)
    p["units_3m_sum"] = roll("units", 3)
    p["mean_3m"] = p["units_3m_sum"] / 3                      # zeros included
    p["mean_6m"] = roll("units", 6, "mean")                   # mean of available months (data starts 2009-12)
    std_6m = gp["units"].rolling(6, min_periods=1).std(ddof=0).reset_index(level=0, drop=True)
    p["cv_6m"] = np.where(p["mean_6m"] > 0, std_6m / p["mean_6m"], np.nan)
    p["trend"] = np.where(p["mean_3m"] > 0, p["units_t"] / p["mean_3m"], np.nan)
    p["has_sales"] = (p["units"] > 0).astype(float)
    p["months_with_sales_6m"] = roll("has_sales", 6)
    p["age_months"] = p["m"] - p["sc"].map(first_sale)
    # Same month last year (t-12) relative to that period's 3-month mean (t-14..t-12)
    mean3_full = roll("units", 3, "mean", min_periods=3)
    ly_units, ly_mean = gp["units"].shift(12), mean3_full.groupby(p["sc"]).shift(12)
    p["seasonal_ratio_ly"] = np.where(ly_mean > 0, ly_units / ly_mean, np.nan)

    # --- Revenue and customers ---
    rev_3m = roll("revenue", 3)
    p["log_revenue_3m"] = np.log1p(rev_3m)
    p["revenue_mean_3m"] = rev_3m / 3                        # R_i in the EV formula
    units_3m = p["units_3m_sum"]
    p["uk_share_3m"] = np.where(units_3m > 0, roll("uk_units", 3) / units_3m, np.nan)
    p["bulk_share_3m"] = np.where(units_3m > 0, roll("bulk_units", 3) / units_3m, np.nan)
    canc_3m = roll("cancel_units", 3)
    p["cancel_rate_3m"] = np.where(units_3m + canc_3m > 0, canc_3m / (units_3m + canc_3m), np.nan)
    idx = pd.MultiIndex.from_frame(p[["sc", "m"]])
    p["customers_3m"] = _window_nunique(s, "customer", 3).reindex(idx).fillna(0).values
    p["countries_3m"] = _window_nunique(s, "country", 3).reindex(idx).fillna(0).values

    # --- Price (line-level unit prices) ---
    lines = s[["sc", "m", "price"]]
    prev3_med = _window_expand(lines, [1, 2, 3]).groupby(["sc", "m"])["price"].median()
    med_12m = _window_expand(lines, range(12)).groupby(["sc", "m"])["price"].median()
    w3 = _window_expand(lines, range(3)).groupby(["sc", "m"])["price"]
    cv3 = (w3.std(ddof=0) / w3.mean())
    prev3_med, med_12m, cv3 = (x.reindex(idx).values for x in (prev3_med, med_12m, cv3))
    p["price_change_vs_prev3"] = p["price_median_t"] / prev3_med - 1
    p["price_cv_3m"] = cv3
    p["price_vs_12m_median"] = p["price_median_t"] / med_12m - 1

    # --- Calendar facts about t+1, and product flag (descriptions seen up to t) ---
    p["next_month_of_year"] = (p["m"] + 1) % 12 + 1
    p["next_is_q4"] = p["next_month_of_year"].isin([10, 11, 12]).astype(int)
    p["christmas_item"] = gp["xmas_seen"].cummax().astype(int)

    # --- Eligibility, baseline, target (month t+1) ---
    p["eligible"] = p["units_3m_sum"] >= ELIGIBLE_MIN_UNITS
    p["baseline_units"] = p["units_3m_sum"] / 3
    p["label_units_next"] = gp["units"].shift(-1)            # NaN for the last month
    p["label_revenue_next"] = gp["revenue"].shift(-1)
    stall = (p["label_units_next"] < STALL_RATIO * p["baseline_units"]).astype(float)
    p["stall"] = np.where(p["eligible"] & p["label_units_next"].notna(), stall, np.nan)

    # Keep months from each product's first sale onward
    p = p[p["m"] >= p["sc"].map(first_sale)].copy()

    # --- Split ---
    p["split"] = "burn_in"
    for name, a, b in SPLITS:
        p.loc[p["m"].between(month_index(a), month_index(b)), "split"] = name

    p["month"] = month_label(p["m"])
    p = p.rename(columns={"sc": "StockCode"})
    cols = ["StockCode", "month", "m", "split"] + FEATURES + INFO_COLS + LABEL_COLS
    return p[cols].reset_index(drop=True)


def main() -> None:
    raw = pd.read_parquet(RAW_PATH)
    sales, cancels = clean(raw)
    panel = build_panel(sales, cancels)
    assert "Customer ID" not in panel.columns and "customer" not in panel.columns
    panel.to_parquet(OUT_PATH, index=False)
    print(f"\nSaved {OUT_PATH.relative_to(ROOT)}: {len(panel):,} rows, {panel['StockCode'].nunique():,} products")

    elig = panel[panel["eligible"]]
    order = ["burn_in", "train", "validation", "test", "live"]
    print("\n=== Rows per split ===")
    print(f"  {'split':<11}{'all rows':>10}{'eligible':>10}{'products':>10}{'stall rate':>12}")
    for sp in order:
        a, e = panel[panel["split"] == sp], elig[elig["split"] == sp]
        if sp == "test":
            rate = "(hidden)"           # CLAUDE.md: only 05_evaluate_export.py reads test labels
        elif sp == "live" or e["stall"].notna().sum() == 0:
            rate = "no label"
        else:
            rate = f"{e['stall'].mean():.1%}"
        print(f"  {sp:<11}{len(a):>10,}{len(e):>10,}{e['StockCode'].nunique():>10,}{rate:>12}")
    print(f"  eligible products (any split): {elig['StockCode'].nunique():,}")

    print("\n=== Feature missing-value rates (eligible rows in train, validation, live) ===")
    nt = elig[elig["split"].isin(["train", "validation", "live"])]
    miss = nt[FEATURES].isna().mean().sort_values(ascending=False)
    for f, r in miss.items():
        print(f"  {f:<24}{r:>8.1%}")


if __name__ == "__main__":
    main()
