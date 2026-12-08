// In-browser stall model: evaluates the LightGBM dump in data/model.json, then the Platt calibrator.
// Works in the browser (window.StallModel) and in Node (require("./model.js")) for the parity test.
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.StallModel = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const K_ZERO_THRESHOLD = 1e-35; // LightGBM's kZeroThreshold

  const sigmoid = (x) => 1 / (1 + Math.exp(-x));
  const clip = (p, eps) => Math.min(Math.max(p, eps), 1 - eps);
  const logit = (p) => Math.log(p / (1 - p));

  // Numerical split, mirroring LightGBM's Tree::NumericalDecision:
  //  - NaN is treated as 0 unless missing_type is "NaN"
  //  - missing values (NaN for "NaN", zero for "Zero") follow default_left
  //  - otherwise go left if value <= threshold
  function goLeft(node, v) {
    if (node.decision_type !== "<=") throw new Error(`Unsupported split type ${node.decision_type}`);
    const mt = node.missing_type;
    let x = v;
    if (Number.isNaN(x) && mt !== "NaN") x = 0;
    if ((mt === "Zero" && Math.abs(x) <= K_ZERO_THRESHOLD) || (mt === "NaN" && Number.isNaN(x))) {
      return node.default_left;
    }
    return x <= node.threshold;
  }

  function treeOutput(node, row) {
    while (node.leaf_value === undefined) {
      node = goLeft(node, row[node.split_feature]) ? node.left_child : node.right_child;
    }
    return node.leaf_value;
  }

  // Normalise a row: array in feature order, or object {feature: value}; null/undefined -> NaN.
  function toArray(model, row) {
    const arr = Array.isArray(row) ? row : model.feature_order.map((f) => row[f]);
    return arr.map((v) => (v === null || v === undefined ? NaN : Number(v)));
  }

  // Raw LightGBM score (log-odds) = sum of all tree outputs.
  function rawScore(model, row) {
    const x = toArray(model, row);
    let s = 0;
    for (const t of model.lightgbm.tree_info) s += treeOutput(t.tree_structure, x);
    return s;
  }

  // Calibrated stall probability: p = sigmoid(a * logit(clip(sigmoid(raw))) + b)
  function probability(model, row) {
    const raw = rawScore(model, row);
    const c = model.calibration;
    return sigmoid(c.a * logit(clip(sigmoid(raw), c.clip)) + c.b);
  }

  // "What moves this prediction": for each feature, reset it to the segment median and see how p changes.
  // effect = p(current) - p(feature at median): positive = the current value pushes stall risk UP.
  function whatMoves(model, row, medians) {
    const x = toArray(model, row);
    const p = probability(model, x);
    const out = model.feature_order.map((f, i) => {
      const med = medians[f];
      const m = med === null || med === undefined ? NaN : Number(med);
      const same = Number.isNaN(m) ? Number.isNaN(x[i]) : x[i] === m;
      const pReset = same ? p : probability(model, x.map((v, j) => (j === i ? m : v)));
      return { feature: f, value: x[i], median: m, p_reset: pReset, effect: p - pReset };
    });
    out.sort((a, b) => Math.abs(b.effect) - Math.abs(a.effect));
    return { p, moves: out };
  }

  // Expected value of discounting, per SPEC.md.
  // R = mean monthly revenue t-2..t, s = shortfall, m = margin, d = discount, r = recovery.
  function expectedValue(p, R, { margin: m, discount: d, recovery: r, shortfall_s: s }) {
    const L = s * R;
    const B = r * m * L - d * R * (1 - s);
    const C = d * R;
    return { ev: p * B - (1 - p) * C, threshold: B + C > 0 ? C / (B + C) : null, B, C };
  }

  // Legacy entry point used by the placeholder Predict page (data/predict.json) until Prompt 8.
  function predict(model, features) {
    if (model.lightgbm) return { p: probability(model, features), drivers: [] };
    let z = model.intercept;
    model.features.forEach((f, i) => { z += model.coef[i] * (Number(features[f]) || 0); });
    const p = sigmoid(z);
    const drivers = model.features
      .map((f, i) => ({ feature: f, contribution: model.coef[i] * (Number(features[f]) || 0) }))
      .sort((a, b) => Math.abs(b.contribution) - Math.abs(a.contribution));
    return { p, drivers };
  }

  return { rawScore, probability, whatMoves, expectedValue, predict };
});
