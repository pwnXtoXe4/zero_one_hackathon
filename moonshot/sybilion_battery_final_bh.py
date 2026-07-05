"""FINAL full-family Benjamini-Hochberg (q=0.10) — iteration 3, after the
Sybilion battery verdict (Exp #3) registered its rows.

Family = every raw p-value in the G4 ledger: E1a-g (7), E2a-x (24),
E3a-l (12), E4a-u (21), E6a-d (4) collected from the bh_family_pvalues
blocks in experiments.jsonl, PLUS the battery rows registered by Exp #3:
  E-SYB-a  primary pooled pointwise CRPS DM vs best pre-committed baseline
           (seasonal_naive_m12), T=24, NW-HAC lag 6 + HLN, one-sided
           (from moonshot/sybilion_battery_scores.json)
  E-SYB-b  secondary per-origin mean-CRPS DM — NOT COMPUTABLE at n=4 with
           h=6 (HLN precondition h < T violated, exactly as pre-documented
           in the exp003 registration) -> NaN (counts toward m, never rejects
           per moonshot/eval.py convention)
Total m = 70.

Writes moonshot/sybilion_battery_final_bh.json (committed).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from moonshot.eval import benjamini_hochberg  # noqa: E402

Q = 0.10


def collect_family() -> dict[str, float]:
    """Collect all registered raw p-values from experiments.jsonl, keyed by row id."""
    fam: dict[str, float] = {}
    for line in (ROOT / "experiments.jsonl").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        for field in ("bh_family_pvalues", "bh_family_rows"):
            pv = row.get(field)
            if not isinstance(pv, dict):
                continue
            for key, val in pv.items():
                if not isinstance(val, (int, float)) or isinstance(val, bool):
                    continue  # descriptive strings etc.
                if key in fam:
                    raise SystemExit(f"duplicate BH row id {key} across jsonl entries")
                fam[key] = float(val)
    return fam


def main() -> None:
    fam = collect_family()

    scores = json.loads((ROOT / "moonshot" / "sybilion_battery_scores.json").read_text())
    best = scores["summary"]["best_baseline"]
    p_primary = scores["summary"]["dm_pooled"][best]["p_one_sided"]
    if "E-SYB-a" not in fam:
        fam["E-SYB-a"] = float(p_primary)
    if "E-SYB-b" not in fam:
        fam["E-SYB-b"] = float("nan")  # secondary DM not computable (h=6 >= T=4)

    keys = sorted(fam)
    pvals = [fam[k] for k in keys]
    reject, p_adj = benjamini_hochberg(pvals, q=Q)

    survivors = [(k, fam[k], float(a)) for k, r, a in zip(keys, reject, p_adj) if r]
    survivors.sort(key=lambda t: t[1])

    out = {
        "q": Q,
        "m": len(keys),
        "battery_rows": {"E-SYB-a": p_primary, "E-SYB-b": None},
        "best_baseline": best,
        "survivors": [
            {"id": k, "p_raw": p, "p_bh_adj": a} for k, p, a in survivors
        ],
        "all_rows": {
            k: {"p_raw": (None if fam[k] != fam[k] else fam[k]),
                "p_bh_adj": float(a), "reject": bool(r)}
            for k, r, a in zip(keys, reject, p_adj)
        },
    }
    (ROOT / "moonshot" / "sybilion_battery_final_bh.json").write_text(
        json.dumps(out, indent=1))

    print(f"FINAL family m={len(keys)}, q={Q}")
    print(f"battery primary row E-SYB-a: p={p_primary:.4f} (vs {best}); "
          f"E-SYB-b: NaN (not computable, pre-documented)")
    print(f"SURVIVORS ({len(survivors)}):")
    for k, p, a in survivors:
        print(f"  {k:8s} p_raw={p:.3e}  p_adj={a:.4f}")
    misses = sorted(((k, v) for k, v in fam.items()
                     if v == v and not out["all_rows"][k]["reject"]),
                    key=lambda t: t[1])[:6]
    print("nearest misses:", ", ".join(f"{k} ({v:.4f})" for k, v in misses))


if __name__ == "__main__":
    main()
