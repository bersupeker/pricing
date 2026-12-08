# SPEC — Product Pricing Intervention Dashboard

## Topic in five lines
1. **Decision and who makes it:** At the start of each month, the pricing/merchandising manager of an online gift retailer decides which products to put on a temporary discount, which to leave alone, and which to review for bundling or clearance.
2. **Dataset:** UCI *Online Retail II* (CC BY 4.0): about 1 million real transactions, Dec 2009 to Dec 2011, aggregated to a product × month panel (well over 5,000 rows).
3. **What we predict:** Whether an active product will **stall next month**, meaning its units sold drop below half its recent 3-month average. We use only information known at the start of the month.
4. **What we segment:** Products, by sales velocity, demand volatility, price level, price variability, trend, bulk-buyer share, international reach and Christmas seasonality.
5. **Action the dashboard recommends:** A ranked list of products to discount first, ordered by expected value (margin recovered minus discount cost), with a segment-level action for every cluster. The list is downloadable as CSV.

## Why it matters (decision framing)
- **How often:** monthly, for about 3,000 active products.
- **Cost of a wrong call:**
  - *Missed stall (false negative):* the product's sales collapse, revenue is lost and stock sits unsold.
  - *Unneeded discount (false positive):* margin is given away on sales that would have happened anyway.
- So the threshold comes from the benefit and the cost of acting, not 0.5.

## Data
- Source: https://archive.ics.uci.edu/dataset/502/online+retail+ii. It has two sheets, "Year 2009-2010" and "Year 2010-2011".
- Columns: Invoice, StockCode, Description, Quantity, InvoiceDate, Price, Customer ID, Country.
- Cleaning:
  - Invoices starting with "C" are cancellations. Exclude them from sales, but use them for a cancellation-rate feature.
  - Drop rows with Quantity ≤ 0 or Price ≤ 0.
  - Keep only real products: StockCode matching `^\d{5}[A-Za-z]*$`. This drops POST, DOT, M, D, BANK CHARGES, AMAZONFEE, gift vouchers, etc.
  - Remove exact duplicate rows.
  - Drop December 2011, which is incomplete (data ends 9 Dec 2011).
- **Personal data:** Customer ID is an anonymised number. It is used only to count distinct customers per product and is **never** written to any output file or the website.

## Unit of analysis and target
- Rows: (StockCode, decision month *t*). Include months with zero sales after a product's first sale.
- **Eligible rows:** products with at least 10 units sold in months t-2..t.
- `baseline_units` = mean monthly units over t-2..t (zeros included).
- **Target `stall` = 1** if units in month t+1 < 0.5 × baseline_units, else 0.

## Features (only from months ≤ t, plus calendar facts about t+1)
- **Demand:** units in t, t-1 and t-2; 3- and 6-month means; trend (units_t / mean_3m); CV of units over 6 months; months with sales in the last 6; age in months since first sale; units in the same month last year relative to that period's 3-month mean (NaN if unavailable).
- **Revenue and customers:** log revenue over 3 months; invoices in t; distinct customers over 3 months; distinct countries over 3 months; UK share of units; bulk share (units in lines with quantity ≥ 24); cancellation rate over 3 months.
- **Price:** median unit price in t; price change vs. the median of t-3..t-1; price CV over 3 months; price vs. own 12-month median.
- **Calendar and product:** month-of-year of t+1; Q4 flag for t+1; Christmas item flag (Description contains CHRISTMAS or XMAS).
- **No categorical features in the model.** All features are numeric so the model can run in the browser.
- **Leakage rule:** nothing from month t+1 or later, except the calendar facts above.

## Time split (the test set is set aside now and used once)
| Split | Decision months *t* | Use |
|---|---|---|
| Train | 2010-03 … 2011-04 | fitting |
| Validation | 2011-05 … 2011-07 | tuning, calibration, threshold |
| **Test** | 2011-08 … 2011-10 | **one final evaluation only** |
| Live / scoring | 2011-11 | dashboard predictions for Dec 2011 (no label) |

## Models
- **Baseline 1 (rule):** "last month already below half its 3-month average → stall". Use the rule's validation hit rate as its probability.
- **Baseline 2:** logistic regression on 5–6 standardised core features.
- **Main model:** LightGBM classifier, numeric features only, at most 300 trees and 31 leaves, early stopping on validation. Calibrated on validation (Platt or isotonic).
- **Metrics:** PR-AUC (main), ROC-AUC, Brier score, calibration plot. Also **total expected value** on the test set for these policies: model, both baselines, "discount nothing" and "discount everything".

## Expected value and threshold
For product *i*:
- `R_i` = mean monthly revenue over t-2..t (business-as-usual revenue).
- `s` = average revenue shortfall of stalled products in the training data (estimated from data).
- `L_i = s × R_i`, the revenue lost if the product stalls.
- **Assumptions** (editable in the dashboard): margin `m` = 40%, discount `d` = 15%, recovery `r` = 50% of the lost revenue if discounted.
- **Benefit if it stalls and we act:** `B_i = r·m·L_i − d·R_i·(1−s)`
- **Cost if it doesn't stall and we act:** `C_i = d·R_i`
- **Rule:** act if `EV_i = p_i·B_i − (1−p_i)·C_i > 0`, which means `p_i > C_i / (B_i + C_i)`.
- Report the implied threshold for a typical product. Show an EV-vs-threshold curve on validation.
- Products that are at risk but have EV ≤ 0 get the label "review: bundle or clear" instead of a discount.

## Segmentation (unsupervised)
- One row per product, built only from data before 2011-08.
- Features: log revenue, sales velocity, demand CV, log median price, price CV, trend slope, bulk share, number of countries, Q4 share of sales.
- Standardise, then run K-means for k = 2..10. Show elbow (inertia) and silhouette charts. Pick k (expected 4–6) from both charts plus business sense.
- Each segment gets a name, size, revenue share and one recommended action.

## Dashboard (static site on GitHub Pages, mirrored on S3 static website hosting; no server or database)
1. **Overview:** the decision in one sentence; key numbers (products scored, % at risk, revenue at risk, total EV of the plan); filters for segment and Christmas items.
2. **Segments:** a card for each cluster (name, size, value, action), plus the elbow and silhouette charts.
3. **Predict and what-if:** pick a product or enter values to get the stall probability and its top drivers. Change price, discount or units to see the probability and EV change. The model runs in the browser from JSON.
4. **Action list:** products ranked by EV, with filters, downloadable as CSV.
5. **Model card:** model vs. baselines on the test set, a calibration plot, the EV-by-policy table, and where the model fails (by segment, new products, Christmas items, price band).

## Look and feel (required)
- **Very pink and very white.** Page background pure white (#FFFFFF). Cards, panels and table stripes in soft pink (#FFF0F6 / #FFE3EF). Nav bar, buttons, KPI accents and highlights in strong pink (#E6007E, hover #C2006A). Borders in light pink (#F8BBD9).
- **Text matches the theme and stays readable:**
  - body text in deep plum (#4A0E2E)
  - headings in dark rose (#8C0F4F)
  - muted labels in #7A4A63
  - white text only on strong-pink backgrounds (nav, buttons)
  - Never light-pink text on white. All text must meet WCAG AA contrast (4.5:1).
- **Charts:** pink shades (#E6007E, #FF5CA8, #FF9CC9, #FFD1E6), with deep plum (#4A0E2E) for contrast series and axes. Light pink gridlines.
- **Status colours:** "discount" = strong pink, "review" = amber #B45309, "hold" = grey-plum #7A4A63, so actions stay distinguishable.
- **Font:** a rounded, friendly sans (e.g. "Nunito" or system-ui fallback), with generous white space.

## Cost
- Training runs locally in Python. Outputs are JSON files.
- Hosting: **GitHub Pages** (free, HTTPS) is the main public link, deployed automatically from `site/` by a GitHub Actions workflow on every push. The S3 static website (public-read bucket, HTTP only) is kept as the AWS deployment. CloudFront was dropped because the AWS account is not verified for CloudFront (lecturer approved). GitHub Pages was added because S3 website hosting has no HTTPS and most browsers now try HTTPS first, so viewers could not open the S3 link. Both hold only the public dashboard files, no raw data.
- No SageMaker, EC2, RDS, NAT gateway, QuickSight or paid AI API.
- The zero-spend budget alert stays on. Target: under $1.

## Repo deliverables
SPEC.md, DATA_CARD.md, MODEL_CARD.md, BUILD_LOG.md (what Claude got wrong and how it was caught), README.md with the live link, a two-page decision memo (PDF), and slides for a 5-minute presentation with live demo.
