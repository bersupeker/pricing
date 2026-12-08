// BP Pricing dashboard: hash-routed static site. All data comes from data/*.json; the model runs in model.js.
(() => {
  const app = document.getElementById("app");
  const nav = document.querySelector(".nav");
  const toggle = document.querySelector(".nav-toggle");
  const cache = {};
  let charts = [];
  let refreshMoney = null;   // set by a page that can re-render its numbers in place (keeps filters/sliders)

  // ---------- Money units ----------
  // Display-only rescaling to today's pounds (UK CPI, data/money.json). The model, its inputs, the threshold and
  // the plan always stay in 2011 £: only the formatters below and the what-if price box use the factor.
  const MONEY = { today: false, factor: 1, label: "", info: null };
  const toDisplay = (v) => (MONEY.today ? v * MONEY.factor : v);   // 2011 £ → shown £
  const toModel = (v) => (MONEY.today ? v / MONEY.factor : v);     // shown £ → 2011 £ (model input)
  const unitTag = () => (MONEY.today ? ` (${MONEY.label})` : "");
  const gbpRaw = (v) => (v < 0 ? "−£" : "£") + Math.abs(Math.round(v)).toLocaleString("en-GB");

  // ---------- Formatting ----------
  const fmtGBP = (v) => (v == null || Number.isNaN(v) ? "–" : gbpRaw(toDisplay(v)) + unitTag());
  const fmtPrice = (v) => (v == null || Number.isNaN(v) ? "–" : "£" + toDisplay(v).toFixed(2) + unitTag());
  // Money written inside text from the data (e.g. price-band names "Q1 (≤ £0.85)")
  const convText = (t) => (MONEY.today && /£\d/.test(t) ? t.replace(/£(\d+(?:\.\d+)?)/g, (_, n) => "£" + toDisplay(+n).toFixed(2)) + unitTag() : t);
  const fmtSigned = (v) => (v == null ? "–" : (v > 0 ? "+" : "") + fmtGBP(v));
  const fmtPct = (v, dp = 1) => (v == null || Number.isNaN(v) ? "–" : (v * 100).toFixed(dp) + "%");
  const fmtPts = (v) => (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v * 100).toFixed(1) + " pts";
  const fmtNum = (v, dp = 3) => (v == null || Number.isNaN(v) ? "–" : Number(v).toFixed(dp));
  const fmtInt = (v) => (v == null ? "–" : Math.round(v).toLocaleString("en-GB"));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const $ = (id) => document.getElementById(id);

  async function load(name) {
    if (!cache[name]) {
      const res = await fetch(`data/${name}.json`, { cache: "no-cache" });
      if (!res.ok) throw new Error(`Could not load data/${name}.json (${res.status})`);
      cache[name] = await res.json();
    }
    return cache[name];
  }
  function clearCharts() { charts.forEach((c) => c.destroy()); charts = []; }

  // Colours come from the CSS variables in style.css, so the palette lives in one place.
  const cssVar = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const C = {
    pink: cssVar("--chart-1"), pink2: cssVar("--chart-2"), pink3: cssVar("--chart-3"), pink4: cssVar("--chart-4"),
    contrast: cssVar("--chart-contrast"), grid: cssVar("--chart-grid"),
  };
  Chart.defaults.color = C.contrast;
  Chart.defaults.borderColor = C.grid;
  Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
  Chart.defaults.font.weight = 600;

  // ---------- Actions ----------
  const ACTION_LABEL = { discount: "Discount", "review: bundle or clear": "Review: bundle or clear", hold: "Hold" };
  const statusClass = (a) => (a.startsWith("discount") ? "status-discount" : a.startsWith("review") ? "status-review" : "status-hold");
  const statusPill = (a) => `<span class="pill status ${statusClass(a)}">${esc(ACTION_LABEL[a] || a)}</span>`;
  // Same rule as src/05_evaluate_export.py
  const decide = (p, ev, atRisk) => (ev > 0 ? "discount" : p >= atRisk ? "review: bundle or clear" : "hold");

  // Plain-English feature names (model order in products.json/feature_order)
  const FEAT = {
    units_t: "Units sold this month", units_lag1: "Units last month", units_lag2: "Units 2 months ago",
    mean_3m: "Avg units, last 3 months", mean_6m: "Avg units, last 6 months", trend: "Trend (this month ÷ 3-month avg)",
    cv_6m: "Demand volatility (6 months)", months_with_sales_6m: "Months with sales (of 6)", age_months: "Product age (months)",
    seasonal_ratio_ly: "Same month last year vs its 3-month avg", log_revenue_3m: "Revenue, last 3 months",
    invoices_t: "Orders this month", customers_3m: "Customers (3 months)", countries_3m: "Countries (3 months)",
    uk_share_3m: "UK share of units", bulk_share_3m: "Bulk-order share of units", cancel_rate_3m: "Cancellation rate",
    price_median_t: "Median price this month", price_change_vs_prev3: "Price change vs previous 3 months",
    price_cv_3m: "Price variation (3 months)", price_vs_12m_median: "Price vs 12-month median",
    next_month_of_year: "Month being predicted", next_is_q4: "Predicting Oct–Dec", christmas_item: "Christmas item",
  };
  const MONTHS = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  function fmtFeat(f, v) {
    if (v == null || Number.isNaN(v)) return "missing";
    if (f === "log_revenue_3m") return fmtGBP(Math.expm1(v));
    if (f === "next_month_of_year") return MONTHS[v] || v;
    if (f === "next_is_q4" || f === "christmas_item") return v ? "yes" : "no";
    if (f === "price_median_t") return fmtPrice(v);
    if (/share|rate|price_change|price_vs/.test(f)) return (f.startsWith("price_") && v > 0 ? "+" : "") + (v * 100).toFixed(0) + "%";
    if (/^units|^mean|invoices|customers|countries|months_with|age/.test(f)) return Number.isInteger(v) ? fmtInt(v) : v.toFixed(1);
    return v.toFixed(2);
  }

  // Lines chart with the chosen k highlighted
  function kChart(canvas, ks, values, chosenK, yTitle, fmt) {
    const pts = ks.map((k) => (k === chosenK ? 8 : 4));
    charts.push(new Chart(canvas, {
      type: "line",
      data: { labels: ks, datasets: [{
        label: yTitle, data: values, borderColor: C.pink, borderWidth: 2, tension: 0.2,
        pointRadius: pts, pointHoverRadius: pts.map((r) => r + 2),
        pointBackgroundColor: ks.map((k) => (k === chosenK ? C.contrast : C.pink)), pointBorderColor: "#fff", pointBorderWidth: 2,
      }] },
      options: {
        responsive: true, maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
        plugins: { legend: { display: false }, tooltip: { callbacks: {
          title: (it) => `k = ${it[0].label}${+it[0].label === chosenK ? " (chosen)" : ""}`, label: (it) => `${yTitle}: ${fmt(it.raw)}` } } },
        scales: { x: { title: { display: true, text: "k (number of segments)" } }, y: { title: { display: true, text: yTitle } } },
      },
    }));
  }

  // ---------- Pages ----------
  const pages = {
    // 1. Overview ------------------------------------------------------------
    async overview() {
      const [o, P] = await Promise.all([load("overview"), load("products")]);
      const atRisk = P.at_risk_p, s = P.assumptions.shortfall_s;
      const segs = [...new Set(P.products.map((p) => p.segment))].sort((a, b) => o.segments.indexOf(a) - o.segments.indexOf(b));
      app.innerHTML = `
        <h1>Overview</h1>
        <p class="lede">${esc(o.decision)}</p>
        <p class="data-line">Data: real transactions of a UK online gift retailer, Dec 2009 – Dec 2011 (UCI Online Retail II). Results are a back-test, as if the decision were made in late 2011.</p>
        <p class="muted">Data up to ${esc(o.scoring_month)} → plan for <strong>${esc(o.target_month)}</strong> (December 2011).
          December follows the Christmas wholesale peak, so many products are expected to stall.</p>
        <div class="filters" role="group" aria-label="Filters">
          <label>Segment <select id="f-seg"><option value="">All segments</option>${segs.map((x) => `<option>${esc(x)}</option>`).join("")}</select></label>
          <label class="inline"><input type="checkbox" id="f-xmas"> Christmas items only</label>
        </div>
        <div class="grid kpis" id="kpis"></div>
        <h2>The plan</h2>
        <div class="grid plan" id="plan"></div>
        <h2>By segment</h2>
        <div class="table-wrap"><table id="seg-table"></table></div>
        <p class="muted small" style="margin-top:.8rem">At risk = stall probability ≥ ${fmtPct(atRisk, 0)}. Revenue at risk = expected lost revenue in ${esc(o.target_month)}
          (Σ p × s × R, s = ${fmtPct(s, 0)}). Total EV = expected value of the discounts in the plan; discounting nothing is £0.
          Assumptions: margin ${fmtPct(P.assumptions.margin, 0)}, discount ${fmtPct(P.assumptions.discount, 0)}, recovery ${fmtPct(P.assumptions.recovery, 0)} (change them on Predict &amp; what-if).</p>`;

      const summarise = (rows) => {
        const disc = rows.filter((p) => p.action === "discount");
        return {
          n: rows.length, atRisk: rows.filter((p) => p.p_stall >= atRisk).length,
          revAtRisk: rows.reduce((t, p) => t + p.p_stall * s * p.revenue_mean_3m_gbp, 0),
          ev: disc.reduce((t, p) => t + p.ev_gbp, 0), evAll: rows.reduce((t, p) => t + p.ev_gbp, 0),
          disc: disc.length, review: rows.filter((p) => p.action.startsWith("review")).length,
          hold: rows.filter((p) => p.action === "hold").length,
        };
      };
      const render = () => {
        const seg = $("f-seg").value, xmas = $("f-xmas").checked;
        const rows = P.products.filter((p) => (!seg || p.segment === seg) && (!xmas || p.christmas));
        const k = summarise(rows);
        // In the big KPI numbers the "(2026 £)" tag goes on its own small line
        const big = (v) => v.replace(/ \((\d{4} £)\)$/, '<span class="unit">in $1</span>');
        const tile = (label, value, sub) => `<div class="card kpi"><div class="label">${label}</div><div class="value">${big(value)}</div><div class="sub">${sub}</div></div>`;
        $("kpis").innerHTML = !k.n ? `<p class="muted">No products match these filters.</p>` : [
          tile("Products scored", fmtInt(k.n), "≥ 10 units in the last 3 months"),
          tile("At risk of stalling", fmtPct(k.atRisk / k.n), `${fmtInt(k.atRisk)} products`),
          tile("Revenue at risk", fmtGBP(k.revAtRisk), `expected loss in ${esc(o.target_month)}`),
          tile("Total EV of the plan", fmtGBP(k.ev), `${fmtInt(k.disc)} products discounted`),
          tile("EV vs discount-nothing", fmtSigned(k.ev), `discounting everything: <span class="nowrap">${fmtGBP(k.evAll)}</span>`),
        ].join("");
        const planTile = (a, n, txt) => `<div class="card plan-tile">${statusPill(a)}<div class="value">${fmtInt(n)}</div><div class="sub">${txt}</div></div>`;
        $("plan").innerHTML = [
          planTile("discount", k.disc, "Expected value of a discount is positive"),
          planTile("review: bundle or clear", k.review, "Likely to stall, but a discount doesn't pay: bundle or clear"),
          planTile("hold", k.hold, "Low risk: leave the price alone"),
        ].join("");
        const bySeg = segs.filter((x) => !seg || x === seg).map((x) => ({ x, ...summarise(rows.filter((p) => p.segment === x)) })).filter((r) => r.n);
        $("seg-table").innerHTML = `<thead><tr><th>Segment</th><th class="num">Products</th><th class="num">At risk</th><th class="num">Discount</th><th class="num">Review</th><th class="num">Hold</th><th class="num">EV of plan</th></tr></thead><tbody>` +
          bySeg.map((r) => `<tr><td>${esc(r.x)}</td><td class="num">${fmtInt(r.n)}</td><td class="num">${fmtPct(r.atRisk / r.n, 0)}</td><td class="num">${fmtInt(r.disc)}</td><td class="num">${fmtInt(r.review)}</td><td class="num">${fmtInt(r.hold)}</td><td class="num">${fmtGBP(r.ev)}</td></tr>`).join("") + "</tbody>";
      };
      ["f-seg", "f-xmas"].forEach((id) => $(id).addEventListener("input", render));
      refreshMoney = render;
      render();
    },

    // 2. Segments ------------------------------------------------------------
    async segments() {
      const d = await load("segments");
      const m = (s) => s.medians;
      const cards = d.segments.map((s) => `
        <div class="card seg-card">
          <h3>${esc(s.name)}</h3>
          <div class="seg-stats">
            <div><span class="value">${fmtInt(s.size)}</span><span class="sub">products</span></div>
            <div><span class="value">${fmtPct(s.revenue_share, 0)}</span><span class="sub">of revenue</span></div>
          </div>
          <p class="small muted">Typical product: ${fmtInt(m(s).velocity)} units/month · ${fmtPrice(m(s).median_price)} · ${fmtPct(m(s).bulk_share, 0)} bulk orders · ${fmtPct(m(s).q4_share, 0)} sold Oct–Dec</p>
          <p class="action"><strong>Recommended action:</strong> ${esc(s.action)}</p>
        </div>`).join("");
      app.innerHTML = `
        <h1>Segments</h1>
        <p class="muted">K-means on ${fmtInt(d.products)} products, using sales from ${esc(d.window[0])} to ${esc(d.window[1])}
          (${esc(d.inclusion)}). k = ${d.chosen_k} segments, silhouette ${fmtNum(d.silhouette_chosen, 3)}.
          Products launched later have no segment yet; they are still scored by the model.</p>
        <div class="grid cards">${cards}</div>
        <h2>Choosing k</h2>
        <p class="muted">Neither chart gives a clear answer: inertia falls steadily with no sharp elbow, and the silhouette is highest at k = 2–4 and low (≈ 0.2) everywhere,
          so the products form overlapping groups, not crisp clusters. k = ${d.chosen_k} (dark point) was chosen for business use: it is the smallest k that keeps
          Christmas seasonals and bulk-order lines as separate segments, which need different actions.</p>
        <div class="grid two">
          <div class="card"><h3>Elbow (inertia, lower = tighter)</h3><div class="chart-box"><canvas id="c-elbow" aria-label="Elbow chart"></canvas></div></div>
          <div class="card"><h3>Silhouette (higher = better separated)</h3><div class="chart-box"><canvas id="c-sil" aria-label="Silhouette chart"></canvas></div></div>
        </div>
        <details class="table-view"><summary>Show as table</summary><div class="table-wrap"><table>
          <thead><tr><th class="num">k</th><th class="num">Inertia</th><th class="num">Silhouette</th></tr></thead><tbody>
          ${d.elbow.k.map((k, i) => `<tr><td class="num">${k}${k === d.chosen_k ? " (chosen)" : ""}</td><td class="num">${fmtInt(d.elbow.inertia[i])}</td><td class="num">${fmtNum(d.silhouette.score[i], 3)}</td></tr>`).join("")}
        </tbody></table></div></details>`;
      kChart($("c-elbow"), d.elbow.k, d.elbow.inertia, d.chosen_k, "Inertia", fmtInt);
      kChart($("c-sil"), d.silhouette.k, d.silhouette.score, d.chosen_k, "Silhouette", (v) => fmtNum(v, 3));
    },

    // 3. Predict & what-if -----------------------------------------------------
    async predict() {
      const [P, model] = await Promise.all([load("products"), load("model")]);
      const F = P.feature_order, idx = Object.fromEntries(F.map((f, i) => [f, i]));
      const A0 = P.assumptions;
      const label = (p) => `${p.stock_code} — ${p.description}`;
      const byLabel = new Map(P.products.map((p) => [label(p).toLowerCase(), p]));
      const byCode = new Map(P.products.map((p) => [p.stock_code.toLowerCase(), p]));
      const wanted = new URLSearchParams(location.hash.split("?")[1] || "").get("code");
      let prod = (wanted && byCode.get(wanted.toLowerCase())) || P.products[0];

      app.innerHTML = `
        <h1>Predict &amp; what-if</h1>
        <p class="muted">Pick a product to see its stall risk for ${esc(P.target_month)}, then move the sliders. The model (${model.num_trees} LightGBM trees + calibration) runs in your browser.</p>
        <div class="filters">
          <label class="grow">Product (search by code or name)
            <input type="text" id="p-search" list="p-list" autocomplete="off" placeholder="e.g. 85123A or heart">
          </label>
          <datalist id="p-list">${P.products.map((p) => `<option value="${esc(label(p))}">`).join("")}</datalist>
        </div>
        <div id="p-head"></div>
        <div class="grid two">
          <div class="card">
            <h3>What if…</h3>
            <div class="sliders">
              <label>Price change this month <output id="o-price"></output><input type="range" id="s-price" min="-30" max="30" step="1"></label>
              <label class="price-box"><span id="o-price-unit"></span><input type="number" id="p-price" min="0.01" step="0.01" inputmode="decimal"></label>
              <label>Units sold this month <output id="o-units"></output><input type="range" id="s-units" min="0" step="1"></label>
              <label>Discount d <output id="o-d"></output><input type="range" id="s-d" min="0" max="50" step="1"></label>
              <label>Margin m <output id="o-m"></output><input type="range" id="s-m" min="5" max="80" step="1"></label>
              <label>Recovery r (share of lost revenue a discount wins back) <output id="o-r"></output><input type="range" id="s-r" min="0" max="100" step="5"></label>
            </div>
            <button class="secondary" id="p-reset">Reset to actual</button>
            <p class="small muted" style="margin-top:.8rem">Price and units change the model inputs that depend on them (averages, trend, volatility, price ratios); other inputs stay at their actual values.
              The price effect is what the model learned from past data, not a tested price elasticity: wholesale tier pricing means a price change in the data often reflects a different customer mix.</p>
          </div>
          <div class="card" id="p-out" aria-live="polite"></div>
        </div>
        <div class="grid two" style="margin-top:1rem">
          <div><h2 class="tight">Top drivers (actual values)</h2><div class="table-wrap"><table id="p-drivers" class="wrap-first"></table></div>
            <p class="small muted">SHAP contributions from the model for the product's real data. ↑ pushes towards a stall, ↓ away from it.</p></div>
          <div><h2 class="tight">What moves this prediction</h2><div class="table-wrap"><table id="p-moves" class="wrap-first"></table></div>
            <p class="small muted" id="p-moves-note"></p></div>
        </div>`;

      const sl = (id) => $(id);
      // priceX = price change in month t as a fraction; always defined in 2011 £ (the model's unit)
      let priceX = 0;
      const price0 = () => prod.features[idx.price_median_t];
      const syncPriceBox = () => {
        $("o-price-unit").textContent = `…or type the price this month (in ${MONEY.today ? MONEY.label : "2011 £"})`;
        $("p-price").disabled = price0() == null;
        $("p-price").value = price0() == null ? "" : toDisplay(price0() * (1 + priceX)).toFixed(2);
      };
      const setDefaults = () => {
        const u = prod.features[idx.units_t];
        priceX = 0;
        sl("s-price").value = 0; sl("s-price").disabled = price0() == null;
        sl("s-units").max = Math.max(10, Math.ceil(3 * Math.max(u, prod.baseline_units)));
        sl("s-units").value = u;
        sl("s-d").value = Math.round(A0.discount * 100); sl("s-m").value = Math.round(A0.margin * 100); sl("s-r").value = Math.round(A0.recovery * 100);
        syncPriceBox();
      };

      // Rebuild the model inputs for a price change x and units u in month t (definitions from src/02_panel.py).
      const whatIfRow = (x, u) => {
        const f = prod.features.slice();
        const g = (k) => f[idx[k]];
        const set = (k, v) => { f[idx[k]] = v; };
        const u0 = g("units_t");
        if (u !== u0) {
          const mean6 = g("mean_6m"), cv6 = g("cv_6m");
          const sum6 = 6 * mean6, sumsq6 = 6 * ((cv6 == null ? 0 : cv6 * mean6) ** 2 + mean6 ** 2);
          const nsum6 = sum6 - u0 + u, nsumsq6 = sumsq6 - u0 * u0 + u * u;
          const nmean6 = nsum6 / 6, nvar6 = Math.max(nsumsq6 / 6 - nmean6 ** 2, 0);
          const nmean3 = (u + g("units_lag1") + g("units_lag2")) / 3;
          set("units_t", u); set("mean_3m", nmean3); set("mean_6m", nmean6);
          set("cv_6m", nmean6 > 0 ? Math.sqrt(nvar6) / nmean6 : null);
          set("trend", nmean3 > 0 ? u / nmean3 : null);
          set("months_with_sales_6m", g("months_with_sales_6m") + (u > 0 ? 1 : 0) - (u0 > 0 ? 1 : 0));
          if (u === 0) ["price_median_t", "price_change_vs_prev3", "price_cv_3m", "price_vs_12m_median"].forEach((k) => set(k, null));
          if (u === 0) set("invoices_t", 0);
        }
        if (x !== 0 && g("price_median_t") != null) {
          set("price_median_t", g("price_median_t") * (1 + x));
          ["price_change_vs_prev3", "price_vs_12m_median"].forEach((k) => { if (g(k) != null) set(k, (1 + g(k)) * (1 + x) - 1); });
        }
        return f;
      };

      const update = () => {
        const x = priceX, u = +sl("s-units").value;
        const A = { ...A0, discount: +sl("s-d").value / 100, margin: +sl("s-m").value / 100, recovery: +sl("s-r").value / 100 };
        $("o-price").textContent = (x > 0 ? "+" : "") + (Math.abs(x) < 0.1 ? (x * 100).toFixed(1).replace(/\.0$/, "") : Math.round(x * 100)) + "%" + (sl("s-price").disabled ? " (no sales this month)" : "");
        $("o-units").textContent = fmtInt(u) + (u === prod.features[idx.units_t] ? " (actual)" : "");
        $("o-d").textContent = fmtPct(A.discount, 0); $("o-m").textContent = fmtPct(A.margin, 0); $("o-r").textContent = fmtPct(A.recovery, 0);

        const row = whatIfRow(x, u);
        const R = prod.revenue_mean_3m_gbp;
        const p = StallModel.probability(model, row);
        const { ev, B, C, threshold } = StallModel.expectedValue(p, R, A);
        const act = decide(p, ev, P.at_risk_p);
        // Whole plan at these assumptions (each product's actual p; the price/units sliders only affect the product shown)
        const planAt = (as) => P.products.reduce((t, q) => {
          const e = StallModel.expectedValue(q.p_stall, q.revenue_mean_3m_gbp, as).ev;
          return e > 0 ? { n: t.n + 1, ev: t.ev + e } : t;
        }, { n: 0, ev: 0 });
        const plan = planAt(A), plan0 = planAt(A0);
        const planDefault = A.discount === A0.discount && A.margin === A0.margin && A.recovery === A0.recovery;
        const changed = x !== 0 || u !== prod.features[idx.units_t];
        $("p-out").innerHTML = `
          <h3>Stall probability in ${esc(P.target_month)}</h3>
          <div class="big-prob">${fmtPct(p)}</div>
          <p class="muted small">${changed ? `Actual: ${fmtPct(prod.p_stall)} (${fmtPts(p - prod.p_stall)})` : "Chance that sales fall below half of the 3-month average."}</p>
          <p>Expected value of a ${fmtPct(A.discount, 0)} discount: <strong class="${ev > 0 ? "pos" : "neg"}">${fmtGBP(ev)}</strong></p>
          <p class="muted small">Discount if p &gt; <strong>${threshold == null || threshold >= 1 ? "– (a discount never pays at these settings)" : fmtPct(threshold)}</strong>.
            If it stalls, discounting gains ${fmtGBP(B)}; if not, it costs ${fmtGBP(C)} (R = ${fmtGBP(R)} revenue/month).</p>
          <p>${statusPill(act)}</p>
          <p class="small plan-line">Across all ${fmtInt(P.products.length)} products at these settings: <strong>${fmtInt(plan.n)}</strong> worth discounting, plan EV <strong>${fmtGBP(plan.ev)}</strong>${planDefault ? "" : ` (default settings: ${fmtInt(plan0.n)}, ${fmtGBP(plan0.ev)})`}.</p>`;

        const med = P.segment_medians[prod.segment];
        const wm = StallModel.whatMoves(model, row, med);
        $("p-moves").innerHTML = `<thead><tr><th>Input</th><th class="num">This product</th><th class="num">Segment median</th><th class="num">Effect on p</th></tr></thead><tbody>` +
          wm.moves.slice(0, 6).map((r) => `<tr><td>${esc(FEAT[r.feature] || r.feature)}</td><td class="num">${esc(fmtFeat(r.feature, r.value))}</td><td class="num">${esc(fmtFeat(r.feature, r.median))}</td>
            <td class="num ${r.effect > 0 ? "pos" : "neg"}">${r.effect > 0 ? "↑ " : r.effect < 0 ? "↓ " : ""}${fmtPts(r.effect)}</td></tr>`).join("") + "</tbody>";
        $("p-moves-note").textContent = `How much each input changes p compared with a typical product in "${prod.segment}" (that input reset to the segment median, everything else kept). Updates with the sliders.`;
      };

      const renderHead = () => {
        $("p-head").innerHTML = `<div class="prod-head"><h2 class="tight">${esc(prod.description)}</h2>
          <span class="pill">${esc(prod.stock_code)}</span> <span class="pill">${esc(prod.segment)}</span>${prod.christmas ? ' <span class="pill">Christmas item</span>' : ""}
          <span class="muted small">· ${fmtGBP(prod.revenue_mean_3m_gbp)}/month revenue · price ${fmtPrice(price0())} · ${fmtInt(prod.baseline_units)} units/month (3-month avg)</span></div>`;
        $("p-drivers").innerHTML = `<thead><tr><th>Input</th><th class="num">Value</th><th class="num">Push</th></tr></thead><tbody>` +
          prod.drivers.map((dr) => `<tr><td>${esc(FEAT[dr.feature] || dr.feature)}</td><td class="num">${esc(fmtFeat(dr.feature, dr.value))}</td>
            <td class="num ${dr.contribution > 0 ? "pos" : "neg"}">${dr.contribution > 0 ? "↑ stall" : "↓ stall"} (${dr.contribution > 0 ? "+" : "−"}${Math.abs(dr.contribution).toFixed(2)})</td></tr>`).join("") + "</tbody>";
      };
      const show = () => { renderHead(); setDefaults(); update(); };

      $("p-search").addEventListener("change", (e) => {
        const v = e.target.value.trim().toLowerCase();
        const hit = byLabel.get(v) || byCode.get(v) || P.products.find((p) => label(p).toLowerCase().includes(v));
        if (hit) { prod = hit; e.target.value = label(prod); history.replaceState(null, "", `#/predict?code=${encodeURIComponent(prod.stock_code)}`); show(); }
      });
      app.querySelectorAll("input[type=range]").forEach((el) => el.addEventListener("input", update));
      sl("s-price").addEventListener("input", () => { priceX = +sl("s-price").value / 100; syncPriceBox(); update(); });
      $("p-price").addEventListener("input", () => {
        const v = +$("p-price").value;
        if (!(v > 0) || price0() == null) return;
        const x = toModel(v) / price0() - 1;              // typed price (shown units) → 2011 £ → change vs actual
        priceX = Math.abs(x) < 1e-9 ? 0 : x;
        sl("s-price").value = Math.max(-30, Math.min(30, Math.round(priceX * 100)));
        update();
      });
      refreshMoney = () => { renderHead(); syncPriceBox(); update(); };
      $("p-reset").addEventListener("click", () => { setDefaults(); update(); });
      $("p-search").value = label(prod);
      show();
    },

    // 4. Action list ------------------------------------------------------------
    async actions() {
      const P = await load("products");
      const rows = P.products.slice().sort((a, b) => b.ev_gbp - a.ev_gbp).map((p, i) => ({ ...p, rank: i + 1 }));
      const segs = [...new Set(rows.map((r) => r.segment))].sort();
      const cols = [
        { k: "rank", h: "Rank", num: true, f: fmtInt },
        { k: "stock_code", h: "StockCode" },
        { k: "description", h: "Description" },
        { k: "action", h: "Action" },
        { k: "p_stall", h: "P(stall)", num: true, f: (v) => fmtPct(v) },
        { k: "ev_gbp", h: "EV of discount", num: true, f: fmtGBP },
        { k: "revenue_mean_3m_gbp", h: "Revenue/month", num: true, f: fmtGBP },
        { k: "segment", h: "Segment" },
        { k: "christmas", h: "Christmas", f: (v) => (v ? "yes" : "") },
      ];
      let sortKey = "rank", sortDir = 1;

      app.innerHTML = `
        <h1>Action list</h1>
        <p class="muted">Every scored product for ${esc(P.target_month)}, ranked by the expected value of a ${fmtPct(P.assumptions.discount, 0)} discount. Click a column to sort; click a product to open it in Predict &amp; what-if.</p>
        <div class="filters">
          <label>Segment <select id="a-seg"><option value="">All</option>${segs.map((s) => `<option>${esc(s)}</option>`).join("")}</select></label>
          <label>Action <select id="a-act"><option value="">All</option>${Object.entries(ACTION_LABEL).map(([v, t]) => `<option value="${esc(v)}">${esc(t)}</option>`).join("")}</select></label>
          <label class="inline"><input type="checkbox" id="a-xmas"> Christmas items only</label>
          <label class="grow">Search <input type="text" id="a-q" placeholder="Code or description"></label>
          <div class="csv-group">
            <button class="primary" id="a-csv">Download CSV</button>
            <label class="small-label">CSV format <select id="a-fmt">
              <option value="comma">Standard (comma, 1.5)</option>
              <option value="semicolon">Excel, decimal-comma region e.g. Turkey (semicolon, 1,5)</option>
            </select></label>
          </div>
        </div>
        <p class="muted small" id="a-count"></p>
        <div class="table-wrap tall"><table id="a-table"></table></div>`;

      const filtered = () => {
        const seg = $("a-seg").value, act = $("a-act").value, xmas = $("a-xmas").checked, q = $("a-q").value.trim().toLowerCase();
        const out = rows.filter((r) => (!seg || r.segment === seg) && (!act || r.action === act) && (!xmas || r.christmas)
          && (!q || `${r.stock_code} ${r.description}`.toLowerCase().includes(q)));
        return out.sort((a, b) => {
          const x = a[sortKey], y = b[sortKey];
          return (typeof x === "string" ? x.localeCompare(y) : (x === y ? 0 : x < y ? -1 : 1)) * sortDir || a.rank - b.rank;
        });
      };
      const render = () => {
        const r = filtered();
        const ev = r.filter((x) => x.action === "discount").reduce((t, x) => t + x.ev_gbp, 0);
        $("a-count").textContent = `${fmtInt(r.length)} of ${fmtInt(rows.length)} products · EV of the discounts shown: ${fmtGBP(ev)}`;
        const head = `<thead><tr>${cols.map((c) => `<th class="${c.num ? "num" : ""} col-${c.k}" aria-sort="${c.k === sortKey ? (sortDir > 0 ? "ascending" : "descending") : "none"}">
          <button class="sort" data-k="${c.k}">${c.h}${c.k === sortKey ? (sortDir > 0 ? " ▲" : " ▼") : ""}</button></th>`).join("")}</tr></thead>`;
        const body = r.length ? r.map((x) => `<tr>${cols.map((c) => {
          if (c.k === "action") return `<td class="col-action">${statusPill(x.action)}</td>`;
          if (c.k === "description") return `<td class="desc col-description"><a href="#/predict?code=${encodeURIComponent(x.stock_code)}">${esc(x.description)}</a><span class="code-m">${esc(x.stock_code)}</span></td>`;
          return `<td class="${c.num ? "num" : ""} col-${c.k}">${esc(c.f ? c.f(x[c.k]) : x[c.k])}</td>`;
        }).join("")}</tr>`).join("") : `<tr><td colspan="${cols.length}" class="muted">No products match these filters.</td></tr>`;
        $("a-table").innerHTML = head + `<tbody>${body}</tbody>`;
      };
      const csv = () => {
        const keys = ["rank", "stock_code", "description", "segment", "christmas", "p_stall", "revenue_mean_3m_gbp", "B_gbp", "C_gbp", "ev_gbp", "action"];
        // Excel splits columns with the computer's region list separator: ";" where the decimal mark is "," (Turkey, most of Europe).
        // The browser can't see that setting reliably, so the user picks.
        const semi = $("a-fmt").value === "semicolon";
        const sep = semi ? ";" : ",", dec = semi ? "," : ".";
        const q = (v) => (typeof v === "number" ? String(v).replace(".", dec)
          : typeof v === "boolean" ? (v ? "yes" : "no")
          : `"${String(v ?? "").replace(/"/g, '""')}"`);
        // Money columns stay in 2011 £; with the "£ today" view on, converted copies are added as *_<year>gbp.
        const moneyKeys = ["revenue_mean_3m_gbp", "B_gbp", "C_gbp", "ev_gbp"];
        const year = MONEY.info ? MONEY.info.target.slice(-4) : "";
        const extra = MONEY.today ? moneyKeys.map((k) => [k.replace(/_gbp$/, `_${year}gbp`), (r) => +(r[k] * MONEY.factor).toPrecision(12)]) : [];
        const header = [...keys, ...extra.map(([h]) => h)];
        const line = (r) => [...keys.map((k) => q(r[k])), ...extra.map(([, f]) => q(f(r)))].join(sep);
        const text = [header.join(sep), ...filtered().map(line)].join("\r\n");
        const a = document.createElement("a");
        a.href = URL.createObjectURL(new Blob(["﻿" + text], { type: "text/csv;charset=utf-8" }));
        a.download = `bp_pricing_action_list_${P.target_month}.csv`;
        document.body.appendChild(a); a.click(); a.remove();
        setTimeout(() => URL.revokeObjectURL(a.href), 1000);
      };
      $("a-table").addEventListener("click", (e) => {
        const b = e.target.closest("button.sort");
        if (!b) return;
        const k = b.dataset.k;
        if (k === sortKey) sortDir = -sortDir; else { sortKey = k; sortDir = ["rank", "stock_code", "description", "segment"].includes(k) ? 1 : -1; }
        render();
      });
      ["a-seg", "a-act", "a-xmas", "a-q"].forEach((id) => $(id).addEventListener("input", render));
      refreshMoney = render;
      $("a-csv").addEventListener("click", csv);
      render();
    },

    // 5. Model card ---------------------------------------------------------------
    async model() {
      const d = await load("model_card");
      const lgbm = d.metrics[0], val = d.validation_metrics["LightGBM calibrated (platt)"];
      const valRate = 0.329198; // validation stall rate (artifacts/val_metrics.json)
      const A = d.assumptions;
      const B1 = A.recovery * A.margin * A.shortfall_s - A.discount * (1 - A.shortfall_s), C1 = A.discount;
      // Flags use ROC-AUC (independent of each slice's stall rate) and the calibration gap; PR-AUC is shown but not compared across slices.
      const ranksWorse = (s) => s.roc_auc != null && s.roc_auc < lgbm.roc_auc - 0.05;
      const gap = (s) => s.mean_pred - s.stall_rate;
      const flags = (s) => [ranksWorse(s) ? '<span class="pill warn">ranks worse</span>' : "",
        Math.abs(gap(s)) > 0.05 ? `<span class="pill warn">${gap(s) > 0 ? "over" : "under"}-predicts</span>` : ""].join(" ");
      const sl = (name) => d.slices.find((x) => x.slice.startsWith(name)) || {};
      const dims = [...new Set(d.slices.map((s) => s.dimension))];
      app.innerHTML = `
        <h1>Model card</h1>
        <p class="muted">Predicts whether a product's sales next month fall below half of its 3-month average. Test set: decision months ${esc(d.test_months)}
          (${fmtInt(d.rows)} product-months, ${fmtPct(d.stall_rate)} stalled), evaluated once after all tuning was finished.</p>

        <h2>Model vs. baselines (test set)</h2>
        <div class="table-wrap"><table>
          <thead><tr><th>Model</th><th class="num">PR-AUC</th><th class="num">ROC-AUC</th><th class="num">Brier</th></tr></thead><tbody>
          ${d.metrics.map((m, i) => `<tr><td>${i === 0 ? "<strong>" + esc(m.model) + "</strong>" : esc(m.model)}</td><td class="num">${fmtNum(m.pr_auc)}</td><td class="num">${fmtNum(m.roc_auc)}</td><td class="num">${fmtNum(m.brier)}</td></tr>`).join("")}
          <tr><td class="muted">Random guess</td><td class="num muted">${fmtNum(d.stall_rate)}</td><td class="num muted">0.500</td><td class="num muted">–</td></tr>
        </tbody></table></div>
        <p class="small muted" style="margin-top:.6rem">PR-AUC and ROC-AUC: higher is better (ranking). Brier: lower is better (probability accuracy).
          Versus validation (May–Jul 2011): PR-AUC ${fmtNum(val.pr_auc)} → ${fmtNum(lgbm.pr_auc)}, but fewer products stalled in the test months
          (${fmtPct(valRate)} → ${fmtPct(d.stall_rate)}), so relative to random it improved (${(val.pr_auc / valRate).toFixed(2)}× → ${(lgbm.pr_auc / d.stall_rate).toFixed(2)}×);
          ROC-AUC ${fmtNum(val.roc_auc)} → ${fmtNum(lgbm.roc_auc)}. No sign of overfitting.</p>

        <div class="grid two" style="margin-top:1rem">
          <div class="card"><h3>Calibration (test)</h3><div class="chart-box"><canvas id="c-cal" aria-label="Calibration plot"></canvas></div>
            <p class="small muted">Each point is a tenth of the test rows, by predicted probability. On the dashed line, a predicted 30% means 30% really stalled.</p></div>
          <div>
            <h3>Expected value by policy (test)</h3>
            <div class="table-wrap"><table>
              <thead><tr><th>Policy</th><th class="num">Discounts</th><th class="num">Total EV</th></tr></thead><tbody>
              ${d.ev_by_policy.map((p, i) => `<tr><td>${i === 0 ? "<strong>" + esc(p.policy) + "</strong>" : esc(p.policy)}</td><td class="num">${fmtInt(p.products_discounted)}</td><td class="num">${fmtGBP(p.ev_gbp)}</td></tr>`).join("")}
            </tbody></table></div>
            <p class="small muted" style="margin-top:.6rem">Realised on the test months: +B when a discounted product did stall, −C when it didn't.
              The model is the only policy clearly above discounting nothing. The pre-Christmas test months had few stalls, so the gain is modest.</p>
          </div>
        </div>

        <h2>Where it fails</h2>
        <ul class="findings">
          <li><strong>New products</strong> rank worse (ROC-AUC ${fmtNum(sl("New (").roc_auc, 2)} vs ${fmtNum(sl("Established").roc_auc, 2)} for established ones). A launch's first months look like strong growth, then sales fall after the first wholesale orders: 6 of the 10 most confident misses below are new launches.</li>
          <li><strong>Christmas items are over-predicted</strong> before Christmas (predicted ${fmtPct(sl("Christmas/Xmas").mean_pred, 0)}, actual ${fmtPct(sl("Christmas/Xmas").stall_rate, 0)}): they keep selling through the autumn peak. Their ranking is fine.</li>
          <li><strong>Higher-price products</strong> rank worse: the "Higher-price steady sellers" segment (ROC-AUC ${fmtNum(sl("Higher-price").roc_auc, 2)}) and the top price band (${fmtNum(sl("Q4 (>").roc_auc, 2)}).</li>
          <li><strong>Products with no sales this month</strong> almost always stall (${fmtPct(sl("No sales").stall_rate, 0)}) and the model is slightly too low for them.</li>
        </ul>
        <div class="table-wrap"><table>
          <thead><tr><th>Group</th><th>Slice</th><th class="num">Rows</th><th class="num">Stalled</th><th class="num">Predicted</th><th class="num">ROC-AUC</th><th class="num">PR-AUC</th><th>Flag</th></tr></thead><tbody>
          ${dims.map((dim) => d.slices.filter((s) => s.dimension === dim).map((s, i) => `<tr>
            <td>${i === 0 ? esc(dim) : ""}</td><td>${esc(convText(s.slice))}</td><td class="num">${fmtInt(s.n)}</td><td class="num">${fmtPct(s.stall_rate, 0)}</td>
            <td class="num">${fmtPct(s.mean_pred, 0)}</td><td class="num">${fmtNum(s.roc_auc, 2)}</td><td class="num">${fmtNum(s.pr_auc, 2)}</td><td>${flags(s)}</td></tr>`).join("")).join("")}
        </tbody></table></div>
        <p class="small muted" style="margin-top:.6rem">"Ranks worse" = ROC-AUC more than 0.05 below the overall ${fmtNum(lgbm.roc_auc, 2)}. "Over/under-predicts" = average predicted and actual stall rate more than 5 points apart.
          PR-AUC is not compared across slices: it rises and falls with each slice's stall rate.</p>

        <h3 style="margin-top:1.4rem">10 most confident misses</h3>
        <div class="table-wrap"><table>
          <thead><tr><th>Product</th><th>Month</th><th class="num">Predicted p</th><th class="num">Units: 3-month avg → next month</th><th>What happened</th></tr></thead><tbody>
          ${d.confident_misses.map((x) => `<tr><td class="desc">${esc(x.stock_code)} · ${esc(x.description)}</td><td>${esc(x.month)}</td><td class="num">${fmtPct(x.p_stall)}</td>
            <td class="num">${fmtInt(x.baseline_units)} → ${fmtInt(x.units_next)}</td><td>${x.stalled ? "Stalled (missed)" : "Didn't stall (false alarm)"}</td></tr>`).join("")}
        </tbody></table></div>

        <h2>EV assumptions</h2>
        <div class="card">
          <p>For each product, R = average monthly revenue over the last 3 months. If it stalls, it loses on average s = ${fmtPct(A.shortfall_s, 0)} of R (measured on the training data).</p>
          <ul>
            <li>Gross margin m = <strong>${fmtPct(A.margin, 0)}</strong>, discount d = <strong>${fmtPct(A.discount, 0)}</strong>, recovery r = <strong>${fmtPct(A.recovery, 0)}</strong> of the lost revenue won back by the discount.</li>
            <li>Benefit if it would have stalled: B = r·m·s·R − d·R·(1−s) = <strong>£${B1.toFixed(3)}</strong> per £1 of monthly revenue.</li>
            <li>Cost if it wouldn't have: C = d·R = <strong>£${C1.toFixed(3)}</strong> per £1.</li>
            <li>EV = p·B − (1−p)·C. Discount when p &gt; C/(B+C) = <strong>${fmtPct(A.threshold)}</strong>, the same for every product because B and C both scale with R.</li>
            <li>Review (bundle or clear) when p ≥ 40% but a discount doesn't pay; hold otherwise.</li>
          </ul>
          <p class="small muted">These are assumptions, not estimates: the data has no record of deliberate discounts, so r can't be measured. Change them on Predict &amp; what-if.</p>
          <p class="small">${moneyNote()}</p>
        </div>

        <h2>Limits</h2>
        <ul class="findings">
          <li><strong>Wholesale quantity-tier pricing:</strong> price features mostly reflect the customer mix, not pricing decisions, so the model can't tell what a chosen discount does to demand.</li>
          <li><strong>Two years of data:</strong> seasonal patterns are learned from about one year per month.</li>
          <li><strong>Q4 test period:</strong> the test months are the pre-Christmas peak; results may differ in quiet months.</li>
          <li><strong>December plan can't be checked:</strong> the data ends on 9 December 2011.</li>
        </ul>
        <p class="small muted">Full details: MODEL_CARD.md in the <a href="https://github.com/bersupeker/pricing">project repository</a>.</p>`;

      const cal = d.calibration;
      charts.push(new Chart($("c-cal"), {
        type: "scatter",
        data: { datasets: [
          { label: "LightGBM (calibrated)", data: cal.predicted.map((x, i) => ({ x, y: cal.observed[i], n: cal.n[i] })), showLine: true,
            borderColor: C.pink, backgroundColor: C.pink, borderWidth: 2, pointRadius: 5, pointHoverRadius: 7, pointBorderColor: "#fff", pointBorderWidth: 2 },
          { label: "Perfect", data: [{ x: 0, y: 0 }, { x: 1, y: 1 }], showLine: true, borderDash: [6, 5], borderColor: C.contrast, borderWidth: 1.5, pointRadius: 0, pointHoverRadius: 0 },
        ] },
        options: {
          responsive: true, maintainAspectRatio: false,
          plugins: { legend: { labels: { boxWidth: 22, boxHeight: 3 } },
            tooltip: { filter: (it) => it.datasetIndex === 0, callbacks: { label: (it) => `predicted ${fmtPct(it.raw.x)}, actually stalled ${fmtPct(it.raw.y)} (${fmtInt(it.raw.n)} rows)` } } },
          scales: { x: { min: 0, max: 1, title: { display: true, text: "Predicted stall probability" }, ticks: { callback: (v) => fmtPct(v, 0) } },
                    y: { min: 0, max: 1, title: { display: true, text: "Share that actually stalled" }, ticks: { callback: (v) => fmtPct(v, 0) } } },
        },
      }));
    },
  };

  async function route() {
    const name = (location.hash.replace(/^#\/?/, "") || "overview").split("?")[0];
    const page = pages[name] ? name : "overview";
    nav.querySelectorAll("a").forEach((a) => {
      const on = a.getAttribute("href") === `#/${page}`;
      a.classList.toggle("active", on);
      if (on) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
    });
    nav.classList.remove("open");
    toggle.setAttribute("aria-expanded", "false");
    clearCharts();
    refreshMoney = null;
    app.innerHTML = `<p class="muted">Loading…</p>`;
    try {
      await pages[page]();
      window.scrollTo(0, 0);
    } catch (e) {
      app.innerHTML = `<h1>Something went wrong</h1><p class="muted">${esc(e.message)}</p>`;
      console.error(e);
    }
  }

  toggle.addEventListener("click", () => {
    const open = nav.classList.toggle("open");
    toggle.setAttribute("aria-expanded", String(open));
  });
  window.addEventListener("hashchange", route);

  // Money toggle in the nav bar. Choice is remembered in this browser.
  function moneyNote() {
    const f = MONEY.info ? MONEY.info.factor.toFixed(2) : "1.53";
    return `Money can be shown in ${MONEY.info ? esc(MONEY.info.target) : "Oct 2026"} pounds using UK CPI (factor ${f}). This rescales amounts only; predictions, threshold and the plan do not change, and demand is still 2009–2011.`
      + (MONEY.info ? ` Source: <a href="${esc(MONEY.info.source.split(", ")[1])}">${esc(MONEY.info.source.split(",")[0])}</a>, ${esc(MONEY.info.base)} = ${MONEY.info.cpi_base}, ${esc(MONEY.info.target)} = ${MONEY.info.cpi_target}.` : "");
  }
  const moneyBox = document.querySelector(".money-toggle");
  function setMoney(today) {
    MONEY.today = today && MONEY.info != null;
    MONEY.factor = MONEY.today ? MONEY.info.factor : 1;
    moneyBox.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String((b.dataset.m === "today") === MONEY.today)));
    try { localStorage.setItem("bp-money", MONEY.today ? "today" : "2011"); } catch (e) { /* private mode */ }
  }
  moneyBox.addEventListener("click", (e) => {
    const b = e.target.closest("button[data-m]");
    if (!b || (b.dataset.m === "today") === MONEY.today) return;
    setMoney(b.dataset.m === "today");
    if (refreshMoney) refreshMoney(); else route();
  });
  load("money").then((m) => {
    MONEY.info = m;
    MONEY.label = `${m.target.slice(-4)} £`;
    moneyBox.querySelector('[data-m="today"] .long').textContent = `£ today (×${m.factor.toFixed(2)}, CPI)`;
    moneyBox.querySelector('[data-m="today"] .short').textContent = `£ ${m.target.slice(-4)}`;
    moneyBox.title = `Show money in ${m.target} pounds (UK CPI ×${m.factor.toFixed(2)}). Predictions and the plan don't change.`;
    moneyBox.hidden = false;
    let saved = "2011"; try { saved = localStorage.getItem("bp-money") || "2011"; } catch (e) { /* ignore */ }
    setMoney(saved === "today");
  }).catch(() => { /* money.json missing: toggle stays hidden, everything shows 2011 £ */ }).finally(route);
})();
