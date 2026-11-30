"""Download UCI Online Retail II, combine both sheets, save as parquet, print a profile.

Run: python src/01_load.py
"""
import sys
import urllib.request
import zipfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
URL = "https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip"
ZIP_PATH = RAW / "online_retail_ii.zip"
XLSX_NAME = "online_retail_II.xlsx"
SHEETS = ["Year 2009-2010", "Year 2010-2011"]
PRODUCT_RE = r"^\d{5}[A-Za-z]*$"


def download() -> Path:
    RAW.mkdir(parents=True, exist_ok=True)
    xlsx = RAW / XLSX_NAME
    if xlsx.exists():
        print(f"Using existing {xlsx.relative_to(ROOT)}")
        return xlsx
    if not ZIP_PATH.exists():
        print(f"Downloading {URL} ...")
        try:
            urllib.request.urlretrieve(URL, ZIP_PATH)
        except Exception as e:  # noqa: BLE001
            ZIP_PATH.unlink(missing_ok=True)
            sys.exit(
                f"Download failed: {e}\n"
                "Please download it manually from https://archive.ics.uci.edu/dataset/502/online+retail+ii "
                f"and put {XLSX_NAME} (or the zip) in data/raw/."
            )
    with zipfile.ZipFile(ZIP_PATH) as z:
        member = next((n for n in z.namelist() if n.endswith(XLSX_NAME)), None)
        if member is None:
            sys.exit(f"{XLSX_NAME} not found in zip: {z.namelist()}")
        xlsx.write_bytes(z.read(member))
    return xlsx


def load(xlsx: Path) -> pd.DataFrame:
    print("Reading Excel sheets (slow, a few minutes) ...")
    frames = []
    for sheet in SHEETS:
        df = pd.read_excel(
            xlsx, sheet_name=sheet, engine="openpyxl",
            dtype={"Invoice": str, "StockCode": str},
        )
        print(f"  {sheet}: {len(df):,} rows")
        frames.append(df)
    df = pd.concat(frames, ignore_index=True)
    df["Invoice"] = df["Invoice"].astype("string").str.strip()
    df["StockCode"] = df["StockCode"].astype("string").str.strip()
    df["Description"] = df["Description"].astype("string")
    df["Country"] = df["Country"].astype("string")
    df["InvoiceDate"] = pd.to_datetime(df["InvoiceDate"])
    df["Quantity"] = df["Quantity"].astype("int64")
    df["Price"] = df["Price"].astype("float64")
    df["Customer ID"] = df["Customer ID"].astype("Int64")
    return df


def profile(df: pd.DataFrame) -> None:
    n = len(df)
    cancel = df["Invoice"].str.startswith("C", na=False)
    nonpos = (df["Quantity"] <= 0) | (df["Price"] <= 0)
    nonprod = ~df["StockCode"].str.match(PRODUCT_RE, na=False)
    print("\n=== Profile ===")
    print(f"Rows: {n:,}")
    print(f"Date range: {df['InvoiceDate'].min()} -> {df['InvoiceDate'].max()}")
    print(f"Unique StockCodes: {df['StockCode'].nunique():,}")
    print(f"Cancellation rows (Invoice starts with 'C'): {cancel.mean():.2%} of rows")
    print(f"Cancellation invoices: {df.loc[cancel, 'Invoice'].nunique() / df['Invoice'].nunique():.2%} of distinct invoices")
    print(f"Rows with Quantity<=0 or Price<=0: {nonpos.mean():.2%}")
    print(f"Rows with non-product StockCode: {nonprod.mean():.2%}")
    print("\nTop 20 StockCodes NOT matching ^\\d{5}[A-Za-z]*$:")
    print(df.loc[nonprod, "StockCode"].value_counts().head(20).to_string())


def main() -> None:
    xlsx = download()
    df = load(xlsx)
    PROCESSED.mkdir(parents=True, exist_ok=True)
    out = PROCESSED / "transactions_raw.parquet"
    df.to_parquet(out, index=False)
    print(f"Saved {out.relative_to(ROOT)}")
    profile(df)


if __name__ == "__main__":
    main()
