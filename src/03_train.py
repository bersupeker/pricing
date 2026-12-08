"""Train baselines + LightGBM, calibrate, and evaluate on VALIDATION only.

Run: python src/03_train.py
Input:  data/processed/panel.parquet (train + validation rows only; test rows are never loaded)
Output: artifacts/lgbm_model.txt, artifacts/calibrator.pkl, artifacts/logreg.pkl,
        artifacts/model_config.json, artifacts/val_metrics.json, reports/figures/*.png
"""
import itertools
import json
import pickle
from pathlib import Path

import lightgbm as lgb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.isotonic import IsotonicRegression  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.metrics import average_precision_score, brier_score_loss, precision_recall_curve, roc_auc_score  # noqa: E402
from sklearn.model_selection import GroupKFold  # noqa: E402
from sklearn.pipeline import make_pipeline  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PANEL = ROOT / "data" / "processed" / "panel.parquet"
ART = ROOT / "artifacts"
FIG = ROOT / "reports" / "figures"
ALLOWED_SPLITS = ["train", "validation"]

# Same feature list as src/02_panel.py (imported to stay in sync)
import importlib.util  # noqa: E402
_spec = importlib.util.spec_from_file_location("panel_mod", ROOT / "src" / "02_panel.py")
_panel_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_panel_mod)
FEATURES = _panel_mod.FEATURES

# Baseline 2: 6 core features, standardised
CORE = ["log_mean_3m", "trend", "cv_6m", "months_with_sales_6m", "log_revenue_3m", "next_is_q4"]

# SPEC.md assumptions
MARGIN, DISCOUNT, RECOVERY = 0.40, 0.15, 0.50

GRID = {"learning_rate": [0.03, 0.1], "num_leaves": [15, 31], "min_data_in_leaf": [20, 100, 300]}  # 12 combos
MAX_TREES = 300
SEED = 42

# Chart colours: SPEC "Look and feel" chart palette
PINK, PLUM, PINK_LIGHT, GRID_C, AMBER = "#E6007E", "#4A0E2E", "#FF9CC9", "#F8BBD9", "#B45309"


def load() -> tuple[pd.DataFrame, pd.DataFrame]:
    # Test rows are filtered out while reading, so they are never in memory.
    df = pd.read_parquet(PANEL, filters=[("split", "in", ALLOWED_SPLITS)])
    assert set(df["split"].unique()) <= set(ALLOWED_SPLITS), "test/live rows loaded!"
    assert "test" not in df["split"].values, "TEST ROWS MUST NOT BE USED IN TRAINING"
    df = df[df["eligible"] & df["stall"].notna()].copy()
    df["log_mean_3m"] = np.log1p(df["mean_3m"])
    tr, va = df[df["split"] == "train"].copy(), df[df["split"] == "validation"].copy()
    assert len(tr) and len(va)
    return tr, va


def metrics(y, p) -> dict:
    return {"pr_auc": float(average_precision_score(y, p)), "roc_auc": float(roc_auc_score(y, p)),
            "brier": float(brier_score_loss(y, p))}


def rule_fires(df) -> np.ndarray:
    """Baseline 1: last month (t) already below half its 3-month average."""
    return (df["units_t"] < 0.5 * df["mean_3m"]).values


def style(ax, title, xlabel, ylabel):
    ax.set_title(title, color=PLUM, fontsize=12, fontweight="bold", loc="left")
    ax.set_xlabel(xlabel, color=PLUM)
    ax.set_ylabel(ylabel, color=PLUM)
    ax.tick_params(colors=PLUM)
    ax.grid(color=GRID_C, linewidth=0.8)
    for s in ax.spines.values():
        s.set_color(GRID_C)
    ax.set_axisbelow(True)


def main() -> None:
    ART.mkdir(exist_ok=True)
    FIG.mkdir(parents=True, exist_ok=True)
    tr, va = load()
    ytr, yva = tr["stall"].astype(int).values, va["stall"].astype(int).values
    print(f"Train rows {len(tr):,} (stall {ytr.mean():.1%}) · Validation rows {len(va):,} (stall {yva.mean():.1%})")

    # ---------------- Baseline 1: rule ----------------
    fire_va = rule_fires(va)
    hit_rate = float(yva[fire_va].mean())          # SPEC: use the rule's validation hit rate
    else_rate = float(yva[~fire_va].mean())
    p_rule = np.where(fire_va, hit_rate, else_rate)
    print(f"\nRule fires on {fire_va.mean():.1%} of validation rows; hit rate {hit_rate:.1%} (else {else_rate:.1%})")

    # ---------------- Baseline 2: logistic regression ----------------
    logreg = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
    logreg.fit(tr[CORE], ytr)
    p_lr = logreg.predict_proba(va[CORE])[:, 1]

    # ---------------- LightGBM grid (early stopping on validation) ----------------
    Xtr, Xva = tr[FEATURES], va[FEATURES]
    results = []
    for lr_, nl, mdl in itertools.product(*GRID.values()):
        params = dict(objective="binary", learning_rate=lr_, num_leaves=nl, min_data_in_leaf=mdl,
                      feature_fraction=0.9, bagging_fraction=0.9, bagging_freq=1, seed=SEED, verbose=-1)
        bst = lgb.train(params, lgb.Dataset(Xtr, ytr), num_boost_round=MAX_TREES,
                        valid_sets=[lgb.Dataset(Xva, yva)],
                        callbacks=[lgb.early_stopping(30, verbose=False)])
        p = bst.predict(Xva, num_iteration=bst.best_iteration)
        results.append({"learning_rate": lr_, "num_leaves": nl, "min_data_in_leaf": mdl,
                        "trees": bst.best_iteration, "pr_auc": average_precision_score(yva, p), "bst": bst})
    grid_df = pd.DataFrame([{k: v for k, v in r.items() if k != "bst"} for r in results]).sort_values("pr_auc", ascending=False)
    print("\nLightGBM grid (validation PR-AUC):")
    print(grid_df.to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    best = max(results, key=lambda r: r["pr_auc"])
    bst = best["bst"]
    p_raw = bst.predict(Xva, num_iteration=bst.best_iteration)

    # ---------------- Calibration on validation (choose by out-of-fold Brier) ----------------
    # Choosing on in-sample Brier would always favour isotonic, so we compare with
    # 5-fold CV inside validation, grouped by product, then refit the winner on all of it.
    logit = lambda p: np.log(np.clip(p, 1e-6, 1 - 1e-6) / (1 - np.clip(p, 1e-6, 1 - 1e-6)))  # noqa: E731
    makers = {"platt": lambda: LogisticRegression(C=1e6), "isotonic": lambda: IsotonicRegression(out_of_bounds="clip")}
    oof = {k: np.zeros(len(yva)) for k in makers}
    for f_tr, f_te in GroupKFold(n_splits=5).split(p_raw, yva, groups=va["StockCode"]):
        for name, make in makers.items():
            cal = make()
            if name == "platt":
                cal.fit(logit(p_raw[f_tr]).reshape(-1, 1), yva[f_tr])
                oof[name][f_te] = cal.predict_proba(logit(p_raw[f_te]).reshape(-1, 1))[:, 1]
            else:
                cal.fit(p_raw[f_tr], yva[f_tr])
                oof[name][f_te] = cal.predict(p_raw[f_te])
    cal_brier = {k: float(brier_score_loss(yva, v)) for k, v in oof.items()}
    cal_name = min(cal_brier, key=cal_brier.get)
    calibrator = makers[cal_name]()
    if cal_name == "platt":
        calibrator.fit(logit(p_raw).reshape(-1, 1), yva)
    else:
        calibrator.fit(p_raw, yva)
    p_cal = oof[cal_name]           # out-of-fold calibrated probabilities -> honest validation metrics
    print(f"\nCalibration (out-of-fold Brier on validation): raw {brier_score_loss(yva, p_raw):.4f} · "
          f"platt {cal_brier['platt']:.4f} · isotonic {cal_brier['isotonic']:.4f} -> {cal_name}")

    # ---------------- Metrics table ----------------
    table = {
        "rule (baseline 1)": metrics(yva, p_rule),
        "logistic regression (baseline 2)": metrics(yva, p_lr),
        "LightGBM raw": metrics(yva, p_raw),
        f"LightGBM calibrated ({cal_name})": metrics(yva, p_cal),
    }

    # ---------------- Expected value ----------------
    # s from TRAIN: average revenue shortfall of stalled rows, 1 - next revenue / R (clipped to [0, 1])
    R_tr = tr["revenue_mean_3m"].values
    short = np.clip(1 - tr["label_revenue_next"].values / np.where(R_tr > 0, R_tr, np.nan), 0, 1)
    s = float(np.nanmean(short[ytr == 1]))
    R = va["revenue_mean_3m"].values
    L = s * R
    B = RECOVERY * MARGIN * L - DISCOUNT * R * (1 - s)
    C = DISCOUNT * R
    # B and C are both proportional to R, so the threshold C/(B+C) is the same for every product.
    thr = float(C[0] / (B[0] + C[0])) if (B[0] + C[0]) > 0 else float("inf")
    print(f"\nEV parameters: s = {s:.3f} (train, {int((ytr == 1).sum()):,} stalled rows); m={MARGIN}, d={DISCOUNT}, r={RECOVERY}")
    print(f"  per £1 of monthly revenue: benefit if stalls B = £{B[0] / R[0]:.4f}, cost if not C = £{C[0] / R[0]:.4f}")
    print(f"  implied threshold: act if p > {thr:.3f} (same for every product)")

    def realised_value(act):
        # Value with the real outcome: +B if acted and it stalled, -C if acted and it did not.
        return float(np.sum(np.where(act, np.where(yva == 1, B, -C), 0.0)))

    policies = {
        "model (calibrated LightGBM)": p_cal > thr,
        "baseline 1 (rule)": p_rule > thr,
        "baseline 2 (logistic regression)": p_lr > thr,
        "discount nothing": np.zeros(len(yva), bool),
        "discount everything": np.ones(len(yva), bool),
    }
    ev_table = {k: {"products_discounted": int(a.sum()), "total_ev_gbp": realised_value(a)} for k, a in policies.items()}
    # Also: the best any threshold could do (oracle choice of threshold on validation) - diagnostic only
    thresholds = np.linspace(0, 1, 101)
    ev_curve_model = [realised_value(p_cal > t) for t in thresholds]
    ev_curve_lr = [realised_value(p_lr > t) for t in thresholds]

    # ---------------- Print comparison ----------------
    print("\n=== Validation comparison ===")
    print(f"  {'model':<36}{'PR-AUC':>8}{'ROC-AUC':>9}{'Brier':>8}")
    for k, v in table.items():
        print(f"  {k:<36}{v['pr_auc']:>8.4f}{v['roc_auc']:>9.4f}{v['brier']:>8.4f}")
    print(f"  (base rate = PR-AUC of a random model: {yva.mean():.4f})")
    print(f"\n  {'policy (act if p > ' + f'{thr:.3f})':<36}{'discounted':>11}{'total EV (£)':>14}")
    for k, v in ev_table.items():
        print(f"  {k:<36}{v['products_discounted']:>11,}{v['total_ev_gbp']:>14,.0f}")
    best_t = thresholds[int(np.argmax(ev_curve_model))]
    print(f"  (diagnostic: best threshold on the EV curve = {best_t:.2f}, EV £{max(ev_curve_model):,.0f})")

    # ---------------- Save artifacts ----------------
    bst.save_model(str(ART / "lgbm_model.txt"), num_iteration=bst.best_iteration)
    with open(ART / "calibrator.pkl", "wb") as f:
        pickle.dump({"method": cal_name, "calibrator": calibrator}, f)
    with open(ART / "logreg.pkl", "wb") as f:
        pickle.dump({"features": CORE, "pipeline": logreg}, f)
    best_params = {k: best[k] for k in ["learning_rate", "num_leaves", "min_data_in_leaf", "trees"]}
    config = {
        "features": FEATURES, "logreg_features": CORE, "best_params": best_params,
        "calibration": {"method": cal_name, "oof_brier": cal_brier},
        "rule": {"definition": "units_t < 0.5 * mean_3m", "p_if_fires": hit_rate, "p_otherwise": else_rate},
        "ev": {"s": s, "margin": MARGIN, "discount": DISCOUNT, "recovery": RECOVERY, "threshold": thr},
    }
    (ART / "model_config.json").write_text(json.dumps(config, indent=2))
    val_metrics = {
        "split": "validation", "rows": int(len(yva)), "stall_rate": float(yva.mean()),
        "metrics": table, "ev_by_policy": ev_table,
        "note": "Validation was also used for early stopping, the tuning grid and calibration, so these numbers are optimistic. The test set gives the unbiased estimate.",
    }
    (ART / "val_metrics.json").write_text(json.dumps(val_metrics, indent=2))

    # ---------------- Figures ----------------
    plt.rcParams.update({"font.family": "sans-serif", "font.size": 10})
    # PR curves
    fig, ax = plt.subplots(figsize=(6.4, 4.8))
    for p, lab, col, ls in [(p_cal, f"LightGBM calibrated (PR-AUC {table[f'LightGBM calibrated ({cal_name})']['pr_auc']:.3f})", PINK, "-"),
                            (p_lr, f"Logistic regression (PR-AUC {table['logistic regression (baseline 2)']['pr_auc']:.3f})", PLUM, "--")]:
        pr, rc, _ = precision_recall_curve(yva, p)
        ax.plot(rc, pr, color=col, linestyle=ls, linewidth=2, label=lab)
    ax.scatter([fire_va[yva == 1].mean()], [hit_rate], s=70, color=AMBER, marker="D", zorder=3,
               label=f"Rule (precision {hit_rate:.2f}, recall {fire_va[yva == 1].mean():.2f})")
    ax.axhline(yva.mean(), color=PLUM, linewidth=1, linestyle=":", label=f"Random (base rate {yva.mean():.2f})")
    style(ax, "Precision-recall on validation", "Recall", "Precision")
    ax.set_xlim(0, 1); ax.set_ylim(0, 1.02)
    ax.legend(frameon=False, labelcolor=PLUM, fontsize=9)
    fig.tight_layout(); fig.savefig(FIG / "pr_curves.png", dpi=150); plt.close(fig)

    # Calibration plot (10 equal-count bins)
    fig, ax = plt.subplots(figsize=(5.6, 5.2))
    ax.plot([0, 1], [0, 1], color=PLUM, linestyle=":", linewidth=1, label="Perfect")
    for p, lab, col, ls, mk in [(p_raw, "LightGBM raw", PINK_LIGHT, "--", "s"), (p_cal, f"LightGBM calibrated ({cal_name})", PINK, "-", "o"),
                                (p_lr, "Logistic regression", PLUM, "--", "^")]:
        bins = pd.qcut(p, 10, labels=False, duplicates="drop")
        g = pd.DataFrame({"p": p, "y": yva, "b": bins}).groupby("b").mean()
        ax.plot(g["p"], g["y"], color=col, linestyle=ls, marker=mk, markersize=6, linewidth=2, label=lab)
    style(ax, "Calibration on validation", "Predicted stall probability", "Observed stall rate")
    ax.set_xlim(0, 1); ax.set_ylim(0, 1)
    ax.legend(frameon=False, labelcolor=PLUM, fontsize=9)
    fig.tight_layout(); fig.savefig(FIG / "calibration.png", dpi=150); plt.close(fig)

    # EV vs threshold
    fig, ax = plt.subplots(figsize=(6.8, 4.6))
    ax.plot(thresholds, np.array(ev_curve_model) / 1000, color=PINK, linewidth=2, label="LightGBM calibrated")
    ax.plot(thresholds, np.array(ev_curve_lr) / 1000, color=PLUM, linewidth=2, linestyle="--", label="Logistic regression")
    ax.axhline(0, color=PLUM, linewidth=1)
    ax.axvline(min(thr, 1), color=AMBER, linewidth=1.5, linestyle=":", label=f"Implied threshold {thr:.2f}")
    style(ax, "Total EV on validation vs. decision threshold", "Discount if stall probability > threshold", "Total EV (£ thousand)")
    ax.set_xlim(0, 1)
    ax.legend(frameon=False, labelcolor=PLUM, fontsize=9)
    fig.tight_layout(); fig.savefig(FIG / "ev_vs_threshold.png", dpi=150); plt.close(fig)

    # Feature importance (gain)
    imp = pd.Series(bst.feature_importance("gain"), index=FEATURES).sort_values()
    imp = imp / imp.sum()
    fig, ax = plt.subplots(figsize=(6.4, 6.4))
    ax.barh(imp.index, imp.values, color=PINK, height=0.7)
    style(ax, "LightGBM feature importance (share of gain)", "Share of total gain", "")
    ax.grid(axis="y", visible=False)
    fig.tight_layout(); fig.savefig(FIG / "feature_importance.png", dpi=150); plt.close(fig)

    print("\nTop 5 features by gain:", ", ".join(f"{k} {v:.1%}" for k, v in imp.sort_values(ascending=False).head(5).items()))
    print(f"Saved artifacts/ (model, calibrator, logreg, config, val_metrics) and 4 figures in {FIG.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()
