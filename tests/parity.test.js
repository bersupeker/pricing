// Parity test: site/model.js must reproduce the Python (LightGBM + Platt) probabilities.
//
// Node:    node tests/parity.test.js          (exit code 1 on failure)
// Browser: open tests/parity.html via a local server from the repo root (same checks, result on the page)
//
// Checks
//  1. 200 live rows + 20 synthetic edge cases (NaN / 0 / ±1e9): |p_js - p_python| < 1e-6 and raw score too.
//  2. The 2,701 products published in site/data/products.json: model.js on the (6-significant-digit)
//     features shown on the site reproduces the p_stall shown on the site (< 1e-6), so the
//     dashboard's live recalculation agrees with the precomputed numbers.
//  3. whatMoves() returns one entry per feature, and its p equals probability().
(function () {
  const TOL = 1e-6;
  const isNode = typeof module === "object" && typeof require === "function";

  function run(M, model, parity, products) {
    const report = [];
    let ok = true;
    const check = (name, cond, detail) => { report.push(`${cond ? "PASS" : "FAIL"} ${name}${detail ? ": " + detail : ""}`); ok = ok && cond; };

    // 1. Parity rows
    let maxP = 0, maxRaw = 0, worst = null;
    const byKind = {};
    for (const r of parity.rows) {
      const raw = M.rawScore(model, r.features);
      const p = M.probability(model, r.features);
      const dp = Math.abs(p - r.p_python), dr = Math.abs(raw - r.raw_python);
      byKind[r.kind] = Math.max(byKind[r.kind] || 0, dp);
      if (dp > maxP) { maxP = dp; worst = r; }
      maxRaw = Math.max(maxRaw, dr);
    }
    check(`probability parity on ${parity.rows.length} rows (${parity.n_live} live + ${parity.n_synthetic} synthetic, ${parity.nan_feature_values} missing values)`,
      maxP < TOL, `max |p_js - p_python| = ${maxP.toExponential(2)} (live ${(byKind.live || 0).toExponential(2)}, synthetic ${(byKind.synthetic || 0).toExponential(2)})`);
    check("raw score parity", maxRaw < TOL, `max |raw_js - raw_python| = ${maxRaw.toExponential(2)}`);
    if (worst && maxP >= TOL) report.push(`   worst row: ${worst.stock_code} (${worst.kind}) python ${worst.p_python} js ${M.probability(model, worst.features)}`);

    // 2. Published products
    let maxSite = 0, nOver = 0, worstSite = null;
    for (const pr of products.products) {
      const d = Math.abs(M.probability(model, pr.features) - pr.p_stall);
      if (d > maxSite) { maxSite = d; worstSite = pr; }
      if (d >= TOL) nOver++;
    }
    check(`site products (${products.products.length}) reproduce p_stall from published features`, maxSite < TOL,
      `max diff ${maxSite.toExponential(2)}, ${nOver} products ≥ ${TOL}` + (worstSite && maxSite >= TOL ? ` (worst ${worstSite.stock_code}: site ${worstSite.p_stall})` : ""));

    // 3. whatMoves
    const pr0 = products.products[0];
    const wm = M.whatMoves(model, pr0.features, products.segment_medians[pr0.segment]);
    check("whatMoves returns one entry per feature and p matches probability()",
      wm.moves.length === model.feature_order.length && Math.abs(wm.p - M.probability(model, pr0.features)) < 1e-15,
      `${pr0.stock_code}: p = ${wm.p.toFixed(4)}; top moves ${wm.moves.slice(0, 3).map((m) => `${m.feature} ${m.effect >= 0 ? "+" : ""}${m.effect.toFixed(3)}`).join(", ")}`);
    return { ok, report };
  }

  if (isNode) {
    const fs = require("fs"), path = require("path");
    const root = path.join(__dirname, "..");
    const read = (p) => JSON.parse(fs.readFileSync(path.join(root, p), "utf8"));
    const M = require(path.join(root, "site", "model.js"));
    const { ok, report } = run(M, read("site/data/model.json"), read("tests/parity_rows.json"), read("site/data/products.json"));
    console.log(report.join("\n"));
    console.log(ok ? "\nALL PARITY CHECKS PASSED" : "\nPARITY TEST FAILED");
    process.exit(ok ? 0 : 1);
  } else {
    window.runParity = async function () {
      const get = (p) => fetch(p).then((r) => r.json());
      const [model, parity, products] = await Promise.all([get("../site/data/model.json"), get("parity_rows.json"), get("../site/data/products.json")]);
      return run(window.StallModel, model, parity, products);
    };
  }
})();
