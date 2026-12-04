"""
fetch_berdo.py - downloads REAL Boston building data and writes data/berdo.csv.

Run from the project folder:   .venv\\Scripts\\python scripts\\fetch_berdo.py

What it does:
  1. Downloads the BERDO disclosure workbook (Excel) from data.boston.gov.
     The URL is BERDO_URL in config.py - change it to use another year.
  2. Finds the sheet and header row that contain "BERDO ID" (the workbook has
     title rows and several sheets, so we search instead of hard-coding).
  3. BERDO does not include the year a building was built, which we need for
     the CBECS age benchmark and the EUI-vs-age chart. So we look up each
     building's Tax Parcel ID in the City of Boston Property Assessment data
     (column YR_BUILT) through the data.boston.gov API.
  4. Saves everything to data/berdo.csv with the ORIGINAL BERDO column names,
     plus two added columns: "Year Built" and "Year Built Source".

The dashboard's loader (src/data_loader.py) then maps and cleans the columns.
"""
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config  # noqa: E402

# data.boston.gov's file storage refuses requests without a normal browser user-agent
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
RAW_DIR = config.DATA_DIR / "raw"


def download(url, dest):
    """Download a file (skips if it is already there)."""
    if dest.exists():
        print(f"Using existing download: {dest.name}")
        return dest
    print(f"Downloading {url}")
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=180) as resp:
        dest.write_bytes(resp.read())
    print(f"Saved {dest.name} ({dest.stat().st_size / 1e6:.1f} MB)")
    return dest


def read_buildings_sheet(xlsx_path):
    """Find the sheet + header row that contain 'BERDO ID' and return it as a DataFrame."""
    book = pd.ExcelFile(xlsx_path)
    for sheet in book.sheet_names:
        preview = book.parse(sheet, header=None, nrows=10)
        for row_idx, row in preview.iterrows():
            if any(str(v).strip().lower() == "berdo id" for v in row.tolist()):
                df = book.parse(sheet, header=row_idx)
                df = df.dropna(subset=[df.columns[0]])  # drop blank rows at the end
                print(f"Found buildings in sheet '{sheet}' (header on row {row_idx + 1}): {len(df)} rows")
                return df
    raise ValueError("No sheet with a 'BERDO ID' column found in the workbook.")


def lookup_year_built(parcel_ids):
    """
    Look up YR_BUILT for a list of 10-digit parcel IDs in the Property Assessment
    dataset, using the CKAN SQL API (only the rows we need are downloaded).
    Matches on PID, and on CM_ID (the 'condo main' parcel for condo buildings).
    Returns {parcel_id: earliest year built}.
    """
    years = {}
    ids = sorted(set(parcel_ids))
    batch_size = 150
    for start in range(0, len(ids), batch_size):
        batch = ids[start:start + batch_size]
        id_list = ",".join(f"'{p}'" for p in batch)
        sql = (f'SELECT "PID","CM_ID","YR_BUILT" FROM "{config.ASSESSMENT_RESOURCE_ID}" '
               f'WHERE "PID" IN ({id_list}) OR "CM_ID" IN ({id_list})')
        url = "https://data.boston.gov/api/3/action/datastore_search_sql?sql=" + urllib.parse.quote(sql)
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=120) as resp:
            records = json.loads(resp.read())["result"]["records"]
        for rec in records:
            try:
                year = int(float(rec["YR_BUILT"]))
            except (TypeError, ValueError):
                continue
            if not 1700 <= year <= 2030:  # 0 or blank means unknown
                continue
            for key in (rec.get("PID"), rec.get("CM_ID")):
                if key in batch:
                    years[key] = min(year, years.get(key, 9999))
        print(f"  year built lookup: {min(start + batch_size, len(ids))}/{len(ids)} parcels")
    return years


def main():
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    xlsx = download(config.BERDO_URL, RAW_DIR / Path(urllib.parse.urlparse(config.BERDO_URL).path).name)
    df = read_buildings_sheet(xlsx)

    # Tax Parcel IDs are 10 digits in the assessment data; Excel drops the leading zero
    parcel_col = next(c for c in df.columns if "tax parcel" in str(c).lower())
    df["_pid"] = (pd.to_numeric(df[parcel_col], errors="coerce")
                  .astype("Int64").astype(str).str.zfill(10))
    valid = df["_pid"].str.fullmatch(r"\d{10}")
    years = lookup_year_built(df.loc[valid, "_pid"].tolist())

    df["Year Built"] = df["_pid"].map(years)
    df["Year Built Source"] = df["Year Built"].notna().map(
        {True: "Boston Property Assessment (YR_BUILT)", False: "not found"})
    df = df.drop(columns="_pid")

    df.to_csv(config.BERDO_FILE, index=False)
    print(f"\nWrote {config.BERDO_FILE} - {len(df)} buildings, "
          f"year built found for {df['Year Built'].notna().sum()}")


if __name__ == "__main__":
    main()
