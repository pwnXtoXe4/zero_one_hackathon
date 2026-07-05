"""Task D2 — Daily price + driver matrix -> data/moonshot/daily_drivers.parquet

Sources (ALL REAL, provenance in EXPERIMENTS.md):
  (a) EUA daily settlement: data/raw/carbon_emission_futures_data.csv (exchange history 2015-2026)
      validated against data/raw/eua_prices_monthly.json monthly values.
  (b) Yahoo daily chart API (explicit period1/period2 mandatory, UA header needed):
      TTF=F (Dutch TTF gas), MTF=F (Rotterdam coal), BZ=F (Brent), CO2.L (EUA ETC cross-check).
  (c) FRED no-key CSVs: DCOILBRENTEU (Brent Europe USD/bbl), DEXUSEU (USD per EUR).
  (d) ECB SDMX: FM.D.U2.EUR.4F.KR.DFR.LEV (deposit facility rate, %).
  (e) Ember European wholesale electricity daily price CSV (CC-BY-4.0), filtered to Germany.

Join logic: spine = union of *trading* dates (EUA + Yahoo + FRED) restricted to the EUA
futures sample range; calendar series (ECB DFR, Ember power incl. weekends) join onto the
spine without contributing dates. Forward-fill limit = 3 trading rows, EXCEPT ecb_dfr which
is a step-function policy rate and is filled without limit (documented). Final parquet keeps
only rows where the EUA settlement itself is observed (is_eua_trading_day == True); dropped
non-EUA trading dates are counted and reported.

Raw downloads cached under data/moonshot/raw/ (re-run with --refresh to force re-download).

Usage:  python -m moonshot.build_daily_drivers [--refresh] [--offline]
"""
from __future__ import annotations

import argparse
import io
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
RAW_DIR = REPO / "data" / "moonshot" / "raw"
OUT_PARQUET = REPO / "data" / "moonshot" / "daily_drivers.parquet"
OUT_COVERAGE = REPO / "data" / "moonshot" / "daily_drivers_coverage.json"

FUTURES_CSV = REPO / "data" / "raw" / "carbon_emission_futures_data.csv"
MONTHLY_JSON = REPO / "data" / "raw" / "eua_prices_monthly.json"

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) research-script"}

# period1 = 2005-01-01 UTC, period2 = 2026-07-06 UTC (mandated explicit params; range=max
# silently degrades to weekly — RESEARCH_INPUTS.md pitfall #2)
YAHOO_URL = ("https://query1.finance.yahoo.com/v8/finance/chart/{ticker}"
             "?period1=1104537600&period2=1783296000&interval=1d")
YAHOO_TICKERS = {
    "TTF=F": "ttf_gas",       # Dutch TTF natural gas front-month, EUR/MWh
    "MTF=F": "coal_api2",     # Rotterdam coal (API2) futures, USD/t
    "BZ=F": "brent",          # ICE Brent crude front-month, USD/bbl
    "CO2.L": "co2_etc",       # carbon ETC on LSE, EUA cross-check
}
FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}"
FRED_SERIES = {"DCOILBRENTEU": "brent_fred", "DEXUSEU": "fx_usdeur"}
ECB_DFR_URL = ("https://data-api.ecb.europa.eu/service/data/FM/"
               "D.U2.EUR.4F.KR.DFR.LEV?format=csvdata")
EMBER_URL = ("https://files.ember-energy.org/public-downloads/price/outputs/"
             "european_wholesale_electricity_price_data_daily.csv")

FFILL_LIMIT = 3  # max trading rows to forward-fill (per task spec)


def fetch(url: str, dest: Path, refresh: bool, offline: bool, binary: bool = False,
          retries: int = 3) -> bytes:
    """Download with cache. Returns raw bytes."""
    if dest.exists() and not refresh:
        return dest.read_bytes()
    if offline:
        raise FileNotFoundError(f"offline mode and no cache: {dest}")
    import requests
    last_err = None
    for attempt in range(retries):
        try:
            r = requests.get(url, headers=UA, timeout=120)
            r.raise_for_status()
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(r.content)
            return r.content
        except Exception as e:  # noqa: BLE001
            last_err = e
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"failed to fetch {url}: {last_err}")


# ---------------------------------------------------------------- (a) EUA futures
def load_eua_futures() -> pd.DataFrame:
    df = pd.read_csv(FUTURES_CSV, encoding="utf-8-sig")
    df["date"] = pd.to_datetime(df["Date"], format="%m/%d/%Y")
    for col in ["Price", "Open", "High", "Low"]:
        df[col] = pd.to_numeric(df[col].astype(str).str.replace(",", ""), errors="coerce")

    def vol_to_num(v):
        if not isinstance(v, str) or v.strip() in ("", "-"):
            return np.nan
        v = v.strip()
        mult = 1.0
        if v.endswith("K"):
            mult, v = 1e3, v[:-1]
        elif v.endswith("M"):
            mult, v = 1e6, v[:-1]
        try:
            return float(v) * mult
        except ValueError:
            return np.nan

    df["volume"] = df["Vol."].map(vol_to_num)
    out = (df[["date", "Price", "Open", "High", "Low", "volume"]]
           .rename(columns={"Price": "eua_settle", "Open": "eua_open",
                            "High": "eua_high", "Low": "eua_low", "volume": "eua_volume"})
           .sort_values("date").drop_duplicates("date").set_index("date"))
    return out


def validate_eua_vs_monthly(eua: pd.DataFrame) -> dict:
    monthly = json.loads(MONTHLY_JSON.read_text())
    ref = pd.Series({pd.Timestamp(k): v for k, v in monthly.items()}).sort_index()
    daily_mm = eua["eua_settle"].resample("MS").mean()
    daily_mc = eua["eua_settle"].resample("MS").last()  # month close, for comparison
    common = ref.index.intersection(daily_mm.index)
    rel_mean = ((daily_mm[common] - ref[common]).abs() / ref[common])
    rel_close = ((daily_mc[common] - ref[common]).abs() / ref[common])
    worst = rel_mean.sort_values(ascending=False).head(5)
    return {
        "overlap_months": int(len(common)),
        "ref_months_total": int(len(ref)),
        "median_absrel_diff_vs_monthly_mean": round(float(rel_mean.median()), 4),
        "max_absrel_diff_vs_monthly_mean": round(float(rel_mean.max()), 4),
        "median_absrel_diff_vs_month_close": round(float(rel_close.median()), 4),
        "worst5_months_vs_mean": {str(k.date()): round(float(v), 4) for k, v in worst.items()},
    }


def eua_gap_report(eua: pd.DataFrame) -> dict:
    idx = eua.index
    bdays = pd.bdate_range(idx.min(), idx.max())
    missing_bdays = bdays.difference(idx)
    diffs = idx.to_series().diff().dt.days.dropna()
    big = diffs[diffs > 4]  # > long weekend
    return {
        "first": str(idx.min().date()), "last": str(idx.max().date()),
        "rows": int(len(idx)),
        "weekday_rows": int((idx.dayofweek < 5).sum()),
        "missing_business_days": int(len(missing_bdays)),
        "gaps_gt_4_calendar_days": {str(d.date()): int(g) for d, g in big.items()},
    }


# ---------------------------------------------------------------- (b) Yahoo
def load_yahoo(ticker: str, prefix: str, refresh: bool, offline: bool) -> pd.DataFrame:
    safe = ticker.replace("=", "_").replace(".", "_")
    raw = fetch(YAHOO_URL.format(ticker=ticker), RAW_DIR / f"yahoo_{safe}.json",
                refresh, offline)
    payload = json.loads(raw)
    result = payload["chart"]["result"][0]
    meta = result["meta"]
    tz = meta.get("exchangeTimezoneName", "UTC")
    ts = result["timestamp"]
    quote = result["indicators"]["quote"][0]
    adj = result["indicators"].get("adjclose", [{}])[0].get("adjclose")
    dates = (pd.to_datetime(ts, unit="s", utc=True).tz_convert(tz).normalize()
             .tz_localize(None))
    df = pd.DataFrame({
        f"{prefix}_close": quote["close"],
        f"{prefix}_volume": quote.get("volume"),
    }, index=dates)
    if adj is not None:
        df[f"{prefix}_close"] = pd.Series(adj, index=dates).combine_first(
            df[f"{prefix}_close"])
    df = df[~df.index.duplicated(keep="last")].sort_index()
    df = df.dropna(subset=[f"{prefix}_close"])
    # sanity: daily interval really daily (pitfall: silent weekly degradation)
    med_step = df.index.to_series().diff().dt.days.median()
    if med_step and med_step > 4:
        raise RuntimeError(f"{ticker}: median step {med_step}d — got non-daily data")
    return df[[f"{prefix}_close"]]


# ---------------------------------------------------------------- (c) FRED
def load_fred(sid: str, col: str, refresh: bool, offline: bool) -> pd.DataFrame:
    raw = fetch(FRED_URL.format(sid=sid), RAW_DIR / f"fred_{sid}.csv", refresh, offline)
    df = pd.read_csv(io.BytesIO(raw), na_values=["."])
    date_col = df.columns[0]  # 'observation_date' (new) or 'DATE' (old)
    df["date"] = pd.to_datetime(df[date_col])
    return (df.rename(columns={sid: col})[["date", col]]
            .dropna().set_index("date").sort_index())


# ---------------------------------------------------------------- (d) ECB DFR
def load_ecb_dfr(refresh: bool, offline: bool) -> pd.DataFrame:
    raw = fetch(ECB_DFR_URL, RAW_DIR / "ecb_dfr.csv", refresh, offline)
    df = pd.read_csv(io.BytesIO(raw))
    df["date"] = pd.to_datetime(df["TIME_PERIOD"])
    return (df.rename(columns={"OBS_VALUE": "ecb_dfr"})[["date", "ecb_dfr"]]
            .dropna().set_index("date").sort_index())


# ---------------------------------------------------------------- (e) Ember power
def load_ember_de(refresh: bool, offline: bool) -> pd.DataFrame:
    raw = fetch(EMBER_URL, RAW_DIR / "ember_daily_prices.csv", refresh, offline)
    df = pd.read_csv(io.BytesIO(raw))
    # expected columns: Country, ISO3 Code, Date, Price (EUR/MWhe)
    cols = {c.lower().strip(): c for c in df.columns}
    country_col = cols.get("country") or df.columns[0]
    date_col = next(c for c in df.columns if "date" in c.lower())
    price_col = next(c for c in df.columns if "price" in c.lower())
    de = df[df[country_col].astype(str).str.strip() == "Germany"].copy()
    if de.empty:
        iso_col = next(c for c in df.columns if "iso" in c.lower())
        de = df[df[iso_col].astype(str).str.strip() == "DEU"].copy()
    de["date"] = pd.to_datetime(de[date_col])
    return (de.rename(columns={price_col: "power_de"})[["date", "power_de"]]
            .dropna().set_index("date").sort_index())


# ---------------------------------------------------------------- build
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true", help="force re-download")
    ap.add_argument("--offline", action="store_true", help="cache only, no network")
    args = ap.parse_args()

    eua = load_eua_futures()
    val = validate_eua_vs_monthly(eua)
    gaps = eua_gap_report(eua)
    print("EUA validation vs data/raw/eua_prices_monthly.json:",
          json.dumps(val, indent=2))
    print("EUA gap report:", json.dumps(gaps, indent=2))

    frames: dict[str, pd.DataFrame] = {"eua": eua}
    for ticker, prefix in YAHOO_TICKERS.items():
        frames[prefix] = load_yahoo(ticker, prefix, args.refresh, args.offline)
        print(f"yahoo {ticker:7s} -> {prefix:12s} rows={len(frames[prefix]):5d} "
              f"span={frames[prefix].index.min().date()}..{frames[prefix].index.max().date()}")
    for sid, col in FRED_SERIES.items():
        frames[col] = load_fred(sid, col, args.refresh, args.offline)
        print(f"fred  {sid:12s} -> {col:12s} rows={len(frames[col]):5d} "
              f"span={frames[col].index.min().date()}..{frames[col].index.max().date()}")
    frames["ecb_dfr"] = load_ecb_dfr(args.refresh, args.offline)
    print(f"ecb   DFR rows={len(frames['ecb_dfr'])} "
          f"span={frames['ecb_dfr'].index.min().date()}..{frames['ecb_dfr'].index.max().date()}")
    frames["power_de"] = load_ember_de(args.refresh, args.offline)
    print(f"ember DE  rows={len(frames['power_de'])} "
          f"span={frames['power_de'].index.min().date()}..{frames['power_de'].index.max().date()}")

    lo, hi = eua.index.min(), eua.index.max()

    # spine: union of TRADING dates (EUA + Yahoo + FRED), clipped to EUA sample range.
    trading_sources = ["eua", "ttf_gas", "coal_api2", "brent", "co2_etc",
                       "brent_fred", "fx_usdeur"]
    spine = pd.DatetimeIndex(sorted(set().union(
        *[frames[k].index for k in trading_sources]))).sort_values()
    spine = spine[(spine >= lo) & (spine <= hi)]

    mat = pd.DataFrame(index=spine)
    for k, f in frames.items():
        mat = mat.join(f, how="left")

    coverage_raw = {c: int(mat[c].notna().sum()) for c in mat.columns}

    # forward-fill: limit 3 trading rows everywhere except the policy rate
    step_cols = ["ecb_dfr"]
    ff_cols = [c for c in mat.columns if c not in step_cols]
    mat[ff_cols] = mat[ff_cols].ffill(limit=FFILL_LIMIT)
    mat[step_cols] = mat[step_cols].ffill()  # step function, unlimited (documented)

    mat["is_eua_trading_day"] = mat.index.isin(eua.index)

    n_spine = len(mat)
    n_dropped_non_eua = int((~mat["is_eua_trading_day"]).sum())
    final = mat[mat["is_eua_trading_day"]].drop(columns=["is_eua_trading_day"]).copy()
    final["eua_logret"] = np.log(final["eua_settle"]).diff()

    coverage_final = {c: {"nonnull": int(final[c].notna().sum()),
                          "pct": round(float(final[c].notna().mean()) * 100, 1),
                          "first": str(final[c].first_valid_index().date())
                          if final[c].first_valid_index() is not None else None}
                      for c in final.columns}

    OUT_PARQUET.parent.mkdir(parents=True, exist_ok=True)
    final.to_parquet(OUT_PARQUET)

    report = {
        "built_utc": pd.Timestamp.utcnow().isoformat(),
        "rows_final": int(len(final)),
        "spine_rows_union_trading": n_spine,
        "dropped_non_eua_trading_dates": n_dropped_non_eua,
        "span": [str(final.index.min().date()), str(final.index.max().date())],
        "ffill_limit_rows": FFILL_LIMIT,
        "ffill_exception": "ecb_dfr filled without limit (step-function policy rate)",
        "eua_validation_vs_monthly_json": val,
        "eua_gap_report": gaps,
        "coverage_raw_prejoin_nonnull_on_spine": coverage_raw,
        "coverage_final_after_ffill": coverage_final,
    }
    OUT_COVERAGE.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    print(f"\nwrote {OUT_PARQUET} ({len(final)} rows x {final.shape[1]} cols)")


if __name__ == "__main__":
    sys.exit(main())
