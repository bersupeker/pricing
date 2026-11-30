// In-browser stall model. PLACEHOLDER: a tiny logistic model read from data/predict.json.
// It will be replaced by the exported LightGBM trees + calibration in a later step.
window.StallModel = {
  predict(model, features) {
    let z = model.intercept;
    model.features.forEach((f, i) => { z += model.coef[i] * (Number(features[f]) || 0); });
    const p = 1 / (1 + Math.exp(-z));
    const drivers = model.features
      .map((f, i) => ({ feature: f, contribution: model.coef[i] * (Number(features[f]) || 0) }))
      .sort((a, b) => Math.abs(b.contribution) - Math.abs(a.contribution));
    return { p, drivers };
  },

  // Expected value of discounting, per SPEC.md.
  // R = mean monthly revenue t-2..t, s = shortfall, m = margin, d = discount, r = recovery.
  expectedValue(p, R, { margin: m, discount: d, recovery: r, shortfall_s: s }) {
    const L = s * R;
    const B = r * m * L - d * R * (1 - s);
    const C = d * R;
    return { ev: p * B - (1 - p) * C, threshold: C / (B + C), B, C };
  },
};
