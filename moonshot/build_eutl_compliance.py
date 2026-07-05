"""Task D3 — REAL EUTL installation-level compliance data
        -> data/moonshot/eutl_compliance.parquet

Replaces the synthetic Climate-TRACE seasonal panel for the WHAT-volume axis.

Sources (ALL REAL, provenance in EXPERIMENTS.md):
  (a) EUTL (EU Transaction Log, Union Registry) installation-level data, parsed and
      published by euets.info (J. Abrell, github.com/jabrell/eutl_scraper). Direct S3
      download (link mined from the euets.info /download page markdown):
        https://euets-info-public.s3.eu-central-1.amazonaws.com/eutl_2024_202410.zip
      Corresponds to EUTL version 15.1.3EUTLP03-10-2024 (Oct 2024 snapshot):
      verified emissions 2005-2023, free allocation 2005-2025.
  (b) Cross-check: EEA "EU ETS data viewer" database (aggregated country x activity x
      year, straight from the Union Registry), Apr 2026 release, 2005-2025:
        https://sdi.eea.europa.eu/datashare/s/sptXqwkQr5g7Bp5 (Nextcloud public share)
        file: ETS_Database_April_2026.xlsx
      EUTL stationary verified-emission sums per country/year must match EEA
      "2. Verified emissions" (code 20-99) within TOLERANCE for DE/AT 2013-2023.

Output schema (one row per installation x compliance year, EU-ETS only, 2005-2025):
  installation_id, year, verified_emissions, free_allocation, sector, country
  + allocated_total, allocated_new_entrance, allocated_10c, surrendered, balance,
    phase, activity_id, nace_id, installation_name, is_aircraft, is_maritime

Raw downloads cached under data/moonshot/raw/ (zip is 59 MB -> NOT committed; the
script re-downloads it when missing, --offline to forbid network).

Usage:  python -m moonshot.build_eutl_compliance [--offline]
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import sys
import urllib.request
import zipfile
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[1]
RAW_DIR = REPO / "data" / "moonshot" / "raw"
RAW_ZIP = RAW_DIR / "eutl_2024_202410.zip"
EEA_XLSX = RAW_DIR / "ETS_Database_April_2026.xlsx"
OUT_PARQUET = REPO / "data" / "moonshot" / "eutl_compliance.parquet"
OUT_REPORT = REPO / "data" / "moonshot" / "eutl_compliance_validation.json"

ZIP_URL = "https://euets-info-public.s3.eu-central-1.amazonaws.com/eutl_2024_202410.zip"
# EEA SDI datashare = Nextcloud public share; token acts as HTTP basic-auth user.
EEA_SHARE_TOKEN = "sptXqwkQr5g7Bp5"
EEA_URL = ("https://sdi.eea.europa.eu/datashare/public.php/webdav/"
           "eea_t_eu-emission-trading-scheme_p_2005-2025_v01_r00/"
           "ETS_Database_April_2026.xlsx")

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) research-script"
LAST_YEAR = 2025          # last year with any real values (free allocation)
TOLERANCE = 0.02          # max relative deviation vs EEA aggregate, DE/AT 2013-2023
CHECK_YEARS = range(2013, 2024)
CHECK_COUNTRIES = ("DE", "AT")


def _download(url: str, dest: Path, offline: bool, auth_user: str | None = None) -> None:
    if dest.exists():
        return
    if offline:
        sys.exit(f"--offline set but {dest} is missing (source: {url})")
    print(f"downloading {url} -> {dest}")
    headers = {"User-Agent": UA}
    if auth_user is not None:
        headers["Authorization"] = "Basic " + base64.b64encode(
            f"{auth_user}:".encode()).decode()
    req = urllib.request.Request(url, headers=headers)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(req, timeout=600) as resp:
        dest.write_bytes(resp.read())
    print(f"  {dest.stat().st_size:,} bytes")


def build(offline: bool) -> None:
    _download(ZIP_URL, RAW_ZIP, offline)
    _download(EEA_URL, EEA_XLSX, offline, auth_user=EEA_SHARE_TOKEN)

    z = zipfile.ZipFile(RAW_ZIP)
    compliance = pd.read_csv(io.BytesIO(z.read("compliance.csv")), low_memory=False)
    installation = pd.read_csv(io.BytesIO(z.read("installation.csv")), low_memory=False)
    activity = pd.read_csv(io.BytesIO(z.read("activity_type.csv")))

    # --- EU-ETS rows only (drop Swiss ETS mirror rows + Effort Sharing), real years only
    c = compliance[compliance["reportedInSystem_id"] == "euets"].copy()
    c = c[c["year"].between(2005, LAST_YEAR)]

    inst = installation.rename(columns={"id": "installation_id"})
    # registry_id == installation_id prefix (verified 0 mismatches in the Oct-2024 dump)
    inst = inst[["installation_id", "name", "registry_id", "activity_id", "nace_id",
                 "isAircraftOperator", "isMaritimeOperator"]]
    act = activity.rename(columns={"id": "activity_id", "description": "sector"})
    inst = inst.merge(act, on="activity_id", how="left", validate="m:1")

    df = c.merge(inst, on="installation_id", how="left", validate="m:1")
    missing_inst = df["registry_id"].isna().sum()

    out = pd.DataFrame({
        "installation_id": df["installation_id"],
        "year": df["year"].astype("int16"),
        "verified_emissions": df["verified"],
        "free_allocation": df["allocatedFree"],
        "sector": df["sector"],
        "country": df["registry_id"],
        "allocated_total": df["allocatedTotal"],
        "allocated_new_entrance": df["allocatedNewEntrance"],
        "allocated_10c": df["allocated10c"],
        "surrendered": df["surrendered"],
        "balance": df["balance"],
        "phase": df["euetsPhase"],
        "activity_id": df["activity_id"].astype("Int16"),
        "nace_id": df["nace_id"],
        "installation_name": df["name"],
        "is_aircraft": df["isAircraftOperator"].eq(True),
        "is_maritime": df["isMaritimeOperator"].eq(True),
    }).sort_values(["country", "installation_id", "year"]).reset_index(drop=True)

    # --- validation 1: DE/AT present at installation level
    n_de = out.loc[out["country"] == "DE", "installation_id"].nunique()
    n_at = out.loc[out["country"] == "AT", "installation_id"].nunique()
    assert n_de > 1000, f"expected >1000 DE installations, got {n_de}"
    assert n_at > 150, f"expected >150 AT installations, got {n_at}"

    # --- validation 2: stationary verified sums vs EEA aggregate (independent source)
    eea = pd.read_excel(EEA_XLSX)
    eea_ver = eea[(eea["citl_information"] == "2. Verified emissions")
                  & (eea["main_activity_code"] == "20-99")]  # 20-99 = all stationary
    stationary = out[~out["is_aircraft"] & ~out["is_maritime"]]
    eutl_sums = (stationary.groupby(["country", "year"])["verified_emissions"]
                 .sum().rename("eutl"))
    checks, worst = [], 0.0
    for cc in CHECK_COUNTRIES:
        for yr in CHECK_YEARS:
            eea_val = eea_ver.loc[(eea_ver["country_code"] == cc)
                                  & (eea_ver["year"] == yr), "value"]
            if eea_val.empty or pd.isna(eea_val.iloc[0]):
                continue
            ref = float(eea_val.iloc[0])
            got = float(eutl_sums.get((cc, yr), float("nan")))
            dev = abs(got - ref) / ref
            worst = max(worst, dev)
            checks.append({"country": cc, "year": int(yr), "eea": ref,
                           "eutl": got, "rel_dev": round(dev, 5)})
    assert checks, "EEA cross-check produced no comparable cells"
    assert worst < TOLERANCE, (
        f"EUTL vs EEA stationary verified emissions deviate {worst:.2%} "
        f"(tolerance {TOLERANCE:.0%}) — see {OUT_REPORT}")

    OUT_PARQUET.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(OUT_PARQUET, index=False)

    ver_years = sorted(out.loc[out["verified_emissions"].notna(), "year"].unique().tolist())
    alloc_years = sorted(out.loc[out["free_allocation"].notna()
                                 & (out["free_allocation"] > 0), "year"].unique().tolist())
    report = {
        "source_zip": ZIP_URL,
        "eutl_version": "15.1.3EUTLP03-10-2024 (Oct 2024 snapshot via euets.info)",
        "crosscheck_file": EEA_URL,
        "rows": int(len(out)),
        "installations": int(out["installation_id"].nunique()),
        "installations_DE": int(n_de),
        "installations_AT": int(n_at),
        "verified_years": [int(ver_years[0]), int(ver_years[-1])],
        "free_allocation_years": [int(alloc_years[0]), int(alloc_years[-1])],
        "rows_without_installation_meta": int(missing_inst),
        "eea_crosscheck_worst_rel_dev": round(worst, 5),
        "eea_crosscheck_cells": checks,
    }
    OUT_REPORT.write_text(json.dumps(report, indent=2))

    print(f"wrote {OUT_PARQUET} — {len(out):,} rows, "
          f"{out['installation_id'].nunique():,} installations "
          f"(DE {n_de:,} / AT {n_at})")
    print(f"verified emissions {ver_years[0]}-{ver_years[-1]}, "
          f"free allocation {alloc_years[0]}-{alloc_years[-1]}")
    print(f"EEA cross-check worst deviation {worst:.3%} over "
          f"{len(checks)} country-years -> {OUT_REPORT}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true",
                    help="never touch the network; fail if raw files missing")
    build(ap.parse_args().offline)
