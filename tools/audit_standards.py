"""Audit of every source of the package against the standards of docs/CONTRIBUTING_SOURCES.md, SCHEMAS.md, TRANSPORT_SOURCES.md and COLUMN_NAMES.md.

    python tools/audit_standards.py                  # a summary per check
    python tools/audit_standards.py --details        # every finding
    python tools/audit_standards.py --csv out.csv    # every finding as a table (file, source, check, detail)

Checks (a *source* is a folder with a downloader ``schema.json``; a *group* has ``"level": "group"``):

  layout_path        the source is at ``<domain>/<topic>/regions/<country>/[<subregion>]/<source>`` or ``<domain>/<topic>/worldwide/<source>``
  layout_groups      a group ``schema.json`` exists at every level between the topic and the source
  layout_init        the source folder has an ``__init__.py``
  src_identity       ``country``, ``source`` and a name (``full_name`` / ``name``) are in the source schema
  src_url            the schema names where the data come from (``source_url`` / ``url``)
  src_license        the schema names the licence (``license``)
  src_docstring      the loader / ``__init__`` module docstring exists and mentions the source URL
  col_required       every column has ``feature_name``, ``original_name``, ``definition``, ``type``, ``measurement``, ``data_type``
  col_unit           every column has a ``unit`` (an empty string is allowed for counts)
  col_resampling     every column of a census source has ``resampling_up`` and ``resampling_down``
  col_duplicate      a ``feature_name`` appears twice in one schema
  data_type          ``data_type`` is real / survey / model and agrees with ``measurement`` (count->real, estimate->survey, model->model); ``derived_from`` names exist
  share_universe     a column with a relative suffix (``_share``, ``_rate``, ``_per_<unit>`` including ``_per_km2`` and ``_per_builtm2``: the package made it relative to something) has ``relative_to`` naming
                     its universe, a column of the same schema; a source-provided ``...Share...`` column has none
  legacy_suffix      a column named with the older ``_density`` (the standard is ``_per_km2``: per square kilometre)
  count_flag         every column has ``count`` (true: a count of things that add up; false: median income, a mean, an index, a share a source provides, every derived
                     column) and it agrees with ``type`` and the suffix (docs/COLUMN_NAMES.md section 7, the resampling procedure)
  children_dangling  a group ``children`` entry names a folder or a column that does not exist
  no_equivalent      columns whose common name groups them with no column of another source (information; the same list as the figure)
  tests              no test file mentions the source folder name
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

PKG = Path(__file__).resolve().parents[1] / "src" / "pycensus"
TESTS = Path(__file__).resolve().parents[1] / "tests"
DOMAINS = ("geometry", "demography", "society", "economy", "transport", "land")
MEASURE_TYPE = {"count": "real", "estimate": "survey", "model": "model"}
REQUIRED_COL = ("feature_name", "original_name", "definition", "type", "measurement", "data_type")
RELATIVE = re.compile(r"_(share|rate|per_[a-z0-9]+)(_|$)")   # the package made the column relative to something: it names its universe (relative_to)
OWN_SHARE = re.compile(r"Share")
LEGACY_DENSITY = re.compile(r"(^|_)density(_|$)")   # the older spelling of _per_km2


def read(f: Path):
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def is_group(j) -> bool:
    return isinstance(j, dict) and j.get("level") == "group"


def columns(j) -> list:
    if isinstance(j, dict) and isinstance(j.get("features"), list):
        return [c for c in j["features"] if isinstance(c, dict)]
    return []


def names(j) -> set:
    """Column names of a source schema in either format: ``features`` (a list with metadata) or ``fields`` (cadaster sources: a dict name -> how it is obtained)."""
    if isinstance(j, dict) and isinstance(j.get("fields"), dict):
        return set(j["fields"])
    return {c.get("feature_name") for c in columns(j)}


def sources() -> list:
    out = []
    for dom in DOMAINS:
        for f in sorted((PKG / dom).rglob("schema.json")) if (PKG / dom).is_dir() else []:
            j = read(f)
            if j is not None and not is_group(j):
                out.append(f.parent)
    return out


def findings() -> list:
    """``(source folder relative to the package, check, detail)`` for every finding."""
    res = []
    test_text = " ".join(p.read_text(encoding="utf-8", errors="ignore") for p in TESTS.glob("*.py")) if TESTS.is_dir() else ""
    for d in sources():
        rel = d.relative_to(PKG).as_posix()
        parts = rel.split("/")
        j = read(d / "schema.json")
        add = lambda check, detail="": res.append((rel, check, detail))   # noqa: E731
        # layout
        if not ((len(parts) == 4 and parts[2] == "worldwide") or (len(parts) >= 5 and parts[2] == "regions")):
            add("layout_path", "expected <domain>/<topic>/regions/<country>/[<subregion>]/<source> or <domain>/<topic>/worldwide/<source>")
        for k in range(2, len(parts)):
            g = PKG.joinpath(*parts[:k]) / "schema.json"
            if parts[k - 1] not in ("regions", "worldwide") and not g.is_file():
                add("layout_groups", f"no group schema.json at {'/'.join(parts[:k])}")
        if not (d / "__init__.py").is_file():
            add("layout_init", "no __init__.py")
        # source level
        if not (j.get("country") and j.get("source") and (j.get("full_name") or j.get("name"))):
            add("src_identity", "country / source / full_name missing")
        if not (j.get("source_url") or j.get("url")):
            add("src_url", "no source_url / url in the schema")
        if not j.get("license"):
            add("src_license", "no license in the schema")
        doc = ""
        for f in ("loader.py", "__init__.py"):
            if (d / f).is_file():
                m = re.match(r'\s*(?:from __future__[^\n]*\n\s*)?(?:"""|\'\'\')(.*?)(?:"""|\'\'\')', (d / f).read_text(encoding="utf-8", errors="ignore"), re.S)
                if m and len(m.group(1).strip()) > 20:
                    doc = m.group(1)
                    break
        if not doc:
            add("src_docstring", "no module docstring in loader.py / __init__.py")
        elif "http" not in doc and not (j.get("source_url") or j.get("url")):
            add("src_docstring", "neither the docstring nor the schema gives a URL")
        # columns
        cols = columns(j)
        names = [c.get("feature_name") for c in cols]
        for n, k in Counter(names).items():
            if n and k > 1:
                add("col_duplicate", f"{n} x{k}")
        have = set(names)
        for c in cols:
            n = c.get("feature_name") or "?"
            miss = [k for k in REQUIRED_COL if k not in c]
            if miss:
                add("col_required", f"{n}: missing {', '.join(miss)}")
            if "unit" not in c:
                add("col_unit", n)
            if "resampling_up" not in c or "resampling_down" not in c:
                add("col_resampling", n)
            ty = c.get("type")
            want = ty == "count" and not RELATIVE.search(n)
            if "count" not in c:
                add("count_flag", f"{n}: no count flag (expected {str(want).lower()})")
            elif c["count"] is not want:
                add("count_flag", f"{n}: count is {str(c['count']).lower()} but type {ty}{' with a relative suffix' if RELATIVE.search(n) else ''} says {str(want).lower()}")
            m, dt = c.get("measurement"), c.get("data_type")
            if dt not in (None, "real", "survey", "model"):
                add("data_type", f"{n}: unknown data_type {dt}")
            elif m in MEASURE_TYPE and dt and dt != MEASURE_TYPE[m]:
                add("data_type", f"{n}: measurement {m} but data_type {dt}")
            for x in c.get("derived_from", []):
                if x not in have:
                    add("data_type", f"{n}: derived_from {x} is not a column of the schema")
            if LEGACY_DENSITY.search(n):
                add("legacy_suffix", f"{n}: _density is the older spelling of _per_km2")
            if RELATIVE.search(n):
                r = c.get("relative_to")
                if not r:
                    add("share_universe", f"{n}: no relative_to (universe)")
                elif r not in have:
                    add("share_universe", f"{n}: relative_to {r} is not a column of the schema")
            elif OWN_SHARE.search(n) and c.get("relative_to") and c.get("measurement") != "derived":
                add("share_universe", f"{n}: a source-provided share names a universe (relative_to {c['relative_to']}); only *_share columns do")
        if parts[-1] not in test_text:
            add("tests", "no test file mentions " + parts[-1])
    res += children_findings()
    return res


def children_findings() -> list:
    """Dangling ``children`` of the group schemas and the columns no common name maps to (per topic)."""
    res = []
    mapped: set = set()
    for dom in DOMAINS:
        for f in sorted((PKG / dom).rglob("schema.json")) if (PKG / dom).is_dir() else []:
            g = read(f)
            if not is_group(g):
                continue
            for name, meta in g.get("columns", {}).items():
                for child, col in (meta.get("children") or {}).items():
                    cf = f.parent / child
                    cj = read(cf / "schema.json") if (cf / "schema.json").is_file() else None
                    rel = f.parent.relative_to(PKG).as_posix()
                    if cj is None:
                        res.append((rel, "children_dangling", f"{name} -> {child}: no folder / schema.json"))
                    elif is_group(cj):
                        if col not in cj.get("columns", {}):
                            res.append((rel, "children_dangling", f"{name} -> {child}.{col}: column not in the group below"))
                    else:
                        have = names(cj)
                        if col not in have and "{" not in col:
                            res.append((rel, "children_dangling", f"{name} -> {child}.{col}: column not in the source"))
                        else:
                            mapped.update((cf.relative_to(PKG).as_posix(), x) for x in have if x == col or "{" in col)
    # "no equivalent": the column's common name groups it with no column of another source (the same list as the figure "Common names and mapped columns")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from build_schema_figures import mappings

    alone = defaultdict(list)
    for v in mappings().values():
        for u in v["unmapped"]:
            alone[u["path"]].append(u["n"])
    for d in sources():
        rel = d.relative_to(PKG).as_posix()
        total = len(names(read(d / "schema.json")))
        if alone.get(rel):
            res.append((rel, "no_equivalent", f"{len(alone[rel])} of {total} columns have no equivalent in another source"))
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--details", action="store_true")
    ap.add_argument("--csv")
    a = ap.parse_args()
    res = findings()
    by = defaultdict(list)
    for rel, check, detail in res:
        by[check].append((rel, detail))
    n_src = len(sources())
    print(f"{n_src} sources audited")
    for check, items in sorted(by.items()):
        print(f"{check:18s} {len(items):5d} findings in {len({r for r, _ in items}):3d} sources")
        if a.details:
            for rel, detail in items:
                print(f"    {rel}: {detail}")
    if a.csv:
        with open(a.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["source", "check", "detail"])
            w.writerows(res)
    sys.exit(0)


if __name__ == "__main__":
    main()
