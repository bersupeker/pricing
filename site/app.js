// Hash-routed static dashboard. Each page loads its own JSON from data/.
(() => {
  const app = document.getElementById("app");
  const banner = document.getElementById("banner");
  const nav = document.querySelector(".nav");
  const toggle = document.querySelector(".nav-toggle");
  const cache = {};
  let charts = [];

  const fmtGBP = (v) => (v == null ? "–" : (v < 0 ? "−£" : "£") + Math.abs(Math.round(v)).toLocaleString("en-GB"));
  const fmtPct = (v, dp = 1) => (v == null ? "–" : (v * 100).toFixed(dp) + "%");
  const fmtNum = (v, dp = 3) => (v == null ? "–" : Number(v).toFixed(dp));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  async function load(name) {
    if (!cache[name]) {
      const res = await fetch(`data/${name}.json`, { cache: "no-cache" });
      if (!res.ok) throw new Error(`Could not load data/${name}.json (${res.status})`);
      cache[name] = await res.json();
    }
    return cache[name];
  }

  function setPlaceholder(...datasets) {
    banner.hidden = !datasets.some((d) => d && d.placeholder === true);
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

  // Map an action label to its status pill class (SPEC: discount / review / hold).
  const statusClass = (action) => {
    const a = String(action || "").toLowerCase();
    if (a.startsWith("discount")) return "status-discount";
    if (a.startsWith("review")) return "status-review";
    return "status-hold";
  };
  const statusPill = (action) => `<span class="pill status ${statusClass(action)}">${esc(action)}</span>`;

  function lineChart(canvas, labels, data, label, yTitle) {
    charts.push(new Chart(canvas, {
      type: "line",
      data: { labels, datasets: [{ label, data, borderColor: C.pink, backgroundColor: C.pink, pointBackgroundColor: C.pink, borderWidth: 3, pointRadius: 4, tension: 0.2 }] },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: { x: { title: { display: true, text: "k (clusters)" } }, y: { title: { display: true, text: yTitle } } },
      },
    }));
  }

  // ---------- Pages ----------
  const pages = {
    async overview() {
      const d = await load("overview");
      setPlaceholder(d);
      const k = d.kpis;
      const segOpts = d.segments.map((s) => `<option>${esc(s)}</option>`).join("");
      app.innerHTML = `
        <h1>Overview</h1>
        <p class="lede">${esc(d.decision)}</p>
        <p class="muted">Scoring month ${esc(d.scoring_month)} → predictions for ${esc(d.target_month)}.</p>
        <div class="filters">
          <label>Segment <select id="f-seg"><option value="">All segments</option>${segOpts}</select></label>
          <label class="inline"><input type="checkbox" id="f-xmas"> Christmas items only</label>
        </div>
        <div class="grid kpis">
          <div class="card kpi"><div class="label">Products scored</div><div class="value">${k.products_scored.toLocaleString("en-GB")}</div></div>
          <div class="card kpi"><div class="label">At risk of stalling</div><div class="value">${fmtPct(k.pct_at_risk)}</div></div>
          <div class="card kpi"><div class="label">Revenue at risk</div><div class="value">${fmtGBP(k.revenue_at_risk_gbp)}</div></div>
          <div class="card kpi"><div class="label">Total EV of the plan</div><div class="value">${fmtGBP(k.total_ev_gbp)}</div></div>
        </div>
        <p class="muted" style="margin-top:1rem">Filters will narrow these numbers once real data is exported.</p>`;
    },

    async segments() {
      const d = await load("segments");
      setPlaceholder(d);
      const cards = d.segments.map((s) => `
        <div class="card">
          <h3>${esc(s.name)}</h3>
          <p class="muted">${s.size.toLocaleString("en-GB")} products · ${fmtPct(s.revenue_share)} of revenue</p>
          <p><span class="pill">Action</span> ${esc(s.action)}</p>
        </div>`).join("");
      app.innerHTML = `
        <h1>Segments</h1>
        <p class="muted">K-means on product-level features (data before 2011-08). Chosen k = ${d.chosen_k}.</p>
        <div class="grid cards">${cards}</div>
        <h2>Choosing k</h2>
        <div class="grid two">
          <div class="card"><h3>Elbow (inertia)</h3><div class="chart-box"><canvas id="c-elbow"></canvas></div></div>
          <div class="card"><h3>Silhouette score</h3><div class="chart-box"><canvas id="c-sil"></canvas></div></div>
        </div>`;
      lineChart(document.getElementById("c-elbow"), d.elbow.k, d.elbow.inertia, "Inertia", "Inertia");
      lineChart(document.getElementById("c-sil"), d.silhouette.k, d.silhouette.score, "Silhouette", "Silhouette");
    },

    async predict() {
      const d = await load("predict");
      setPlaceholder(d);
      const opts = d.products.map((p, i) => `<option value="${i}">${esc(p.stock_code)} — ${esc(p.description)}</option>`).join("");
      const featInputs = d.model.features.map((f) => `
        <label>${esc(f)}<input type="number" step="any" data-feat="${esc(f)}"></label>`).join("");
      const a = d.assumptions;
      app.innerHTML = `
        <h1>Predict &amp; what-if</h1>
        <p class="muted">Pick a product, then change its inputs or the business assumptions to see how the stall probability and expected value move.</p>
        <div class="filters"><label>Product <select id="p-prod">${opts}</select></label></div>
        <div class="grid two">
          <div class="card">
            <h3>Inputs</h3>
            <div class="form-grid">
              ${featInputs}
              <label>Mean monthly revenue R (£)<input type="number" step="any" id="p-rev"></label>
            </div>
            <h3 style="margin-top:1rem">Assumptions</h3>
            <div class="form-grid">
              <label>Margin m<input type="number" step="0.01" min="0" max="1" id="a-m" value="${a.margin}"></label>
              <label>Discount d<input type="number" step="0.01" min="0" max="1" id="a-d" value="${a.discount}"></label>
              <label>Recovery r<input type="number" step="0.01" min="0" max="1" id="a-r" value="${a.recovery}"></label>
              <label>Shortfall s<input type="number" step="0.01" min="0" max="1" id="a-s" value="${a.shortfall_s}"></label>
            </div>
          </div>
          <div class="card" id="p-out"></div>
        </div>`;

      const sel = document.getElementById("p-prod");
      const fill = () => {
        const p = d.products[sel.value];
        app.querySelectorAll("[data-feat]").forEach((el) => { el.value = p.features[el.dataset.feat]; });
        document.getElementById("p-rev").value = p.revenue_3m_mean_gbp;
        update();
      };
      const update = () => {
        const feats = {};
        app.querySelectorAll("[data-feat]").forEach((el) => { feats[el.dataset.feat] = el.value; });
        const assume = {
          margin: +document.getElementById("a-m").value, discount: +document.getElementById("a-d").value,
          recovery: +document.getElementById("a-r").value, shortfall_s: +document.getElementById("a-s").value,
        };
        const R = +document.getElementById("p-rev").value || 0;
        const { p, drivers } = StallModel.predict(d.model, feats);
        const { ev, B, C } = StallModel.expectedValue(p, R, assume);
        const thr = B + C > 0 ? C / (B + C) : null;
        const verdict = ev > 0 ? "Discount" : p >= 0.5 ? "Review: bundle or clear" : "Leave alone";
        document.getElementById("p-out").innerHTML = `
          <h3>Stall probability next month</h3>
          <div class="big-prob">${fmtPct(p)}</div>
          <p>Expected value of discounting: <strong class="${ev > 0 ? "pos" : "neg"}">${fmtGBP(ev)}</strong></p>
          <p class="muted">Act if p &gt; ${thr == null ? "– (discount never pays)" : fmtPct(thr)} for this product.</p>
          <p>${statusPill(verdict)}</p>
          <h3 style="margin-top:1rem">Top drivers</h3>
          <div class="table-wrap"><table>
            <tr><th>Feature</th><th class="num">Contribution (log-odds)</th></tr>
            ${drivers.slice(0, 5).map((x) => `<tr><td>${esc(x.feature)}</td><td class="num">${fmtNum(x.contribution, 2)}</td></tr>`).join("")}
          </table></div>`;
      };
      sel.addEventListener("change", fill);
      app.querySelectorAll("input").forEach((el) => el.addEventListener("input", update));
      fill();
    },

    async actions() {
      const d = await load("actions");
      setPlaceholder(d);
      const segs = [...new Set(d.rows.map((r) => r.segment))];
      const acts = [...new Set(d.rows.map((r) => r.action))];
      app.innerHTML = `
        <h1>Action list</h1>
        <p class="muted">Products ranked by expected value of discounting.</p>
        <div class="filters">
          <label>Segment <select id="a-seg"><option value="">All</option>${segs.map((s) => `<option>${esc(s)}</option>`).join("")}</select></label>
          <label>Action <select id="a-act"><option value="">All</option>${acts.map((s) => `<option>${esc(s)}</option>`).join("")}</select></label>
          <label class="inline"><input type="checkbox" id="a-xmas"> Christmas items only</label>
          <label>Search <input type="text" id="a-q" placeholder="Code or description"></label>
          <button class="primary" id="a-csv">Download CSV</button>
        </div>
        <div class="table-wrap"><table id="a-table"></table></div>`;

      const cols = [
        ["rank", "#", "num"], ["stock_code", "StockCode"], ["description", "Description"], ["segment", "Segment"],
        ["p_stall", "P(stall)", "num", fmtPct], ["revenue_3m_mean_gbp", "Revenue/mo", "num", fmtGBP],
        ["ev_gbp", "EV", "num", fmtGBP], ["action", "Action"],
      ];
      const filtered = () => {
        const seg = document.getElementById("a-seg").value, act = document.getElementById("a-act").value;
        const xmas = document.getElementById("a-xmas").checked, q = document.getElementById("a-q").value.toLowerCase();
        return d.rows.filter((r) => (!seg || r.segment === seg) && (!act || r.action === act) && (!xmas || r.christmas)
          && (!q || `${r.stock_code} ${r.description}`.toLowerCase().includes(q)));
      };
      const render = () => {
        const rows = filtered();
        document.getElementById("a-table").innerHTML =
          `<tr>${cols.map(([, h, c]) => `<th class="${c || ""}">${h}</th>`).join("")}</tr>` +
          (rows.length ? rows.map((r) => `<tr>${cols.map(([k, , c, f]) => `<td class="${c || ""}">${k === "action" ? statusPill(r[k]) : esc(f ? f(r[k]) : r[k])}</td>`).join("")}</tr>`).join("")
            : `<tr><td colspan="${cols.length}" class="muted">No products match these filters.</td></tr>`);
      };
      const csv = () => {
        const keys = cols.map(([k]) => k);
        const q = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
        const text = [keys.join(","), ...filtered().map((r) => keys.map((k) => q(r[k])).join(","))].join("\n");
        const a = document.createElement("a");
        a.href = URL.createObjectURL(new Blob([text], { type: "text/csv" }));
        a.download = d.placeholder ? "action_list_PLACEHOLDER.csv" : "action_list.csv";
        a.click();
        URL.revokeObjectURL(a.href);
      };
      ["a-seg", "a-act", "a-xmas", "a-q"].forEach((id) => document.getElementById(id).addEventListener("input", render));
      document.getElementById("a-csv").addEventListener("click", csv);
      render();
    },

    async model() {
      const d = await load("model_card");
      setPlaceholder(d);
      app.innerHTML = `
        <h1>Model card</h1>
        <p class="muted">Test set: decision months ${esc(d.test_months)} (evaluated once).</p>
        <h2>Model vs. baselines</h2>
        <div class="table-wrap"><table>
          <tr><th>Model</th><th class="num">PR-AUC</th><th class="num">ROC-AUC</th><th class="num">Brier</th></tr>
          ${d.metrics.map((m) => `<tr><td>${esc(m.model)}</td><td class="num">${fmtNum(m.pr_auc)}</td><td class="num">${fmtNum(m.roc_auc)}</td><td class="num">${fmtNum(m.brier)}</td></tr>`).join("")}
        </table></div>
        <div class="grid two" style="margin-top:1rem">
          <div class="card"><h3>Calibration</h3><div class="chart-box"><canvas id="c-cal"></canvas></div></div>
          <div>
            <h3>Expected value by policy (test)</h3>
            <div class="table-wrap"><table>
              <tr><th>Policy</th><th class="num">Total EV</th></tr>
              ${d.ev_by_policy.map((p) => `<tr><td>${esc(p.policy)}</td><td class="num">${fmtGBP(p.ev_gbp)}</td></tr>`).join("")}
            </table></div>
          </div>
        </div>
        <h2>Where the model fails</h2>
        <div class="table-wrap"><table>
          <tr><th>Slice</th><th>Finding</th></tr>
          ${d.failures.map((f) => `<tr><td>${esc(f.slice)}</td><td style="white-space:normal">${esc(f.note)}</td></tr>`).join("")}
        </table></div>`;
      const cal = d.calibration;
      charts.push(new Chart(document.getElementById("c-cal"), {
        type: "scatter",
        data: { datasets: [
          { label: "Model", data: cal.predicted.map((x, i) => ({ x, y: cal.observed[i] })), showLine: true, borderColor: C.pink, backgroundColor: C.pink, borderWidth: 3, pointRadius: 4 },
          { label: "Perfect", data: [{ x: 0, y: 0 }, { x: 1, y: 1 }], showLine: true, borderDash: [6, 5], borderColor: C.contrast, backgroundColor: C.contrast, borderWidth: 2, pointRadius: 0 },
        ] },
        options: {
          responsive: true, maintainAspectRatio: false,
          plugins: { legend: { labels: { usePointStyle: true, pointStyle: "line" } } },
          scales: { x: { min: 0, max: 1, title: { display: true, text: "Predicted" } }, y: { min: 0, max: 1, title: { display: true, text: "Observed" } } },
        },
      }));
    },
  };

  async function route() {
    const name = (location.hash.replace(/^#\/?/, "") || "overview").split("?")[0];
    const page = pages[name] ? name : "overview";
    nav.querySelectorAll("a").forEach((a) => a.classList.toggle("active", a.getAttribute("href") === `#/${page}`));
    nav.classList.remove("open");
    toggle.setAttribute("aria-expanded", "false");
    clearCharts();
    try {
      await pages[page]();
      window.scrollTo(0, 0);
    } catch (e) {
      app.innerHTML = `<h1>Something went wrong</h1><p class="muted">${esc(e.message)}</p>`;
    }
  }

  toggle.addEventListener("click", () => {
    const open = nav.classList.toggle("open");
    toggle.setAttribute("aria-expanded", String(open));
  });
  window.addEventListener("hashchange", route);
  route();
})();
