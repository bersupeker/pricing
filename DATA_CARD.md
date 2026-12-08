# Data Card — UCI Online Retail II

## Source
- **Dataset:** Online Retail II (Daqing Chen, 2012), UCI Machine Learning Repository
- **Page:** https://archive.ics.uci.edu/dataset/502/online+retail+ii
- **Download:** https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip → `online_retail_II.xlsx`
- **Retrieved:** 2026-11-30 by `src/01_load.py`
- **Licence:** Creative Commons Attribution 4.0 International (CC BY 4.0), as stated on the UCI page. Attribution required.

## Description
All transactions of a UK-based, non-store online retailer of all-occasion gifts (many customers are wholesalers).
The Excel file has two sheets, "Year 2009-2010" and "Year 2010-2011", which are concatenated.

## Size and time span
| | |
|---|---|
| Rows (raw, both sheets) | 1,067,371 (525,461 + 541,910) |
| Unique StockCodes | 5,304 |
| Time span | 2009-12-01 07:45 → 2011-12-09 12:50 |
| Raw file | ~46 MB xlsx |

## Columns
| Column | Type (after load) | Meaning |
|---|---|---|
| Invoice | string | 6-digit invoice number; prefix "C" = cancellation |
| StockCode | string | Product code; real products match `^\d{5}[A-Za-z]*$` |
| Description | string | Product name |
| Quantity | int64 | Units per line (negative for cancellations/adjustments) |
| InvoiceDate | datetime64 | Invoice date and time |
| Price | float64 | Unit price in GBP |
| Customer ID | Int64 (nullable) | Anonymised customer number; often missing |
| Country | string | Customer's country |

## Known issues (raw profile)
- **Cancellations:** 1.83% of rows (15.46% of distinct invoices) have Invoice starting with "C". Excluded from sales; used for a cancellation-rate feature.
- **Non-positive values:** 2.41% of rows have Quantity ≤ 0 or Price ≤ 0 (cancellations, stock adjustments, damages, zero-price lines).
- **Non-product codes:** 0.57% of rows, e.g. POST, DOT, M, C2, D, S, BANK CHARGES, ADJUST, AMAZONFEE, DCGS*, gift_0001_*, PADS, CRUK, TEST001. Dropped by the StockCode regex.
- **Missing Customer ID** on 22.77% of rows (guest or unrecorded customers).
- **Exact duplicate rows:** 34,335 (3.22%); removed during cleaning.
- **Incomplete final month:** data ends 9 Dec 2011, so December 2011 is dropped.
- Descriptions are inconsistent for the same StockCode (typos, edits, lowercase notes on adjustment lines).

## Cleaning (src/02_panel.py)
Applied in this order; counts are rows removed from the sales stream.

| Step | Removed | Remaining |
|---|---:|---:|
| Raw rows (both sheets) | – | 1,067,371 |
| 1. Cancellations (Invoice starts with "C"), set aside for the cancellation-rate feature | 19,494 | 1,047,877 |
| 2. Non-product StockCodes (not matching `^\d{5}[A-Za-z]*$`) | 4,884 | 1,042,993 |
| 3. Quantity ≤ 0 or Price ≤ 0 | 6,116 | 1,036,877 |
| 4. Exact duplicate rows | 33,663 | 1,003,214 |
| 5. December 2011 (incomplete, data ends 9 Dec) | 24,752 | **978,462** |

Cancellation lines kept for the feature: 17,567 of 19,494 (after the product-code filter, duplicate removal and dropping Dec 2011).

## Panel (data/processed/panel.parquet)
- One row per (StockCode, month t), from each product's first sale to 2011-11, with zero-sales months included: 98,684 rows, 4,876 products.
- Splits by decision month: burn_in 2009-12…2010-02 (not used), train 2010-03…2011-04, validation 2011-05…07, test 2011-08…10, live 2011-11.
- Eligible rows (≥ 10 units in t-2..t): train 35,550 · validation 7,361 · test 7,718 · live 2,701; 4,355 products eligible at least once.
- Columns prefixed `label_` and `stall` describe month t+1 (target / evaluation only, never features).
- Customer ID is used only to count distinct customers over t-2..t, then dropped; it is not in the panel. Lines without a Customer ID are not counted as customers.

## Personal-data handling
- Customer ID is an anonymised number. It is used **only** to count distinct customers per product over a 3-month window and is dropped after aggregation (checked by `tests/test_leakage.py`).
- It is **never** written to `artifacts/`, `site/`, or any published file.
- Raw and processed data (`data/raw`, `data/processed`) are gitignored and not committed.
