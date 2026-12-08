# Model card — stall-risk model (BP Pricing)

## Intended use
Monthly decision support for the pricing/merchandising manager of an online gift wholesaler/retailer: at the start of month t, rank active products by the probability that their sales **stall in month t+1** (units < 50% of their t-2..t average) and by the expected value of a temporary discount. Output: discount / review (bundle or clear) / hold, per product.
**Not for:** setting the discount size, automatic repricing without a human, products with < 10 units in the last 3 months (not scored), or other retailers without retraining.

## Data
UCI Online Retail II (CC BY 4.0), Dec 2009 – Dec 2011, one UK online gift retailer, ~1.07M transaction lines (see DATA_CARD.md). Cleaned to 978,462 sales lines and aggregated to a product × month panel (98,684 rows). Customer ID is used only to count distinct customers and never stored in outputs.

## Target, features, split
- Target `stall` = units in t+1 < 0.5 × mean units over t-2..t. Eligible rows: ≥ 10 units in t-2..t.
- 24 numeric features from months ≤ t only (demand, revenue/customers, price, calendar facts about t+1). Leakage self-test: `tests/test_leakage.py`.
- Split by decision month: train 2010-03…2011-04 (35,550 rows), validation 2011-05…07 (7,361), **test 2011-08…2011-10 (7,718 rows, used once)**, live 2011-11 (2,701 products scored for Dec 2011).

## Models
- Baseline 1 (rule): "units in t < 50% of the 3-month mean → stall", probability = its validation hit rate (0.60 if it fires, 0.25 otherwise).
- Baseline 2: logistic regression on 6 standardised features.
- Main: LightGBM (278 trees, 15 leaves, learning rate 0.03, min_data_in_leaf 20), early stopping on validation, Platt-calibrated on validation.

## Results on the test set (7,718 rows, stall rate 24.2%)
| Model | PR-AUC | ROC-AUC | Brier |
|---|---:|---:|---:|
| LightGBM (calibrated) | 0.565 | 0.779 | 0.146 |
| Logistic regression (baseline 2) | 0.480 | 0.687 | 0.177 |
| Rule (baseline 1) | 0.364 | 0.652 | 0.169 |

Validation, for comparison (LightGBM calibrated): PR-AUC 0.627, ROC-AUC 0.751, Brier 0.178. Change on test: PR-AUC -0.063, ROC-AUC +0.027, Brier -0.032.

### Expected value by policy (test, realised outcomes, act if p > 0.532)
| Policy | Products discounted | Total EV |
|---|---:|---:|
| Model (LightGBM) | 852 | £3,741 |
| Rule (baseline 1) | 1,502 | −£2,623 |
| Logistic regression (baseline 2) | 1,116 | £616 |
| Discount nothing | 0 | £0 |
| Discount everything | 7,718 | −£255,379 |

Figures: `reports/figures/test_pr_curves.png`, `reports/figures/test_calibration.png`.

## Validation vs test: is it overfitting? (hand-written interpretation)
| LightGBM | Validation | Test |
|---|---:|---:|
| Stall rate (base rate) | 32.9% | 24.2% |
| PR-AUC | 0.627 | 0.565 |
| PR-AUC ÷ base rate (lift over random) | 1.91× | 2.33× |
| ROC-AUC | 0.751 | 0.779 |
| Brier | 0.178 | 0.146 |
| Mean predicted vs actual | — | 24.3% vs 24.2% |
| Total EV (per eligible row) | £10,099 (£1.37) | £3,741 (£0.48) |

- **Ranking and calibration did not get worse.** PR-AUC fell by 0.06, but PR-AUC depends on the base rate, which fell from 33% to 24%; relative to random the model is better on test, and ROC-AUC (base-rate independent) went up. The calibrated probabilities match the test stall rate almost exactly. The two baselines moved the same way, so the change comes from the test months, not from the model memorising validation.
- **The business value did drop, by about two thirds** (£1.37 → £0.48 per product-month). The test months are the pre-Christmas peak: fewer products stall, so fewer discounts pay off. The model's value is real but seasonal and small at the default assumptions, and it was positive on test only because it is selective (852 discounts); the rule lost money (−£2,623).
- Honest summary: no sign of overfitting in the model, but the expected savings are modest and depend on the season and on the assumed recovery rate r.

## EV assumptions (editable on the dashboard)
- R = mean monthly revenue over t-2..t; s = 0.806 = average revenue shortfall of stalled products in train; L = s × R.
- Margin m = 40%, discount d = 15%, recovery r = 50% of the lost revenue if discounted.
- B = r·m·L − d·R·(1−s) = £0.132 per £1 of monthly revenue; C = d·R = £0.150. Act if p > C/(B+C) = **0.532** (the same for every product, because B and C both scale with R).
- "Review: bundle or clear" = p ≥ 0.4 but discounting has EV ≤ 0. "Hold" = p < 0.4.
- Live plan for Dec 2011: 1,047 discount · 740 review · 914 hold.

- Money can be shown in Oct 2026 pounds using UK CPI (factor 1.53). This rescales amounts only; predictions, threshold and the plan do not change, and demand is still 2009–2011. (ONS CPI index D7BT, 2015=100: Nov 2011 = 94.6, Oct 2026 = 144.9; factor 144.9 / 94.6 = 1.5317. Dashboard toggle "£ 2011 / £ today"; `site/data/money.json`.)

## Where it fails (test set)
| Dimension | Slice | Rows | Actual stall | Mean predicted | PR-AUC | Brier |
|---|---|---:|---:|---:|---:|---:|
| Segment | Budget bulk-order lines | 820 | 42% | 40% | 0.710 | 0.195 |
| Segment | Christmas & winter seasonals | 801 | 15% | 23% | 0.493 | 0.109 |
| Segment | Higher-price steady sellers | 1,741 | 30% | 28% | 0.560 | 0.182 |
| Segment | New / unsegmented | 1,770 | 17% | 18% | 0.430 | 0.122 |
| Segment | Slow-moving niche items | 396 | 46% | 42% | 0.754 | 0.202 |
| Segment | Year-round bestsellers | 2,190 | 18% | 17% | 0.468 | 0.122 |
| Product age | Established (≥ 6 months) | 6,573 | 26% | 26% | 0.590 | 0.152 |
| Product age | New (< 6 months) | 1,145 | 14% | 16% | 0.309 | 0.112 |
| Christmas item | Christmas/Xmas item | 357 | 10% | 17% | 0.388 | 0.081 |
| Christmas item | Other items | 7,361 | 25% | 25% | 0.569 | 0.149 |
| Price band (month t) | No sales in month t | 477 | 74% | 69% | 0.870 | 0.175 |
| Price band (month t) | Q1 (≤ £0.85) | 2,040 | 21% | 22% | 0.448 | 0.144 |
| Price band (month t) | Q2 (£0.85–1.69) | 1,607 | 19% | 20% | 0.423 | 0.136 |
| Price band (month t) | Q3 (£1.69–3.75) | 1,936 | 21% | 21% | 0.457 | 0.143 |
| Price band (month t) | Q4 (> £3.75) | 1,658 | 22% | 22% | 0.430 | 0.153 |
| Target month | Non-Q4 | 2,499 | 26% | 29% | 0.535 | 0.163 |
| Target month | Q4 (Oct–Dec) | 5,219 | 23% | 22% | 0.585 | 0.138 |

### Reading the table (hand-written, added 2026-12-08)
PR-AUC can't be compared across slices: a slice where more products stall scores higher automatically. The fair comparison is ROC-AUC (overall 0.779) plus the gap between predicted and actual stall rate:

| Slice | ROC-AUC | Predicted − actual |
|---|---:|---:|
| Budget bulk-order lines | 0.756 | -2.1% |
| Christmas & winter seasonals | 0.793 | +8.2% |
| Higher-price steady sellers | 0.722 | -2.3% |
| New / unsegmented | 0.753 | +1.3% |
| Slow-moving niche items | 0.752 | -4.8% |
| Year-round bestsellers | 0.771 | -0.4% |
| Established (≥ 6 months) | 0.780 | -0.4% |
| New (< 6 months) | 0.714 | +2.5% |
| Christmas/Xmas item | 0.803 | +6.9% |
| Other items | 0.776 | -0.3% |
| No sales in month t | 0.708 | -5.4% |
| Q1 (≤ £0.85) | 0.743 | +0.9% |
| Q2 (£0.85–1.69) | 0.756 | +0.2% |
| Q3 (£1.69–3.75) | 0.755 | +0.2% |
| Q4 (> £3.75) | 0.720 | +0.1% |
| Non-Q4 | 0.749 | +2.9% |
| Q4 (Oct–Dec) | 0.793 | -1.4% |

- **Ranks worse (ROC-AUC < 0.73):** new products (< 6 months), higher-price steady sellers, the top price quartile (> £3.75), and products with no sales in month t.
- **Mis-calibrated (> 5 points):** Christmas & winter seasonals (+8 points) and Christmas items (+7) are over-predicted before Christmas, though their ranking is good. No-sales-in-t products are under-predicted (−5).
- **Correction:** an earlier note (BUILD_LOG, Prompt 6) said year-round bestsellers and new/unsegmented products "rank worse". That was a PR-AUC artifact of their low stall rates. Their ROC-AUC (0.771 / 0.753) is close to overall.

### 10 most confident misses
| StockCode | Description | Month t | p | Stalled | Baseline → next units | Type |
|---|---|---|---:|---:|---|---|
| 23525 | WALL ART BUFFALO BILL | 2011-10 | 0.02 | 1 | 169 → 54 | missed stall |
| 23533 | WALL ART GARDEN HAVEN | 2011-10 | 0.02 | 1 | 60 → 15 | missed stall |
| 23427 | STOOL HOME SWEET HOME | 2011-10 | 0.03 | 1 | 74 → 12 | missed stall |
| 23532 | WALL ART WORK REST AND PLAY | 2011-10 | 0.03 | 1 | 57 → 26 | missed stall |
| 23538 | WALL ART VINTAGE HEART | 2011-10 | 0.03 | 1 | 102 → 23 | missed stall |
| 21975 | PACK OF 60 DINOSAUR CAKE CASES | 2011-09 | 0.04 | 1 | 1,610 → 470 | missed stall |
| 21930 | JUMBO STORAGE BAG SKULLS | 2011-09 | 0.04 | 1 | 713 → 286 | missed stall |
| 22662 | LUNCH BAG DOLLY GIRL DESIGN | 2011-09 | 0.04 | 1 | 795 → 316 | missed stall |
| 23509 | MINI PLAYING CARDS FUN FAIR | 2011-10 | 0.04 | 1 | 312 → 112 | missed stall |
| 23418 | LAVENDER TOILETTE BOTTLE | 2011-10 | 0.04 | 1 | 153 → 66 | missed stall |

## Limits
- **Wholesale quantity-tier pricing:** the retailer sells to many wholesalers with lower unit prices for bulk lines. Price features use the median line price, which mostly reflects list price; a "price change" often reflects a different customer mix (more bulk lines), not a real price decision. The model cannot tell how a *chosen* discount changes demand — the recovery rate r is an assumption, not estimated.
- **Only two years of history:** each calendar month appears once or twice in training, so seasonal effects (next_month_of_year is the 2nd most important feature) are learned from essentially one year. The post-Christmas pattern is learned from a single season.
- **Q4 test period:** test decision months Aug–Oct 2011 predict Sep–Nov, the pre-Christmas wholesale peak, while validation (May–Jul) and most of train are not peak months. Results on the test set may not carry over to quiet months, and vice versa.
- **Live month = December:** the dashboard scores Nov 2011 → Dec 2011. In the one December in training (Nov 2010 → Dec 2010) 55% of products stalled, so the live plan flags many products; the actual December 2011 is incomplete in the data and cannot be checked.
- Validation was used for early stopping, tuning, calibration and the rule's probabilities, so validation numbers are optimistic; the test set is the honest estimate.
- s, m, d and r are single averages; real margins differ by product.
- Products with < 10 units in the last 3 months and products first sold after Sep 2010 (for segments) are not covered or have no segment.
