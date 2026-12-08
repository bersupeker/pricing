"""Product segmentation (SPEC.md "Segmentation"), using only data before 2011-08.

Run:
  python src/04_segments.py          # step 1: k = 2..10, elbow + silhouette, suggest k, then stop
  python src/04_segments.py --k 5    # step 2: fit the confirmed k, profile and save segments

One row per product, from cleaned sales in the window 2010-08 .. 2011-07 (the last full
year before the test period, so every product is measured over the same 12 months and
includes one Christmas season). Products are included if they first sold by 2010-09 (so
they had a full Q4) and sold >= 10 units in the window; newer products get no segment.
"""
import argparse
import importlib.util
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.cluster import KMeans  # noqa: E402
from sklearn.metrics import silhouette_score  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ART, FIG = ROOT / "artifacts", ROOT / "reports" / "figures"
_spec = importlib.util.spec_from_file_location("panel_mod", ROOT / "src" / "02_panel.py")
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)

WINDOW_START, WINDOW_END = "2010-08", "2011-07"   # data before 2011-08 only
FIRST_SALE_BY = "2010-09"
MIN_UNITS = 10
K_RANGE = range(2, 11)
SEED = 42

# SPEC feature list -> column names. Raw (untransformed) values are kept for profiles.
FEATURES = ["revenue", "velocity", "demand_cv", "median_price", "price_cv",
            "trend_slope", "bulk_share", "n_countries", "q4_share"]
ALWAYS_LOG = {"revenue", "median_price"}         # SPEC: "log revenue", "log median price"
SKEW_LIMIT = 1.0                                  # other non-negative features: log1p if skew > this

PINK, PLUM, GRID_C, AMBER = "#E6007E", "#4A0E2E", "#F8BBD9", "#B45309"


def product_table() -> pd.DataFrame:
    sales, _ = P.clean(pd.read_parquet(P.RAW_PATH), verbose=False)
    a, b = P.month_index(WINDOW_START), P.month_index(WINDOW_END)
    assert sales["m"].max() >= a
    first_sale = sales[sales["m"] <= b].groupby("StockCode")["m"].min()
    s = sales[(sales["m"] >= a) & (sales["m"] <= b)].copy()    # nothing from 2011-08 on
    assert s["m"].max() < P.month_index("2011-08")
    s["rev"] = s["Quantity"] * s["Price"]

    months = np.arange(a, b + 1)
    monthly = s.groupby(["StockCode", "m"])["Quantity"].sum().unstack(fill_value=0).reindex(columns=months, fill_value=0)
    g = s.groupby("StockCode")
    units = g["Quantity"].sum()
    df = pd.DataFrame({
        "units": units,
        "revenue": g["rev"].sum(),
        "velocity": monthly.mean(axis=1),                                        # units per month (12-month window)
        "demand_cv": monthly.std(axis=1, ddof=0) / monthly.mean(axis=1),          # CV of monthly units
        "median_price": g["Price"].median(),
        "price_cv": g["Price"].std(ddof=0) / g["Price"].mean(),
        "bulk_share": s[s["Quantity"] >= P.BULK_QTY].groupby("StockCode")["Quantity"].sum().reindex(units.index, fill_value=0) / units,
        "n_countries": g["Country"].nunique(),
        "q4_share": s[(s["m"] % 12 + 1).isin([10, 11, 12])].groupby("StockCode")["Quantity"].sum().reindex(units.index, fill_value=0) / units,
    })
    # Trend slope: OLS slope of log1p(monthly units) per month over the window (growth rate per month)
    x = np.arange(len(months)) - (len(months) - 1) / 2
    df["trend_slope"] = (np.log1p(monthly.values) @ x / (x @ x))
    df["first_sale"] = first_sale.reindex(df.index)
    df["description"] = g["Description"].agg(lambda d: d.dropna().mode().iat[0] if d.notna().any() else "")
    keep = (df["first_sale"] <= P.month_index(FIRST_SALE_BY)) & (df["units"] >= MIN_UNITS)
    df = df[keep].copy()
    df.index.name = "StockCode"
    assert df[FEATURES].notna().all().all()
    return df


def transform(df: pd.DataFrame):
    X = pd.DataFrame(index=df.index)
    logged = []
    for f in FEATURES:
        v = df[f]
        if f in ALWAYS_LOG or (v.min() >= 0 and v.skew() > SKEW_LIMIT):
            X[f] = np.log1p(v) if f not in ALWAYS_LOG else np.log(v)
            logged.append(f)
        else:
            X[f] = v
    scaler = StandardScaler().fit(X)
    return pd.DataFrame(scaler.transform(X), index=X.index, columns=FEATURES), scaler, logged


def style(ax, title, xlabel, ylabel):
    ax.set_title(title, color=PLUM, fontsize=12, fontweight="bold", loc="left")
    ax.set_xlabel(xlabel, color=PLUM); ax.set_ylabel(ylabel, color=PLUM)
    ax.tick_params(colors=PLUM); ax.grid(color=GRID_C, linewidth=0.8); ax.set_axisbelow(True)
    for sp in ax.spines.values():
        sp.set_color(GRID_C)


def select_k(df, Z, logged):
    rows = []
    for k in K_RANGE:
        km = KMeans(n_clusters=k, n_init=10, random_state=SEED).fit(Z)
        sizes = np.bincount(km.labels_)
        rows.append({"k": k, "inertia": float(km.inertia_), "silhouette": float(silhouette_score(Z, km.labels_)),
                     "smallest_cluster": int(sizes.min()), "largest_cluster": int(sizes.max())})
    res = pd.DataFrame(rows)
    print(f"\nProducts: {len(df):,} | window {WINDOW_START}..{WINDOW_END} | log-transformed: {', '.join(logged)}")
    print(res.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    (ART / "k_selection.json").write_text(json.dumps({
        "window": [WINDOW_START, WINDOW_END], "products": len(df), "features": FEATURES, "log_transformed": logged,
        "n_init": 10, "random_state": SEED, "results": rows}, indent=2))

    for col, fname, title, ylab in [("inertia", "segments_elbow.png", "Elbow: K-means inertia by k", "Inertia (within-cluster sum of squares)"),
                                    ("silhouette", "segments_silhouette.png", "Silhouette score by k", "Mean silhouette (higher = better separated)")]:
        fig, ax = plt.subplots(figsize=(6.0, 4.2))
        ax.plot(res["k"], res[col], color=PINK, linewidth=2, marker="o", markersize=7)
        style(ax, title, "k (number of segments)", ylab)
        ax.set_xticks(list(K_RANGE))
        fig.tight_layout(); fig.savefig(FIG / fname, dpi=150); plt.close(fig)
    print("Saved artifacts/k_selection.json, reports/figures/segments_elbow.png, segments_silhouette.png")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--k", type=int, help="confirmed number of segments (fits and saves the final model)")
    args = ap.parse_args()
    ART.mkdir(exist_ok=True); FIG.mkdir(parents=True, exist_ok=True)
    df = product_table()
    Z, scaler, logged = transform(df)
    if args.k is None:
        select_k(df, Z, logged)
        print("\nNext: confirm k, then run  python src/04_segments.py --k <k>")
        return
    fit_final(df, Z, scaler, logged, args.k)


# Names and one pricing action per segment (k = 5, confirmed by the user on 2026-12-08).
# Roles are found from the profiles (not cluster ids), so they stay right if ids change.
ACTIONS = {
    "Year-round bestsellers": "Protect margin: no blanket discounts; discount only when the model flags a likely stall, with short, small promotions.",
    "Higher-price steady sellers": "Main target for model-driven discounts: act on flagged products early to restore momentum.",
    "Christmas & winter seasonals": "Hold full price before Christmas; clear leftover stock with discounts or bundles from January.",
    "Budget bulk-order lines": "Use volume-tier pricing for bulk buyers instead of across-the-board discounts.",
    "Slow-moving niche items": "Don't discount: review for bundling with bestsellers or for delisting.",
}


def name_segments(prof: pd.DataFrame) -> dict:
    """Map cluster id -> name using the profile medians (k = 5 only)."""
    left = set(prof.index)
    pick = lambda col, fn: (fn(prof.loc[sorted(left), col]))  # noqa: E731
    names = {}
    for name, col, fn in [("Slow-moving niche items", "velocity", lambda s: s.idxmin()),
                          ("Year-round bestsellers", "revenue_share", lambda s: s.idxmax()),
                          ("Christmas & winter seasonals", "q4_share", lambda s: s.idxmax()),
                          ("Budget bulk-order lines", "bulk_share", lambda s: s.idxmax())]:
        cid = pick(col, fn)
        names[cid] = name
        left.discard(cid)
    (last,) = left
    names[last] = "Higher-price steady sellers"
    # Sanity: each name must still fit its profile relative to all products.
    for cid, name in names.items():
        r = prof.loc[cid]
        if name == "Christmas & winter seasonals":
            assert r["q4_share"] > 1.5 * prof["q4_share"].median(), name
        if name == "Budget bulk-order lines":
            assert r["bulk_share"] > 0.6 and r["median_price"] <= prof["median_price"].min() + 1e-9, name
        if name == "Higher-price steady sellers":
            assert r["median_price"] >= prof["median_price"].median() and r["demand_cv"] < 1.0, name
        if name == "Year-round bestsellers":
            assert abs(r["q4_share"] - prof["q4_share"].median()) < 0.1, name
    return names


def fit_final(df, Z, scaler, logged, k):
    km = KMeans(n_clusters=k, n_init=10, random_state=SEED).fit(Z)
    sil = float(silhouette_score(Z, km.labels_))
    d = df.assign(segment_id=km.labels_)
    total_rev = d["revenue"].sum()
    prof = d.groupby("segment_id").agg(size=("units", "size"), revenue_share=("revenue", lambda r: r.sum() / total_rev))
    med = d.groupby("segment_id")[FEATURES].median()
    prof = prof.join(med)
    if k == 5:
        names = name_segments(prof)
    else:
        names = {i: f"Segment {i + 1}" for i in prof.index}
        print("NOTE: names/actions are only defined for k = 5; using generic names.")
    prof["name"] = prof.index.map(names)
    prof = prof.sort_values("revenue_share", ascending=False)

    pd.set_option("display.width", 220)
    show = prof[["name", "size", "revenue_share"] + FEATURES].copy()
    print(f"\nFinal K-means: k = {k}, silhouette {sil:.3f}, {len(d):,} products")
    print(show.to_string(float_format=lambda v: f"{v:.2f}"))

    segments = []
    for cid, r in prof.iterrows():
        segments.append({
            "id": int(cid), "name": r["name"], "action": ACTIONS.get(r["name"], "To be decided."),
            "size": int(r["size"]), "revenue_share": float(r["revenue_share"]),
            "medians": {f: float(r[f]) for f in FEATURES},
        })
    sel = json.loads((ART / "k_selection.json").read_text()) if (ART / "k_selection.json").exists() else {}
    out = {
        "k": k, "silhouette": sil, "window": [WINDOW_START, WINDOW_END], "products": int(len(d)),
        "inclusion": f"first sale <= {FIRST_SALE_BY} and >= {MIN_UNITS} units in the window",
        "features": FEATURES, "log_transformed": logged,
        "feature_definitions": {
            "revenue": "total revenue in the window (log)", "velocity": "mean units per month",
            "demand_cv": "CV of monthly units", "median_price": "median line unit price (log)",
            "price_cv": "CV of line unit prices", "trend_slope": "OLS slope of log1p(monthly units) per month",
            "bulk_share": "share of units in lines with quantity >= 24", "n_countries": "distinct customer countries",
            "q4_share": "share of units sold in Oct-Dec"},
        "segments": segments,
        "k_selection": sel.get("results", []),
        # To assign new products later: transform features the same way, then nearest centroid.
        "scaler": {"mean": scaler.mean_.tolist(), "scale": scaler.scale_.tolist()},
        "centroids": km.cluster_centers_.tolist(),
    }
    (ART / "segments.json").write_text(json.dumps(out, indent=2))
    assign = d[["segment_id"]].assign(segment_name=d["segment_id"].map(names)).reset_index()
    assign.to_csv(ART / "product_segments.csv", index=False)
    print(f"\nSaved artifacts/segments.json and artifacts/product_segments.csv ({len(assign):,} products)")


if __name__ == "__main__":
    main()
