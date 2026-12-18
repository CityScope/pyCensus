"""Give every schema column a ``data_type``: what kind of data it is.

    python tools/add_data_type.py           # writes ``data_type`` next to ``measurement`` in every downloader schema (existing values are kept)
    python tools/add_data_type.py --check   # only reports the columns without one

The three types (see ``docs/SCHEMAS.md``):

* ``real``: a count or a measurement of everything: a census, a register, a sensor, an administrative file (``measurement`` = ``count``).
* ``survey``: an estimate from a sample, with sampling error: ACS, a household mobility survey (``measurement`` = ``estimate``).
* ``model``: modelled, imputed or inferred: WorldPop, built-surface population, mobile-phone mobility, a transport model (``measurement`` = ``model``).

A ``derived`` column (shares, densities, differences) takes the **worst** type of the columns used (``real`` is the best, ``model`` the worst) to derive it (ranked best to worst: real, survey, model): a share of ACS counts is ``survey``, a
density of WorldPop is ``model``, a difference between a census count and a WorldPop count is ``model``. The columns used are listed in the column's ``derived_from``
(names in the same schema) together with its ``relative_to``; a derived column without that list takes the weakest type of **all** the non-derived columns of its source (the safe side), and a source whose
columns are all derived is ``model``. Write ``derived_from`` where you know the inputs.

**A ``_share`` column names its universe.** The suffix ``_share`` (``transit_share``, ``owner_share``) means a share **computed by the package**: ``numerator / universe``. Its
``relative_to`` names the universe column (the denominator: ``population``, ``households``, ``trips_total`` ...), a feature of the same schema, and ``derived_from`` lists the
numerator(s); the type of the universe counts in the worst-type rule too. A share that a **source provides directly** keeps the source's own name (``populationShare65plus``,
``tertiaryEducationShare25to64``): it has no universe and no ``derived_from``, and its ``data_type`` comes from its ``measurement``. Columns such as ``ageMedian`` or ``sexRatio``
are neither: no universe. ``python tools/add_data_type.py --universe`` lists the ``_share`` columns that still have no universe.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

PKG = Path(__file__).resolve().parents[1] / "src" / "pycensus"
OF = {"count": "real", "estimate": "survey", "model": "model"}
ORDER = ["real", "survey", "model"]   # best to worst: a derived column takes the last (worst) of its inputs


def columns(j):
    """The column dicts of a downloader schema (features list, ``columns`` dict, ``fields`` of a cadaster source has no measurement per column: skipped)."""
    if isinstance(j, dict) and "features" in j:
        return list(j["features"])
    if isinstance(j, list):
        return [c for c in j if isinstance(c, dict)]
    if isinstance(j, dict) and isinstance(j.get("columns"), dict) and j.get("level") != "group":
        return [c for c in j["columns"].values() if isinstance(c, dict)]
    return []


AREA_TOPICS = ("land/geology", "land/hydrography", "land/terrain", "geometry")   # columns that make no sense to assign to buildings: weighted by the geometry's area


NOT_A_COUNT = re.compile(r"((?<![a-z])(median|mean|average|quartile|gini|index|perCapita|per_capita|turnout|price_per)|(Median|Mean|Average|Quartile|Gini|Index|PerCapita|Pps)(?!.*(Count|Recipients))|RealPrice|realPrice(Sale|Presale)M2|realRentM2|Rate$)")   # names of values that do not add up, whatever the source typed them


def default_weight(rel: str) -> str:
    """Default ``resampling_weight`` of the columns of the source at ``rel`` (path under the package): ``area`` for land / terrain / geometry topics, else ``built_area``."""
    return "area" if any(rel == t or rel.startswith(t + "/") for t in AREA_TOPICS) else "built_area"


def assign(cols: list, weight: str = "built_area") -> int:
    """Set ``data_type`` on the columns that have a ``measurement`` (recomputed every time); returns how many changed."""
    weakest_of = lambda ts: max(ts, key=ORDER.index) if ts else "model"   # noqa: E731
    by_name = {c.get("feature_name") or c.get("name"): c for c in cols}
    base = [OF[c["measurement"]] for c in cols if c.get("measurement") in OF]
    source_weakest = weakest_of(base)
    n = 0
    for c in cols:
        flag = c.get("type") == "count" and not SHARE_SUFFIX.search(c.get("feature_name") or c.get("name") or "") and not NOT_A_COUNT.search(c.get("feature_name") or c.get("name") or "")
        if c.get("count") is not flag and "type" in c:
            c["count"] = flag   # a count of things that add up (population); false for medians, means, indexes, shares a source provides and every column the package derived
            n += 1
        if "type" in c and c.get("resampling_weight") in (None, "", "area", "built_area") and c.get("resampling_weight") != weight and not RELATIVE_NAME.search(c.get("feature_name") or c.get("name") or ""):
            c["resampling_weight"] = weight   # the weight columns of the resampling procedure (docs/COLUMN_NAMES.md section 7); derived columns are recomputed, they have none
            n += 1
        m = c.get("measurement")
        if m is None:
            continue
        if m in OF:
            t = OF[m]
        else:   # derived: the weakest of the columns it is derived from, else of the whole source
            used = [by_name[x] for x in list(c.get("derived_from", [])) + ([c["relative_to"]] if c.get("relative_to") else []) if x in by_name]
            ts = [(OF.get(u.get("measurement")) or u.get("data_type")) for u in used]
            t = weakest_of([x for x in ts if x]) if ts else source_weakest
        if c.get("data_type") != t:
            c["data_type"] = t
            n += 1
    return n


def dump(j, raw: str) -> str:
    for ind in (1, 2):
        for ea in (False, True):
            out = json.dumps(j, indent=ind, ensure_ascii=ea)
            if out == raw.rstrip("\n"):
                return out + ("\n" if raw.endswith("\n") else "")
    return json.dumps(j, indent=1, ensure_ascii=False) + "\n"


RELATIVE_NAME = SHARE_SUFFIX = re.compile(r"_(share|rate|per_[a-z0-9]+)(_|$)")   # relative suffixes: the package made the column relative to something; a source's own share is named in the source's way (populationShare65plus)


def without_universe() -> list:
    """``(schema file, column)`` of the columns with a relative suffix (``_share``, ``_rate``, ``_per_<unit>`` such as ``_per_km2``) and no ``relative_to`` (their universe is not named)."""
    out = []
    for f in sorted(PKG.rglob("*schema.json")):
        for c in columns(json.loads(f.read_text(encoding="utf-8"))):
            n = c.get("feature_name") or c.get("name") or ""
            if SHARE_SUFFIX.search(n) and not c.get("relative_to"):
                out.append((f.relative_to(PKG).as_posix(), n))
    return out


def main() -> None:
    if "--universe" in sys.argv:
        miss = without_universe()
        for f, n in miss:
            print(f"{f}: {n}")
        print(f"{len(miss)} share-like columns without a universe (relative_to)")
        return
    check = "--check" in sys.argv
    total = files = 0
    missing = 0
    for f in sorted(PKG.rglob("*schema.json")):
        raw = f.read_text(encoding="utf-8")
        j = json.loads(raw)
        cols = columns(j)
        if not cols:
            continue
        before = json.dumps(j, sort_keys=True)
        n = assign(cols, default_weight(f.parent.relative_to(PKG).as_posix()))
        missing += sum(1 for c in cols if "measurement" in c and "data_type" not in c)
        if not check and json.dumps(j, sort_keys=True) != before:
            f.write_text(dump(j, raw), encoding="utf-8")
            files += 1
        total += n
    print(f"{'would set' if check else 'set'} data_type on {total} columns in {files} files; columns with measurement but no data_type left: {missing}")


if __name__ == "__main__":
    main()
