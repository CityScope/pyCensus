"""Write ``native_level`` and ``resolution_class`` into every feature of every census schema (from ``reference/native_resolution.json``).

    python tools/label_resolution.py           # label (idempotent; keeps a native_level a feature already has)
    python tools/label_resolution.py --check   # exit 1 if a feature has no label or an unknown level

``native_level``: the level the source publishes the number at (finer levels are resampled, so they carry no extra information).
``resolution_class``: very_high / high / medium / low / very_low from the typical area of one unit of that level; use it to decide what a column may be used for.
Features of an ACS table the API publishes only for tracts (``acs_tract_only_tables``) are labelled ``tract`` whatever their schema's default is.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "src" / "pycensus"
REF = json.loads((ROOT / "reference" / "native_resolution.json").read_text())
CLASSES, DEFAULTS, TRACT_TABLES = REF["level_classes"], REF["schema_default_native_level"], set(REF["acs_tract_only_tables"])
OVERRIDES = REF.get("feature_overrides", {})   # by feature name (derived features without a source)
REGEX = [(re.compile(a), b) for a, b in REF.get("feature_regex_overrides", [])]   # by feature name pattern (the US presidential / Senate votes are placed on voting districts)


def key_of(fn: Path) -> str:
    rel = fn.relative_to(ROOT / "census").as_posix().replace("countries/", "").replace("/schema/", "/")
    return rel


def label(fn: Path, s: dict, write: bool) -> list:
    problems = []
    k = key_of(fn)
    for f in s.get("features", []):
        src_key = k
        if k == "usa/combined_schema.json":   # one entry per source schema
            src_key = f"usa/{f.get('source', 'acs5')}_schema.json"
        rx = next((b for a, b in REGEX if a.search(f.get("feature_name", ""))), None)
        lvl = rx or f.get("native_level") or OVERRIDES.get(f.get("feature_name")) or DEFAULTS.get(src_key)
        tables = {m.group(1) for c in f.get("codes", []) or [] for m in [re.match(r"([A-Z]+\d+[A-Z]*)_", c)] if m}
        if src_key.startswith("usa/acs") and tables & TRACT_TABLES and not f.get("native_level"):
            lvl = "tract"
        if lvl not in CLASSES:
            problems.append((k, f.get("feature_name"), f"unknown native level {lvl!r}"))
            continue
        if write:
            f["native_level"], f["resolution_class"] = lvl, CLASSES[lvl]
        elif f.get("native_level") != lvl or f.get("resolution_class") != CLASSES[lvl]:
            problems.append((k, f.get("feature_name"), f"not labelled ({lvl}, {CLASSES[lvl]})"))
    return problems


def main() -> int:
    check = "--check" in sys.argv
    problems, n = [], 0
    for fn in sorted((ROOT / "census").rglob("*_schema.json")):
        if fn.name == "global_schema.json":
            continue
        s = json.loads(fn.read_text())
        if not isinstance(s, dict) or "features" not in s:
            continue
        problems += label(fn, s, write=not check)
        n += len(s["features"])
        if not check:
            fn.write_text(json.dumps(s, indent=2, ensure_ascii=False) + "\n")
    print(f"{n} features;", f"{len(problems)} problems")
    for p in problems[:20]:
        print("  ", *p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
