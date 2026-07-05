"""D1 — Build data/moonshot/auction_panel.parquet from EEX primary-market auction reports.

Sources (all REAL, EEX public auction reports):
  - Local (pre-existing in repo): data/moonshot/eex_auction_{2023..2026}.xlsx
  - Downloaded 2026-07-05 from
    https://public.eex-group.com/eex/eua-auction-report/emission-spot-primary-market-auction-report-{YEAR}-data.xlsx
    (2020-2022; .xls for 2017-2019): data/moonshot/eex_auction_{2017..2022}.{xls,xlsx}

Sheet 'Primary Market Auction', header row 6 (pandas header=5).
EUA auctions only: Contract == 'T3PA' (excludes EAA3 = EUAA aviation).
Cancelled auctions (Status == 'cancelled', 2020/2022 only) are dropped.

Output columns:
  date, auction_name, clearing_price, min_bid, max_bid, mean_bid, median_bid,
  volume, total_bids, n_bidders, cover_ratio (=total_bids/volume),
  bid_dispersion (=max_bid-min_bid), skew (=mean_bid-median_bid)

Usage:  python scripts/build_auction_panel.py
"""
from __future__ import annotations

import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore", category=UserWarning)

ROOT = Path(__file__).resolve().parents[1]
MOONSHOT = ROOT / "data" / "moonshot"
OUT = MOONSHOT / "auction_panel.parquet"

YEARS = list(range(2017, 2027))
SHEET = "Primary Market Auction"
HEADER_ROW = 5  # Excel row 6, 0-indexed 5

# Column matching by prefix — the euro sign in headers is encoding-mangled
# ("Auction Price �/tCO2" etc.), so exact-match on the full name is fragile.
PREFIX_MAP = {
    "Auction Price": "clearing_price",
    "Minimum Bid": "min_bid",
    "Maximum Bid": "max_bid",
    "Mean": "mean_bid",
    "Median": "median_bid",
    "Auction Volume tCO2": "volume",
    "Total Amount of Bids": "total_bids",
    "Total Number of Bidders": "n_bidders",
    "Cover Ratio": "file_cover_ratio",  # kept only for cross-validation
}


def _map_columns(cols: list[str]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for prefix, target in PREFIX_MAP.items():
        candidates = [
            c for c in cols
            if str(c).strip().startswith(prefix) and target not in mapping.values()
        ]
        # 'Mean'/'Median' prefixes must not swallow other columns; take shortest match
        candidates.sort(key=lambda c: len(str(c)))
        if not candidates:
            raise KeyError(f"no column starting with {prefix!r} in {cols}")
        mapping[str(candidates[0])] = target
    return mapping


def load_year(year: int) -> pd.DataFrame:
    ext = "xls" if year < 2020 else "xlsx"
    path = MOONSHOT / f"eex_auction_{year}.{ext}"
    df = pd.read_excel(path, sheet_name=SHEET, header=HEADER_ROW)
    df.columns = [str(c).strip() for c in df.columns]

    n_raw = len(df)
    # EUA only (T3PA); EAA3 = EUAA aviation allowances
    df = df[df["Contract"] == "T3PA"].copy()
    n_eua = len(df)
    # Drop cancelled auctions (Status column exists 2020+)
    n_cancelled = 0
    if "Status" in df.columns:
        n_cancelled = int((df["Status"].str.lower() != "successful").sum())
        df = df[df["Status"].str.lower() == "successful"]

    mapping = _map_columns(list(df.columns))
    df = df.rename(columns=mapping)

    out = pd.DataFrame(
        {
            "date": pd.to_datetime(df["Date"]).dt.normalize(),
            "auction_name": df["Auction Name"].astype(str).str.strip(),
            "clearing_price": pd.to_numeric(df["clearing_price"], errors="coerce"),
            "min_bid": pd.to_numeric(df["min_bid"], errors="coerce"),
            "max_bid": pd.to_numeric(df["max_bid"], errors="coerce"),
            "mean_bid": pd.to_numeric(df["mean_bid"], errors="coerce"),
            "median_bid": pd.to_numeric(df["median_bid"], errors="coerce"),
            "volume": pd.to_numeric(df["volume"], errors="coerce"),
            "total_bids": pd.to_numeric(df["total_bids"], errors="coerce"),
            "n_bidders": pd.to_numeric(df["n_bidders"], errors="coerce"),
            "file_cover_ratio": pd.to_numeric(df["file_cover_ratio"], errors="coerce"),
        }
    )
    out["cover_ratio"] = out["total_bids"] / out["volume"]
    out["bid_dispersion"] = out["max_bid"] - out["min_bid"]
    out["skew"] = out["mean_bid"] - out["median_bid"]
    out["source_file"] = path.name
    print(
        f"{year}: raw={n_raw} T3PA(EUA)={n_eua} cancelled_dropped={n_cancelled} "
        f"kept={len(out)}"
    )
    return out


def main() -> int:
    frames = [load_year(y) for y in YEARS]
    panel = pd.concat(frames, ignore_index=True).sort_values(
        ["date", "auction_name"], kind="mergesort"
    ).reset_index(drop=True)

    # ---------- validation ----------
    errors: list[str] = []

    # 1. no NaN in clearing_price (or any core numeric field)
    for col in [
        "clearing_price", "min_bid", "max_bid", "mean_bid", "median_bid",
        "volume", "total_bids", "n_bidders",
    ]:
        n_nan = int(panel[col].isna().sum())
        if n_nan:
            errors.append(f"{n_nan} NaN in {col}")

    # 2. duplicates: same date + auction name must not repeat
    dups = panel.duplicated(subset=["date", "auction_name"]).sum()
    if dups:
        errors.append(f"{dups} duplicate (date, auction_name) rows")

    # 3. cover_ratio consistent with EEX's own Cover Ratio column (rounded to 2dp)
    cr_diff = (panel["cover_ratio"] - panel["file_cover_ratio"]).abs()
    n_bad_cr = int((cr_diff > 0.006).sum())  # file column is rounded to 2 decimals
    if n_bad_cr:
        errors.append(
            f"{n_bad_cr} rows where computed cover_ratio deviates >0.006 "
            f"from EEX 'Cover Ratio' column (max diff {cr_diff.max():.4f})"
        )

    # 4. sanity ranges
    if not ((panel["clearing_price"] > 0) & (panel["clearing_price"] < 200)).all():
        errors.append("clearing_price outside (0, 200)")
    if not (panel["min_bid"] <= panel["clearing_price"]).all():
        errors.append("min_bid > clearing_price somewhere")
    if not (panel["max_bid"] >= panel["clearing_price"]).all():
        errors.append("max_bid < clearing_price somewhere")

    # 5. per-year counts (all venues vs EU-venue-only)
    yr = panel["date"].dt.year
    per_year = panel.groupby(yr).size()
    # EU common-auction venue: "Auction N. Period CAP2-EU" (pre-2021) or
    # "Auction N. Period CAP3 EU" (2021+)
    eu_only = panel[panel["auction_name"].str.contains(r"CAP\d[- ]EU$", regex=True)]
    per_year_eu = eu_only.groupby(eu_only["date"].dt.year).size()
    counts = pd.DataFrame({"all_venues": per_year, "eu_venue_only": per_year_eu}).fillna(0).astype(int)
    print("\nPer-year EUA auction counts:")
    print(counts.to_string())

    # spot checks — two known auctions vs raw file values
    checks = [
        # (date, name_substr, expected clearing price read from raw 2023 file above)
        ("2023-12-18", "CAP3 EU", {"clearing_price": 66.49, "volume": 3041500,
                                    "total_bids": 4527000, "n_bidders": 17}),
        ("2023-12-15", "Period DE", {"clearing_price": 66.60, "volume": 2151000,
                                      "total_bids": 3461000, "n_bidders": 17}),
    ]
    for dstr, sub, exp in checks:
        row = panel[(panel["date"] == dstr) & panel["auction_name"].str.contains(sub)]
        if len(row) != 1:
            errors.append(f"spot-check {dstr} {sub}: {len(row)} rows found")
            continue
        r = row.iloc[0]
        for k, v in exp.items():
            if abs(float(r[k]) - v) > 1e-9:
                errors.append(f"spot-check {dstr} {sub}: {k}={r[k]} expected {v}")

    if errors:
        print("\nVALIDATION FAILED:")
        for e in errors:
            print(" -", e)
        return 1

    panel = panel.drop(columns=["file_cover_ratio"])
    panel.to_parquet(OUT, index=False)
    print(f"\nOK -> {OUT}  rows={len(panel)}  "
          f"span {panel['date'].min().date()}..{panel['date'].max().date()}")
    print(panel.dtypes.to_string())
    return 0


if __name__ == "__main__":
    sys.exit(main())
