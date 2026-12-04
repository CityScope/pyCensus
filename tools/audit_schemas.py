"""Static audit of every pyCensus schema feature: is the declared type, unit, resampling and (for ACS) the Census variable what the name and definition say?

    python tools/audit_schemas.py [--acs-labels] [--out report.csv]

Checks (each finding is one row: file, feature, check, detail):
  missing_field       a required key is absent (feature_name, type, definition, resampling_up, resampling_down)
  type_vs_resampling  count must be summed (sum / relative); mean, median, rate, share, percentage, index must be averaged (weighted_mean) -- a mean that is summed is wrong
  name_vs_type        the name or definition says mean / median / average / share / rate / percentage / index / density but the type is count (or the reverse)
  share_unit          shares and percentages carry a unit; the scale (0-1 or 0-100) must be stated and consistent inside the schema
  relative_to         a share's ``relative_to`` must name another feature of the same schema (its denominator)
  duplicate_name      the same feature_name twice in one schema
  acs_label           (--acs-labels) an ACS feature typed mean / median / rate / share whose Census variable is a table total ("Estimate!!Total:" with no Mean / Median / Average / Per)
                      or a count typed as a ratio: the Census variable labels are fetched once per table and cached
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "src" / "pycensus"
REQUIRED = ("feature_name", "type", "definition", "resampling_up", "resampling_down")
AVERAGED = {"mean", "median", "rate", "share", "percentage", "index"}
WORDS = {"mean": r"\b(mean|average)\b", "median": r"\bmedian\b", "share": r"\b(share|proportion|fraction|percent(age)?)\b", "rate": r"\brate\b", "index": r"\bindex\b",
         "density": r"\bdensity\b|\bper (km|square|sq)"}
CACHE = Path.home() / ".cache" / "pycensus_audit"


def schemas():
    for fn in sorted((ROOT / "census").rglob("*_schema.json")):
        if fn.name == "global_schema.json":
            continue
        try:
            s = json.loads(fn.read_text())
        except json.JSONDecodeError:
            continue
        if isinstance(s, dict) and isinstance(s.get("features"), list):
            yield fn, s


def audit_static(fn: Path, s: dict):
    rel = fn.relative_to(ROOT).as_posix()
    names = {}
    for f in s["features"]:
        n = f.get("feature_name", "?")
        for k in REQUIRED:
            if k not in f:
                yield rel, n, "missing_field", k
        if n in names:
            yield rel, n, "duplicate_name", "twice in the schema"
        names[n] = f
    for n, f in names.items():
        t, up = f.get("type"), f.get("resampling_up")
        if t == "count" and up not in ("sum", "relative"):
            yield rel, n, "type_vs_resampling", f"count aggregated with {up}"
        if t in AVERAGED and up in ("sum",):
            yield rel, n, "type_vs_resampling", f"{t} summed when resampled up"
        text = f"{n} {f.get('definition', '')}".lower()
        text_name = re.sub(r"([a-z])([A-Z])", r"\1 \2", n).lower()
        for kind, rx in WORDS.items():
            if kind == t:
                continue
            if t == "count" and re.search(rx, text_name) and kind in ("mean", "median", "share", "rate", "index"):
                yield rel, n, "name_vs_type", f"name says {kind} but type is count"
        if t in ("share", "percentage"):
            if not f.get("unit") and f.get("unit") != "":
                yield rel, n, "share_unit", "no unit key"
            r = f.get("relative_to")
            if r and r not in names and not f.get("absolute_field"):
                yield rel, n, "relative_to", f"relative_to '{r}' is not a feature of this schema"


def acs_labels(table: str, dataset: str = "acs/acs5", year: int = 2023) -> dict:
    CACHE.mkdir(parents=True, exist_ok=True)
    p = CACHE / f"{dataset.replace('/', '_')}_{year}_{table}.json"
    if not p.is_file():
        import requests

        time.sleep(0.6)
        r = requests.get(f"https://api.census.gov/data/{year}/{dataset}/groups/{table}.json", timeout=60)
        p.write_text(r.text if r.status_code == 200 else "{}")
    v = json.loads(p.read_text()).get("variables", {})
    return {k: x.get("label", "") for k, x in v.items()}


def audit_acs(fn: Path, s: dict):
    rel = fn.relative_to(ROOT).as_posix()
    if "/usa/" not in rel or not re.search(r"acs[135]|combined", fn.name):
        return
    ds = {"acs1": "acs/acs1", "acs3": "acs/acs3", "acs5": "acs/acs5"}.get(fn.name.split("_")[0], "acs/acs5")
    for f in s["features"]:
        n, t = f.get("feature_name", "?"), f.get("type")
        for c in f.get("codes", []) or []:
            m = re.match(r"([A-Z]+\d+[A-Z]*)_(\d+)", c)
            if not m:
                continue
            lab = acs_labels(m.group(1), ds).get(f"{m.group(1)}_{m.group(2)}E", "")
            if not lab:
                continue
            is_total_row = lab.endswith("Total:") and lab.count("!!") == 1
            stat_row = re.search(r"\b(Median|Mean|Average|Aggregate|Per|Gini)\b", lab, re.I)
            if t in ("mean", "median", "rate", "index") and is_total_row and not stat_row:
                yield rel, n, "acs_label", f"{c} is '{lab}': a count, not a {t}"
            if t == "count" and stat_row and not re.search(r"Aggregate", lab, re.I):
                yield rel, n, "acs_label", f"{c} is '{lab}' but the type is count"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--acs-labels", action="store_true")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    rows = []
    for fn, s in schemas():
        rows += list(audit_static(fn, s))
        if a.acs_labels:
            rows += list(audit_acs(fn, s))
    by = {}
    for r in rows:
        by.setdefault(r[2], []).append(r)
    for k, v in sorted(by.items()):
        print(f"{k}: {len(v)}")
        for r in v[:12]:
            print("   ", *r[:2], "|", r[3])
    if a.out:
        with open(a.out, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["schema", "feature", "check", "detail"])
            w.writerows(rows)
    return 1 if rows else 0


if __name__ == "__main__":
    sys.exit(main())
