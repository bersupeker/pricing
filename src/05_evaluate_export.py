"""Final test evaluation (run ONCE), live-month scoring, and exports for the dashboard.

This is the ONLY script allowed to read test rows (CLAUDE.md).

Run:
  python src/05_evaluate_export.py --dry-run   # rehearsal: validation rows stand in for test,
                                               # everything is written to a scratch folder;
                                               # test rows are not read, TEST_USED.txt is not written
  python src/05_evaluate_export.py             # the real, one-time test evaluation + exports
  python src/05_evaluate_export.py --force     # rerun after TEST_USED.txt exists (log why!)
"""
import argparse
import datetime as dt
import json
import pickle
import subprocess
import sys
from pathlib import Path

import lightgbm as lgb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.metrics import average_precision_score, brier_score_loss, precision_recall_curve, roc_auc_score  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PANEL = ROOT / "data" / "processed" / "panel.parquet"
RAW = ROOT / "data" / "processed" / "transactions_raw.parquet"
ART = ROOT / "artifacts"
TEST_USED = ART / "TEST_USED.txt"

CFG = json.loads((ART / "model_config.json").read_text())
FEATURES = CFG["features"]
EV = CFG["ev"]
S, M, D, RR, THR = EV["s"], EV["margin"], EV["discount"], EV["recovery"], EV["threshold"]
AT_RISK_P = 0.40          # "at risk" for the review label and KPIs (see MODEL_CARD.md)
NEW_PRODUCT_AGE = 6
NO_SEGMENT = "New / unsegmented"
PINK, PLUM, PINK_LIGHT, GRID_C, AMBER = "#E6007E", "#4A0E2E", "#FF9CC9", "#F8BBD9", "#B45309"
DECISION = ("At the start of each month, the pricing/merchandising manager of an online gift retailer decides "
            "which products to put on a temporary discount, which to leave alone, and which to review for "
            "bundling or clearance.")


# ---------------------------------------------------------------------------
# Model pieces
# ---------------------------------------------------------------------------
def sigmoid(x):
    return 1 / (1 + np.exp(-x))


def logit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


class Model:
    def __init__(self):
        self.booster = lgb.Booster(model_file=str(ART / "lgbm_model.txt"))
        assert self.booster.feature_name() == FEATURES, "feature order mismatch"
        cal = pickle.load(open(ART / "calibrator.pkl", "rb"))
        assert cal["method"] == "platt"
        self.a = float(cal["calibrator"].coef_[0][0])
        self.b = float(cal["calibrator"].intercept_[0])
        self.logreg = pickle.load(open(ART / "logreg.pkl", "rb"))

    def p_model(self, X):
        raw = self.booster.predict(X[FEATURES], raw_score=True)
        return sigmoid(self.a * logit(sigmoid(raw)) + self.b)

    def p_logreg(self, df):
        d = df.assign(log_mean_3m=np.log1p(df["mean_3m"]))
        return self.logreg["pipeline"].predict_proba(d[self.logreg["features"]])[:, 1]

    @staticmethod
    def p_rule(df):
        fires = (df["units_t"] < 0.5 * df["mean_3m"]).values
        return np.where(fires, CFG["rule"]["p_if_fires"], CFG["rule"]["p_otherwise"]), fires

    def contributions(self, X):
        return self.booster.predict(X[FEATURES], pred_contrib=True)   # (n, F+1), last column = bias


def ev_parts(R):
    L = S * R
    B = RR * M * L - D * R * (1 - S)
    C = D * R
    return B, C


def metrics(y, p):
    out = {"n": int(len(y)), "stall_rate": float(np.mean(y)) if len(y) else None,
           "mean_pred": float(np.mean(p)) if len(y) else None, "pr_auc": None, "roc_auc": None, "brier": None}
    if len(y):
        out["brier"] = float(brier_score_loss(y, p))
        if 0 < y.sum() < len(y):
            out["pr_auc"] = float(average_precision_score(y, p))
            out["roc_auc"] = float(roc_auc_score(y, p))
    return out


def gbp(v):
    return ("−£" if v < 0 else "£") + f"{abs(v):,.0f}"


def r6(x):
    """Round to 6 significant digits for JSON (NaN -> None)."""
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return None
    return float(f"{float(x):.6g}")


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------
def load(eval_split):
    """eval_split=None loads live rows only (used by --refresh-live; never reads test)."""
    splits = ["live"] if eval_split is None else [eval_split, "live"]
    df = pd.read_parquet(PANEL, filters=[("split", "in", splits)])
    assert set(df["split"].unique()) <= set(splits)
    seg = pd.read_csv(ART / "product_segments.csv", dtype={"StockCode": str}).set_index("StockCode")
    df["segment"] = df["StockCode"].map(seg["segment_name"]).fillna(NO_SEGMENT)
    df["segment_id"] = df["StockCode"].map(seg["segment_id"]).fillna(-1).astype(int)
    # Display descriptions: only the two non-personal columns are read
    raw = pd.read_parquet(RAW, columns=["StockCode", "Description"])
    desc = raw.dropna().groupby("StockCode")["Description"].agg(lambda d: d.mode().iat[0]).str.strip()
    df["description"] = df["StockCode"].map(desc).fillna("")
    ev_rows = df[(df["split"] == eval_split) & df["eligible"] & df["stall"].notna()].copy()
    live = df[(df["split"] == "live") & df["eligible"]].copy()
    return ev_rows, live


# ---------------------------------------------------------------------------
# 1-2. Evaluation and error analysis
# ---------------------------------------------------------------------------
def evaluate(ev, model, figdir, label):
    y = ev["stall"].astype(int).values
    p_m = model.p_model(ev)
    p_lr = model.p_logreg(ev)
    p_ru, fires = model.p_rule(ev)
    ev["p"] = p_m
    B, C = ev_parts(ev["revenue_mean_3m"].values)

    def realised(act):
        return float(np.sum(np.where(act, np.where(y == 1, B, -C), 0.0)))

    table = [
        {"model": "LightGBM (calibrated)", **metrics(y, p_m)},
        {"model": "Logistic regression (baseline 2)", **metrics(y, p_lr)},
        {"model": "Rule (baseline 1)", **metrics(y, p_ru)},
    ]
    policies = [
        ("Model (LightGBM)", p_m > THR), ("Rule (baseline 1)", p_ru > THR),
        ("Logistic regression (baseline 2)", p_lr > THR),
        ("Discount nothing", np.zeros(len(y), bool)), ("Discount everything", np.ones(len(y), bool)),
    ]
    ev_by_policy = [{"policy": n, "products_discounted": int(a.sum()), "ev_gbp": realised(a)} for n, a in policies]

    # Calibration bins (10 equal-count bins)
    bins = pd.qcut(p_m, 10, labels=False, duplicates="drop")
    cb = pd.DataFrame({"p": p_m, "y": y, "b": bins}).groupby("b").agg(p=("p", "mean"), y=("y", "mean"), n=("y", "size"))
    calib = {"predicted": [r6(v) for v in cb["p"]], "observed": [r6(v) for v in cb["y"]], "n": cb["n"].astype(int).tolist()}

    # Error analysis slices
    q = ev["price_median_t"]
    qs = q.quantile([0.25, 0.5, 0.75]).values
    band = pd.cut(q, [-np.inf, *qs, np.inf], labels=[f"Q1 (≤ £{qs[0]:.2f})", f"Q2 (£{qs[0]:.2f}–{qs[1]:.2f})",
                                                     f"Q3 (£{qs[1]:.2f}–{qs[2]:.2f})", f"Q4 (> £{qs[2]:.2f})"])
    band = band.astype(str).where(q.notna(), "No sales in month t")
    slices = {
        "Segment": ev["segment"],
        "Product age": np.where(ev["age_months"] < NEW_PRODUCT_AGE, f"New (< {NEW_PRODUCT_AGE} months)", f"Established (≥ {NEW_PRODUCT_AGE} months)"),
        "Christmas item": np.where(ev["christmas_item"] == 1, "Christmas/Xmas item", "Other items"),
        "Price band (month t)": band,
        "Target month": np.where(ev["next_is_q4"] == 1, "Q4 (Oct–Dec)", "Non-Q4"),
    }
    slice_rows = []
    for dim, labels in slices.items():
        labels = pd.Series(np.asarray(labels), index=ev.index)
        for lab in sorted(labels.unique()):
            mask = (labels == lab).values
            slice_rows.append({"dimension": dim, "slice": lab, **metrics(y[mask], p_m[mask])})

    # 10 biggest confident misses
    ev["abs_err"] = np.abs(y - p_m)
    miss = ev.sort_values("abs_err", ascending=False).head(10)
    misses = [{
        "stock_code": r.StockCode, "description": r.description, "month": r.month, "segment": r.segment,
        "p_stall": r6(r.p), "stalled": int(r.stall), "units_t": r6(r.units_t), "baseline_units": r6(r.baseline_units),
        "units_next": r6(r.label_units_next),
        "type": "false alarm (predicted stall, sales held up)" if r.stall == 0 else "missed stall (predicted safe, sales collapsed)",
    } for r in miss.itertuples()]

    # Figures
    figdir.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(5.6, 5.2))
    ax.plot([0, 1], [0, 1], color=PLUM, linestyle=":", linewidth=1, label="Perfect")
    for p, lab, col, ls, mk in [(p_m, "LightGBM calibrated", PINK, "-", "o"), (p_lr, "Logistic regression", PLUM, "--", "^")]:
        bb = pd.qcut(p, 10, labels=False, duplicates="drop")
        g = pd.DataFrame({"p": p, "y": y, "b": bb}).groupby("b").mean()
        ax.plot(g["p"], g["y"], color=col, linestyle=ls, marker=mk, markersize=6, linewidth=2, label=lab)
    _style(ax, f"Calibration on {label}", "Predicted stall probability", "Observed stall rate")
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.legend(frameon=False, labelcolor=PLUM, fontsize=9)
    fig.tight_layout(); fig.savefig(figdir / f"{label}_calibration.png", dpi=150); plt.close(fig)

    fig, ax = plt.subplots(figsize=(6.4, 4.8))
    for p, lab, col, ls in [(p_m, "LightGBM calibrated", PINK, "-"), (p_lr, "Logistic regression", PLUM, "--")]:
        pr, rc, _ = precision_recall_curve(y, p)
        ax.plot(rc, pr, color=col, linestyle=ls, linewidth=2, label=f"{lab} (PR-AUC {average_precision_score(y, p):.3f})")
    ax.scatter([fires[y == 1].mean()], [y[fires].mean()], s=70, color=AMBER, marker="D", zorder=3,
               label=f"Rule (precision {y[fires].mean():.2f}, recall {fires[y == 1].mean():.2f})")
    ax.axhline(y.mean(), color=PLUM, linewidth=1, linestyle=":", label=f"Random (base rate {y.mean():.2f})")
    _style(ax, f"Precision-recall on {label}", "Recall", "Precision")
    ax.set_xlim(0, 1); ax.set_ylim(0, 1.02); ax.legend(frameon=False, labelcolor=PLUM, fontsize=9)
    fig.tight_layout(); fig.savefig(figdir / f"{label}_pr_curves.png", dpi=150); plt.close(fig)

    return {"rows": int(len(y)), "months": sorted(ev["month"].unique().tolist()), "stall_rate": float(y.mean()),
            "metrics": table, "ev_by_policy": ev_by_policy, "calibration": calib,
            "slices": slice_rows, "confident_misses": misses}


def _style(ax, title, xlabel, ylabel):
    ax.set_title(title, color=PLUM, fontsize=12, fontweight="bold", loc="left")
    ax.set_xlabel(xlabel, color=PLUM); ax.set_ylabel(ylabel, color=PLUM)
    ax.tick_params(colors=PLUM); ax.grid(color=GRID_C, linewidth=0.8); ax.set_axisbelow(True)
    for sp in ax.spines.values():
        sp.set_color(GRID_C)


def failure_notes(res):
    """Short plain-language notes: slices where PR-AUC is clearly below overall, or calibration is off."""
    overall = res["metrics"][0]
    notes = []
    for dim in dict.fromkeys(r["dimension"] for r in res["slices"]):
        rows = [r for r in res["slices"] if r["dimension"] == dim and r["n"] >= 30]
        parts = []
        for r in rows:
            gap = (r["mean_pred"] - r["stall_rate"]) if r["n"] else 0
            pr = f"PR-AUC {r['pr_auc']:.2f}" if r["pr_auc"] is not None else "PR-AUC n/a"
            flag = ""
            if r["pr_auc"] is not None and r["pr_auc"] < overall["pr_auc"] - 0.05:
                flag += " weaker ranking;"
            if abs(gap) > 0.05:
                flag += f" {'over' if gap > 0 else 'under'}-predicts by {abs(gap) * 100:.0f} pts;"
            parts.append(f"{r['slice']}: n={r['n']:,}, stall {r['stall_rate']:.0%}, predicted {r['mean_pred']:.0%}, {pr}{flag}")
        notes.append({"slice": dim, "note": " · ".join(parts)})
    return notes


# ---------------------------------------------------------------------------
# 3. Live scoring
# ---------------------------------------------------------------------------
def score_live(live, model):
    p = model.p_model(live)
    R = live["revenue_mean_3m"].values
    B, C = ev_parts(R)
    evi = p * B - (1 - p) * C
    action = np.where(evi > 0, "discount", np.where(p >= AT_RISK_P, "review: bundle or clear", "hold"))
    contrib = model.contributions(live)
    out = live.assign(p=p, B=B, C=C, ev=evi, action=action)
    drivers = []
    for i in range(len(out)):
        c = contrib[i, :-1]
        top = np.argsort(-np.abs(c))[:3]
        drivers.append([{"feature": FEATURES[j], "value": r6(out[FEATURES[j]].iat[i]), "contribution": r6(c[j])} for j in top])
    out["drivers"] = drivers
    out["bias"] = contrib[:, -1]
    return out.sort_values("ev", ascending=False)


# ---------------------------------------------------------------------------
# 4. Exports
# ---------------------------------------------------------------------------
def full(x):
    """Full float precision for model inputs (NaN -> None)."""
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else float(x)


def products_json(live, assumptions):
    """products.json: live month, everything the what-if page needs."""
    seg_medians = {}
    for name, g in live.groupby("segment"):
        seg_medians[name] = {f: r6(g[f].median()) for f in FEATURES}
    products = []
    for r in live.itertuples():
        products.append({
            "stock_code": r.StockCode, "description": r.description, "segment": r.segment, "segment_id": int(r.segment_id),
            "christmas": bool(r.christmas_item), "p_stall": r6(r.p), "B_gbp": r6(r.B), "C_gbp": r6(r.C), "ev_gbp": r6(r.ev),
            "action": r.action, "revenue_mean_3m_gbp": r6(r.revenue_mean_3m), "baseline_units": r6(r.baseline_units),
            "features": [full(getattr(r, f)) for f in FEATURES], "drivers": r.drivers,
        })
    products_out = {"placeholder": False, "scoring_month": "2011-11", "target_month": "2011-12",
                    "feature_order": FEATURES, "features_note": "each product's 'features' is a list in feature_order, at full precision "
                                     "(rounding can flip a value that sits exactly on a tree split)",
                    "segment_medians": seg_medians,
                    "assumptions": assumptions, "at_risk_p": AT_RISK_P,
                    "drivers_note": "Top 3 LightGBM pred_contrib (SHAP) values in log-odds; positive = pushes towards stall.",
                    "products": products}

    return products_out


def export(live, res, model, out_site, label, eval_months):
    out_site.mkdir(parents=True, exist_ok=True)
    seg_art = json.loads((ART / "segments.json").read_text())
    n = len(live)
    at_risk = live["p"] >= AT_RISK_P
    disc = live["action"] == "discount"
    exp_loss = float((live["p"] * S * live["revenue_mean_3m"]).sum())
    counts = live["action"].value_counts().to_dict()

    # overview.json (keeps the fields the current skeleton reads)
    by_seg = []
    for name, g in live.groupby("segment"):
        by_seg.append({"segment": name, "products_scored": int(len(g)), "at_risk": int((g["p"] >= AT_RISK_P).sum()),
                       "discount": int((g["action"] == "discount").sum()),
                       "revenue_at_risk_gbp": r6((g["p"] * S * g["revenue_mean_3m"]).sum()),
                       "total_ev_gbp": r6(g.loc[g["action"] == "discount", "ev"].sum())})
    overview = {
        "placeholder": False, "decision": DECISION, "scoring_month": "2011-11", "target_month": "2011-12",
        "kpis": {"products_scored": int(n), "pct_at_risk": float(at_risk.mean()),
                 "revenue_at_risk_gbp": r6(exp_loss), "total_ev_gbp": r6(live.loc[disc, "ev"].sum()),
                 "ev_vs_discount_nothing_gbp": r6(live.loc[disc, "ev"].sum()),
                 "products_to_discount": int(disc.sum()), "products_to_review": int(counts.get("review: bundle or clear", 0)),
                 "products_to_hold": int(counts.get("hold", 0))},
        "definitions": {
            "at_risk": f"calibrated stall probability ≥ {AT_RISK_P}",
            "revenue_at_risk": "expected lost revenue next month = Σ p × s × R (R = mean monthly revenue t-2..t)",
            "total_ev": "Σ EV of the products the plan discounts (discount nothing = £0)"},
        "segments": [s["name"] for s in seg_art["segments"]] + ([NO_SEGMENT] if (live["segment"] == NO_SEGMENT).any() else []),
        "by_segment": by_seg,
        "assumptions": {"margin": M, "discount": D, "recovery": RR, "shortfall_s": r6(S), "threshold": r6(THR)},
    }

    # segments.json
    ks = seg_art["k_selection"]
    seg_out = {
        "placeholder": False, "chosen_k": seg_art["k"], "silhouette_chosen": r6(seg_art["silhouette"]),
        "window": seg_art["window"], "products": seg_art["products"], "inclusion": seg_art["inclusion"],
        "feature_definitions": seg_art["feature_definitions"],
        "segments": [{**{k: s[k] for k in ["id", "name", "action", "size"]}, "revenue_share": r6(s["revenue_share"]),
                      "medians": {k: r6(v) for k, v in s["medians"].items()},
                      "live_products_scored": int((live["segment"] == s["name"]).sum())} for s in seg_art["segments"]],
        "elbow": {"k": [r["k"] for r in ks], "inertia": [r6(r["inertia"]) for r in ks]},
        "silhouette": {"k": [r["k"] for r in ks], "score": [r6(r["silhouette"]) for r in ks]},
    }

    products_out = products_json(live, overview["assumptions"])

    # model.json: everything needed to rebuild p in the browser
    dump = model.booster.dump_model()
    model_out = {
        "placeholder": False, "feature_order": FEATURES, "objective": dump.get("objective"),
        "num_trees": len(dump["tree_info"]),
        "calibration": {"method": "platt", "a": model.a, "b": model.b, "clip": 1e-6,
                        "formula": "raw = sum of tree outputs; p_raw = sigmoid(raw); p = sigmoid(a * logit(clip(p_raw, 1e-6, 1-1e-6)) + b)"},
        "rule": CFG["rule"], "ev": {"s": S, "margin": M, "discount": D, "recovery": RR, "threshold": THR},
        "lightgbm": dump,
    }

    # model_card.json (keeps the fields the current skeleton reads)
    card = {
        "placeholder": False, "evaluated_on": label, "test_months": f"{eval_months[0]} to {eval_months[-1]}",
        "rows": res["rows"], "stall_rate": r6(res["stall_rate"]),
        "metrics": [{k: (r6(v) if isinstance(v, float) else v) for k, v in m.items()} for m in res["metrics"]],
        "calibration": res["calibration"],
        "ev_by_policy": [{**e, "ev_gbp": r6(e["ev_gbp"])} for e in res["ev_by_policy"]],
        "failures": failure_notes(res), "slices": [{k: (r6(v) if isinstance(v, float) else v) for k, v in s.items()} for s in res["slices"]],
        "confident_misses": res["confident_misses"],
        "assumptions": overview["assumptions"],
        "validation_metrics": json.loads((ART / "val_metrics.json").read_text())["metrics"],
    }

    files = {"overview.json": overview, "segments.json": seg_out, "products.json": products_out,
             "model.json": model_out, "model_card.json": card}
    for fname, obj in files.items():
        (out_site / fname).write_text(json.dumps(obj, separators=(",", ":"), ensure_ascii=False, allow_nan=False))
    sizes = {f: (out_site / f).stat().st_size for f in files}
    print("\nExported to", out_site, ":", ", ".join(f"{f} {s / 1e6:.2f} MB" for f, s in sizes.items()))
    return card


def customer_id_check(paths):
    pattern = r"customer[ _]?id|customerid"
    hits = subprocess.run(["grep", "-rilIE", pattern, *map(str, paths)], capture_output=True, text=True).stdout.strip()
    assert not hits, f"Customer ID found in: {hits}"
    print(f"grep -rilIE '{pattern}' {' '.join(map(str, paths))}: no matches ✓")


# ---------------------------------------------------------------------------
# 5. MODEL_CARD.md
# ---------------------------------------------------------------------------
def model_card_md(res, live, label):
    m = {r["model"]: r for r in res["metrics"]}
    val = json.loads((ART / "val_metrics.json").read_text())["metrics"]
    vm = val["LightGBM calibrated (platt)"]
    tm = m["LightGBM (calibrated)"]
    evp = "\n".join(f"| {e['policy']} | {e['products_discounted']:,} | {gbp(e['ev_gbp'])} |" for e in res["ev_by_policy"])
    met = "\n".join(f"| {r['model']} | {r['pr_auc']:.3f} | {r['roc_auc']:.3f} | {r['brier']:.3f} |" for r in res["metrics"])
    def fmt(v, spec):
        return "n/a" if v is None else format(v, spec)
    sl = "\n".join(f"| {s['dimension']} | {s['slice']} | {s['n']:,} | {s['stall_rate']:.0%} | {s['mean_pred']:.0%} | "
                   f"{fmt(s['pr_auc'], '.3f')} | {s['brier']:.3f} |" for s in res["slices"])
    misses = "\n".join(f"| {x['stock_code']} | {x['description']} | {x['month']} | {x['p_stall']:.2f} | {x['stalled']} | "
                       f"{x['baseline_units']:,.0f} → {x['units_next']:,.0f} | {x['type'].split(' (')[0]} |" for x in res["confident_misses"])
    counts = live["action"].value_counts()
    B1, C1 = ev_parts(np.array([1.0]))
    txt = f"""# Model card — stall-risk model (BP Pricing)

## Intended use
Monthly decision support for the pricing/merchandising manager of an online gift wholesaler/retailer: at the start of month t, rank active products by the probability that their sales **stall in month t+1** (units < 50% of their t-2..t average) and by the expected value of a temporary discount. Output: discount / review (bundle or clear) / hold, per product.
**Not for:** setting the discount size, automatic repricing without a human, products with < 10 units in the last 3 months (not scored), or other retailers without retraining.

## Data
UCI Online Retail II (CC BY 4.0), Dec 2009 – Dec 2011, one UK online gift retailer, ~1.07M transaction lines (see DATA_CARD.md). Cleaned to 978,462 sales lines and aggregated to a product × month panel (98,684 rows). Customer ID is used only to count distinct customers and never stored in outputs.

## Target, features, split
- Target `stall` = units in t+1 < 0.5 × mean units over t-2..t. Eligible rows: ≥ 10 units in t-2..t.
- 24 numeric features from months ≤ t only (demand, revenue/customers, price, calendar facts about t+1). Leakage self-test: `tests/test_leakage.py`.
- Split by decision month: train 2010-03…2011-04 (35,550 rows), validation 2011-05…07 (7,361), **test {res['months'][0]}…{res['months'][-1]} ({res['rows']:,} rows, used once)**, live 2011-11 ({len(live):,} products scored for Dec 2011).

## Models
- Baseline 1 (rule): "units in t < 50% of the 3-month mean → stall", probability = its validation hit rate ({CFG['rule']['p_if_fires']:.2f} if it fires, {CFG['rule']['p_otherwise']:.2f} otherwise).
- Baseline 2: logistic regression on 6 standardised features.
- Main: LightGBM ({CFG['best_params']['trees']} trees, {CFG['best_params']['num_leaves']} leaves, learning rate {CFG['best_params']['learning_rate']}, min_data_in_leaf {CFG['best_params']['min_data_in_leaf']}), early stopping on validation, Platt-calibrated on validation.

## Results on the {label} set ({res['rows']:,} rows, stall rate {res['stall_rate']:.1%})
| Model | PR-AUC | ROC-AUC | Brier |
|---|---:|---:|---:|
{met}

Validation, for comparison (LightGBM calibrated): PR-AUC {vm['pr_auc']:.3f}, ROC-AUC {vm['roc_auc']:.3f}, Brier {vm['brier']:.3f}. Change on test: PR-AUC {tm['pr_auc'] - vm['pr_auc']:+.3f}, ROC-AUC {tm['roc_auc'] - vm['roc_auc']:+.3f}, Brier {tm['brier'] - vm['brier']:+.3f}.

### Expected value by policy ({label}, realised outcomes, act if p > {THR:.3f})
| Policy | Products discounted | Total EV |
|---|---:|---:|
{evp}

Figures: `reports/figures/{label}_pr_curves.png`, `reports/figures/{label}_calibration.png`.

## EV assumptions (editable on the dashboard)
- R = mean monthly revenue over t-2..t; s = {S:.3f} = average revenue shortfall of stalled products in train; L = s × R.
- Margin m = {M:.0%}, discount d = {D:.0%}, recovery r = {RR:.0%} of the lost revenue if discounted.
- B = r·m·L − d·R·(1−s) = £{B1[0]:.3f} per £1 of monthly revenue; C = d·R = £{C1[0]:.3f}. Act if p > C/(B+C) = **{THR:.3f}** (the same for every product, because B and C both scale with R).
- "Review: bundle or clear" = p ≥ {AT_RISK_P} but discounting has EV ≤ 0. "Hold" = p < {AT_RISK_P}.
- Live plan for Dec 2011: {counts.get('discount', 0):,} discount · {counts.get('review: bundle or clear', 0):,} review · {counts.get('hold', 0):,} hold.

## Where it fails ({label} set)
| Dimension | Slice | Rows | Actual stall | Mean predicted | PR-AUC | Brier |
|---|---|---:|---:|---:|---:|---:|
{sl}

### 10 most confident misses
| StockCode | Description | Month t | p | Stalled | Baseline → next units | Type |
|---|---|---|---:|---:|---|---|
{misses}

## Limits
- **Wholesale quantity-tier pricing:** the retailer sells to many wholesalers with lower unit prices for bulk lines. Price features use the median line price, which mostly reflects list price; a "price change" often reflects a different customer mix (more bulk lines), not a real price decision. The model cannot tell how a *chosen* discount changes demand — the recovery rate r is an assumption, not estimated.
- **Only two years of history:** each calendar month appears once or twice in training, so seasonal effects (next_month_of_year is the 2nd most important feature) are learned from essentially one year. The post-Christmas pattern is learned from a single season.
- **Q4 test period:** test decision months Aug–Oct 2011 predict Sep–Nov, the pre-Christmas wholesale peak, while validation (May–Jul) and most of train are not peak months. Results on the test set may not carry over to quiet months, and vice versa.
- **Live month = December:** the dashboard scores Nov 2011 → Dec 2011. In the one December in training (Nov 2010 → Dec 2010) 55% of products stalled, so the live plan flags many products; the actual December 2011 is incomplete in the data and cannot be checked.
- Validation was used for early stopping, tuning, calibration and the rule's probabilities, so validation numbers are optimistic; the test set is the honest estimate.
- s, m, d and r are single averages; real margins differ by product.
- Products with < 10 units in the last 3 months and products first sold after Sep 2010 (for segments) are not covered or have no segment.
"""
    return txt


# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="rerun even though the test set was already used")
    ap.add_argument("--dry-run", action="store_true", help="use validation instead of test; write to --out")
    ap.add_argument("--out", default=None, help="output folder for --dry-run")
    ap.add_argument("--refresh-live", action="store_true",
                    help="rebuild site/data/products.json from LIVE rows only (never reads test, no TEST_USED check)")
    args = ap.parse_args()

    if args.refresh_live:
        model = Model()
        _, live = load(None)
        scored = score_live(live, model)
        assumptions = json.loads((ROOT / "site" / "data" / "overview.json").read_text())["assumptions"]
        out = ROOT / "site" / "data" / "products.json"
        out.write_text(json.dumps(products_json(scored, assumptions), separators=(",", ":"), ensure_ascii=False, allow_nan=False))
        print(f"Refreshed {out.relative_to(ROOT)} from {len(scored):,} live rows ({out.stat().st_size / 1e6:.2f} MB); test rows not read")
        customer_id_check([ROOT / "site", ART])
        return

    if args.dry_run:
        assert args.out, "--dry-run needs --out <scratch folder>"
        eval_split, label = "validation", "validation_dryrun"
        base = Path(args.out)
        out_site, figdir, card_path = base / "site_data", base / "figures", base / "MODEL_CARD.md"
    else:
        if TEST_USED.exists() and not args.force:
            sys.exit(f"REFUSING: the test set was already used ({TEST_USED.relative_to(ROOT)}):\n"
                     f"{TEST_USED.read_text()}\nRerun with --force only if you have a documented reason.")
        eval_split, label = "test", "test"
        out_site, figdir, card_path = ROOT / "site" / "data", ROOT / "reports" / "figures", ROOT / "MODEL_CARD.md"

    model = Model()
    ev, live = load(eval_split)
    if not args.dry_run:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout.strip()
        prev = TEST_USED.read_text() if TEST_USED.exists() else ""
        TEST_USED.write_text(prev + f"Test set read on {dt.datetime.now().isoformat(timespec='seconds')} "
                                    f"by src/05_evaluate_export.py at commit {commit}"
                             f"{' (--force)' if args.force else ''}; {len(ev):,} eligible test rows.\n")
    print(f"Evaluating on {label}: {len(ev):,} rows, months {sorted(ev['month'].unique())}")

    res = evaluate(ev, model, figdir, label)
    print("\n=== Metrics ===")
    for r in res["metrics"]:
        print(f"  {r['model']:<34} PR-AUC {r['pr_auc']:.4f}  ROC-AUC {r['roc_auc']:.4f}  Brier {r['brier']:.4f}")
    print(f"  base rate {res['stall_rate']:.4f}")
    print(f"\n=== Total EV by policy (act if p > {THR:.3f}) ===")
    for e in res["ev_by_policy"]:
        print(f"  {e['policy']:<34} {e['products_discounted']:>6,} discounted   £{e['ev_gbp']:>12,.0f}")
    print("\n=== Where it fails ===")
    for s in res["slices"]:
        pr = "  n/a " if s["pr_auc"] is None else f"{s['pr_auc']:.3f}"
        print(f"  {s['dimension']:<21}{s['slice']:<30} n={s['n']:>5,}  stall {s['stall_rate']:.0%}  pred {s['mean_pred']:.0%}  PR-AUC {pr}  Brier {s['brier']:.3f}")
    print("\n=== 10 most confident misses ===")
    for x in res["confident_misses"]:
        print(f"  {x['stock_code']:<8}{x['description'][:34]:<35}{x['month']}  p={x['p_stall']:.2f} stalled={x['stalled']}  "
              f"{x['baseline_units']:,.0f} → {x['units_next']:,.0f}")

    scored = score_live(live, model)
    c = scored["action"].value_counts()
    print(f"\n=== Live month 2011-11 -> Dec 2011: {len(scored):,} products scored ===")
    print(f"  discount {c.get('discount', 0):,} · review {c.get('review: bundle or clear', 0):,} · hold {c.get('hold', 0):,}; "
          f"mean p {scored['p'].mean():.2f}; plan EV £{scored.loc[scored['action'] == 'discount', 'ev'].sum():,.0f}")
    print(scored.groupby("segment")["action"].value_counts().unstack(fill_value=0).to_string())

    export(scored, res, model, out_site, label, res["months"])
    card_path.write_text(model_card_md(res, scored, label))
    print(f"Wrote {card_path}")
    # Every published file (all of site/) and every artifact; docs such as MODEL_CARD.md may *mention* Customer ID.
    customer_id_check([out_site, ART] + ([] if args.dry_run else [ROOT / "site"]))


if __name__ == "__main__":
    main()
