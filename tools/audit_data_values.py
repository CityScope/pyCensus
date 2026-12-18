"""Audit the VALUES of finished census tables (H3 download tables of a city, or any parquet with global column names) against the global schema.

    python tools/audit_data_values.py <table.parquet> [...] [--max 25]

Checks per column (types from ``census/global_schema.json``; a column not in it is judged by its name ending in ``_share`` / ``_rate``):
  share_range   a share / rate / percentage outside its scale (0-1, 0-100 when its unit is ``%``) -- the usual sign of a numerator and a denominator from different tables or universes
  negative      a count, mean or median below zero
  all_empty     no value at all; constant: one value for every row of a column that should vary
  pair_order    a part larger than its whole (``relative_to`` numerator > denominator) or a sex / age / race part sum above the population
  spike         the largest value is more than 200 times the 99th percentile of a mean / median / density (an outlier from a tiny denominator)
One line per finding, ranked by how many rows are affected; exit code 1 when anything is found.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

SCHEMA = Path(__file__).resolve().parents[1] / "src" / "pycensus" / "census" / "global_schema.json"
PARTS = ("malePopulation", "femalePopulation", "under18Population", "over65Population")
NOT_PART_OF = {"dwellings", "cars", "households", "povertyPopulation"}   # povertyPopulation is the poverty universe (people whose status is determined), not a subset of another count   # per-household quantities (dwellings include empty homes, a household owns several cars): not subsets of their `relative_to` column


# A part is compared with the total of ITS OWN source when the file carries one: the ACS commuting-mode counts belong to the workers of table B08301 (not to the employed residents
# of B23025), the foreign born to the ACS population of the nativity table (not to the 2020 census population: another year and another count).
OWN_TOTAL = {"carCommuters": "acs5_workers", "walkCommuters": "acs5_workers", "publicTransportCommuters": "acs5_workers", "bikeCommuters": "acs5_workers",
             "motorcycleCommuters": "acs5_workers", "foreignBornPopulation": "acs5_nativity_universe"}


def load_schema() -> dict:
    return {f["feature_name"]: f for f in json.loads(SCHEMA.read_text())}


def audit(df: pd.DataFrame, schema: dict) -> list:
    out = []
    n = len(df)
    for c in df.columns:
        if c in ("geometry", "h3", "GEOID", "cell") or not pd.api.types.is_numeric_dtype(df[c]):
            continue
        f = schema.get(c, {})
        t = f.get("type", "share" if re.search(r"(_share|_rate)$", c) else "")
        x = df[c].to_numpy(dtype=float)
        ok = np.isfinite(x)
        if not ok.any():
            out.append((n, c, "all_empty", "no value"))
            continue
        v = x[ok]
        if t in ("share", "percentage", "rate"):
            hi = 100.0 if f.get("unit") == "%" else 1.0
            bad = int(((v > hi * 1.001) | (v < -1e-9)).sum())
            if bad:
                out.append((bad, c, "share_range", f"{bad} of {len(v)} values outside 0-{hi:g}: max {v.max():.3g}, min {v.min():.3g}"))
        elif t in ("count", "mean", "median", "density") and (v < -1e-9).any():
            out.append((int((v < -1e-9).sum()), c, "negative", f"min {v.min():.3g}"))
        if t in ("mean", "median", "density") and len(v) > 50:
            p99 = np.percentile(v, 99)
            if p99 > 0 and v.max() > 200 * p99:
                out.append((int((v > 200 * p99).sum()), c, "spike", f"max {v.max():.3g} vs 99th percentile {p99:.3g}"))
        if len(v) > 50 and np.nanstd(v) == 0 and t in ("count", "mean", "median", "share", "percentage", "rate"):
            out.append((len(v), c, "constant", f"every row {v[0]:.3g}"))
    for c, f in schema.items():
        r = OWN_TOTAL.get(c) if OWN_TOTAL.get(c) in df.columns else f.get("relative_to")
        if c in df.columns and r and r in df.columns and f.get("type") == "count" and c not in NOT_PART_OF:
            a, b = pd.to_numeric(df[c], errors="coerce").to_numpy(float), pd.to_numeric(df[r], errors="coerce").to_numpy(float)
            bad = int((np.isfinite(a) & np.isfinite(b) & (a > b * 1.01 + 1e-6)).sum())
            if bad:
                out.append((bad, c, "pair_order", f"{bad} rows with {c} larger than {r}"))
    if "population" in df.columns:
        pop = pd.to_numeric(df["population"], errors="coerce").to_numpy(float)
        for c in ("malePopulation", "femalePopulation", "under18Population", "over65Population"):
            if c in df.columns:
                a = pd.to_numeric(df[c], errors="coerce").to_numpy(float)
                bad = int((np.isfinite(a) & np.isfinite(pop) & (a > pop * 1.01 + 1e-6)).sum())
                if bad:
                    out.append((bad, c, "pair_order", f"{bad} rows with {c} larger than population"))
    return sorted(out, reverse=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("tables", nargs="+")
    ap.add_argument("--max", type=int, default=25)
    a = ap.parse_args()
    schema = load_schema()
    found = 0
    for p in a.tables:
        df = pd.read_parquet(p)
        res = audit(df, schema)
        print(f"== {p}: {len(df)} rows, {len(df.columns)} columns, {len(res)} findings")
        for bad, c, kind, detail in res[: a.max]:
            print(f"   {kind:12s} {c}: {detail}")
        found += len(res)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
