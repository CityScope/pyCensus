"""Typed metadata of schema columns: ``scope``, ``dtype``, ``kind``, ``range`` and ``categories``.

The fields are derived from ``type``, ``unit``, ``count`` and the column name by the rules below. ``relative_to`` is the universe of a share and
``resampling_weight`` its resampling weight. A scale that cannot be established gets no ``range`` and is listed by ``tools/fill_schema_types.py``.

    schema_types.fill_file(path)   # writes the fields into one schema.json
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Optional

from pycensus import naming

ROOT = naming.ROOT
FIELDS = ("scope", "dtype", "kind", "range", "categories")

CATEGORIES = {
    "landuse": {"water": "Water", "industrial": "Industrial", "public": "Public services", "park": "Park", "residential": "Residential", "commercial": "Commercial",
                "farmland": "Farmland", "forest": "Forest", "sea": "Sea", "protected": "Protected area", "other": "Other land"},
    "religionCode": {"1": "Jewish", "2": "Muslim", "3": "Christian", "5": "Druze", "6": "Other"},
    "religiosityCode": {k: k for k in ("Secular", "Traditional", "Religious or very religious", "Haredi", "Other")},
}
# (name regex, source or None) -> kind, dtype, range
EXCEPTIONS = [
    (r"^giniIndexTotalIncome$", None, "numeric", "float", [0, 1]),
    (r"^socialStatusIndex$", None, "numeric", "int", [1, 4]),
    (r"^socialDynamicsIndex$", None, "numeric", "int", [-1, 1]),
    (r"^deprivationIndex$", "coneval", "numeric", "int", [1, 5]),
    (r"DeprivationRank$|^deprivationRank$", None, "numeric", "int", [1, None]),
    # residents can count more than once, so these can pass 1
    (r"(^|_)(adherents|congregations)_share$|(^|_)(buddhist|catholic|hindu|jewish|lds|muslim|nondenominational|orthodoxChristian|southernBaptist)_share$",
     None, "ratio", "float", [0, None]),
    (r"(OverestimationShare|UnderestimationShare|overestimation_share|underestimation_share)$", None, "ratio", "float", [0, None]),
    (r"(?i)changeSince|cagr", None, "numeric", "float", [None, None]),
]
UNIT_SHARE = ("share (0-1)", "0-1", "fraction", "share 0-1", "share (0-1, shown as %)")
# shares without a unit whose 0-1 scale is fixed by the loader code
SHARE_01 = (r"(left|right|other)(_block)?_share$|_party_.*_share$|turnout(_rate)?$|^(forest|park|water|sea|protected|unbuildable|industrial|public|residential|commercial|farmland)_share$|"
            r"^(owner|renter)_share$|^rent_burdened_share$|^dwellings_built_.*_share$|^(share_transit|transit_share)$|"
            r"^(long_distance_(km|trip)_share|trip_share_.*|share_(air|rail)|transit)$")
# the unit "share" (0-1 by the loader tests)
SHARE_UNIT_01 = r"^dwellings_built_.*_share$|^elec_.*_share$|^(income|employment|childIncome|olderIncome)DeprivationRate$"
FLOAT_UNITS = re.compile(r"m2|km|EUR|USD|CAD|CHF|GBP|TWD|NIS|SEK|NTD|/yr|trips|hours|min\b|currency|\$")
POSITIVE = re.compile(r"(?i)price|rent|value|salary|wage|area|size|age\b|age(mean|median)|^age|year|time|distance|speed|density|"
                      r"rooms|height|floors|length|nNodes|closeness|schooling|grade|gdp")


@lru_cache(maxsize=1)
def global_names() -> frozenset:
    """Names of the census global schema."""
    j = json.loads((ROOT / "census" / "global_schema.json").read_text(encoding="utf-8"))
    return frozenset(f["feature_name"] for f in j)


def _share(name: str, unit: str) -> Optional[list]:
    """Range of a share, or None when the scale is not established."""
    if unit == "%":
        return [0, 100]
    if unit in UNIT_SHARE:
        return [0, 1]
    bare = re.sub(r"^\{year\}_|^elec_.*?_\d{4}[a-z]*_", "", name)
    if unit == "share" and re.search(SHARE_UNIT_01, name):
        return [0, 1]
    if not unit and (re.search(SHARE_01, name) or re.search(SHARE_01, bare)):
        return [0, 1]
    return None


def _count(name: str, entry: dict) -> tuple:
    """Kind, dtype and range of an additive column."""
    unit = entry.get("unit") or ""
    modelled = (entry.get("data_type") in ("model", "accurate_model") or entry.get("measurement") in ("model", "derived")
                or re.match(r"(worldpop|gba)_", name) or entry.get("source") in ("worldpop", "gba"))
    fractional = modelled or FLOAT_UNITS.search(unit) or re.search(r"trips|distance|population_(night|day)", name)
    return "count", "float" if fractional else "int", [0, None]


def classify(name: str, entry: dict, source: Optional[str] = None) -> tuple:
    """Kind, dtype and range of one column.

    Args:
        name: Column name.
        entry: Its schema entry (``type``, ``unit``, ``count``, ``measurement``, ``data_type``).
        source: Source key of the schema.

    Returns:
        ``(kind, dtype, range)``; ``kind`` or ``range`` is None when it cannot be established.
    """
    stat, unit = entry.get("type") or "", entry.get("unit") or ""
    if name in CATEGORIES:
        return "categorical", "int" if all(k.isdigit() for k in CATEGORIES[name]) else "str", None
    if stat == "string":
        return "text", "str", None
    for rx, src, kind, dtype, rng in EXCEPTIONS:
        if re.search(rx, name) and src in (None, source):
            return kind, dtype, rng
    if re.search(r"(?i)gini", name):
        scale = 100 if unit in ("%", "0-100") or source == "adrh" else 1 if name == "incomeGini" else None
        return "numeric", "float", None if scale is None else [0, scale]
    statistic = re.search(r"(?i)median|average|mean(?![a-z])|per_capita|PerCapita", name)
    if stat in ("count", "") and entry.get("count") is not False and not statistic:
        return _count(name, entry)
    if stat == "count" and re.search(r"_votes$", name):
        return _count(name, entry)
    share_unit = unit == "%" or unit in UNIT_SHARE or unit == "share"
    if stat in ("percentage", "share") or share_unit or (stat in ("rate", "mean") and re.search(r"(_share|_rate)$", name)):
        return "share", "float", _share(name, unit)
    if stat == "ratio" or re.search(r"(?i)per |/household|per 10k|per 1000|cars/1000|^(persons|people|children)$", unit) \
            or re.search(r"(?i)ratio$|SizeMean$|p90p10|P80P20|PerDwellingMean|PerRoomMean|PerWomanMean|BornMean|trips_per|PerHousehold$|per_building$|"
                         r"_km_per_capita|trips_per_capita", name):
        return "ratio", "float", [0, None]
    if stat in ("count", "area", "density") or unit in ("years", "year", "m", "m2", "km", "km2", "min", "km/h") or POSITIVE.search(name):
        return "numeric", "float", [0, None]
    return "numeric", "float", [None, None]


def typed(name: str, entry: dict, scope: str, source: Optional[str] = None) -> dict:
    """``entry`` with the typed fields set.

    Args:
        name: Column name.
        entry: Schema entry.
        scope: ``global``, ``country`` or ``region``.
        source: Source key of the schema.

    Returns:
        A new entry. A vote column marked as not additive is made additive.
    """
    kind, dtype, rng = classify(name, entry, source)
    out = {k: v for k, v in entry.items() if k not in FIELDS}
    out.update(scope=scope, dtype=dtype, kind=kind)
    if rng is not None:
        out["range"] = rng
    if name in CATEGORIES:
        out["categories"] = CATEGORIES[name]
    if kind == "count" and out.get("count") is False:
        out["count"] = True
    return out


def _local_scope(parts: tuple, group: bool) -> str:
    """Scope of a local column from the schema path below ``ROOT``."""
    if "worldwide" in parts:
        return "global"
    if "europe" in parts or "euskadi" in parts:
        return "region"
    if "regions" in parts:
        folders = len(parts[parts.index("regions") + 1:-1])
        return "region" if folders > (1 if group else 2) else "country"
    return "country"


def _source_scopes(path: Path, data: object) -> dict:
    """``{column: scope}`` of one schema file."""
    parts = path.resolve().relative_to(ROOT).parts
    names = global_names()
    group = isinstance(data, dict) and data.get("level") == "group"
    local = _local_scope(parts, group)
    if group:
        out = {}
        parent = path.parent.parent / "schema.json"
        up = naming.load_columns(parent) if local == "region" and parent.is_file() else {}
        for name, m in data["columns"].items():
            is_global = m.get("global") or up.get(m.get("country_column"), {}).get("global") or local == "global"
            out[name] = "global" if is_global else local
        return out
    mapped = {}
    if "regions" in parts and len(parts) >= 5:
        mapped = naming.to_global(path.parent)
    out = {}
    for f in _entries(data):
        name = f.get("feature_name") or f.get("name")
        country = f.get("country")
        place = "region" if country in ("euskadi", "eu") or (parts[0] == "clients" and parts[1] in ("eustat", "eurostat")) else local
        out[name] = "global" if name in names or name in mapped else place
    return out


def _entries(data: object) -> list:
    """Column entries of a schema in any of its forms (empty for level schemas)."""
    if isinstance(data, list):
        return [f for f in data if isinstance(f, dict) and "feature_name" in f]
    if not isinstance(data, dict):
        return []
    if isinstance(data.get("features"), list):
        return data["features"]
    if isinstance(data.get("fields"), list):
        return data["fields"]
    if isinstance(data.get("columns"), dict):
        return [{"feature_name": k, **v} for k, v in data["columns"].items() if isinstance(v, dict)]
    return []


def fill(data: object, path: Path) -> object:
    """A schema with the typed fields set on every column.

    Args:
        data: Parsed schema.
        path: Its file, below the package.

    Returns:
        The same object, changed in place.
    """
    if not _entries(data):
        return data
    path = Path(path).resolve()
    source = data.get("source") if isinstance(data, dict) else None
    scopes = _source_scopes(path, data)
    if isinstance(data, dict) and isinstance(data.get("columns"), dict):
        for name, m in data["columns"].items():
            if not isinstance(m, dict):
                continue
            data["columns"][name] = typed(name, m, scopes[name], source)
        return data
    feats = data if isinstance(data, list) else data["features"]
    for i, f in enumerate(feats):
        if isinstance(f, dict) and "feature_name" in f:
            scope = "global" if path == ROOT / "census" / "global_schema.json" else scopes[f["feature_name"]]
            feats[i] = typed(f["feature_name"], f, scope, f.get("source") or source)
    return data


def schema_files() -> list[Path]:
    """Every schema file of the package, group folders before the sources below them."""
    return sorted(ROOT.rglob("*schema*.json"), key=lambda p: (len(p.parts), str(p)))


def fill_all() -> list[Path]:
    """Write the typed fields into every schema file; returns the changed ones. Every schema generator ends with it."""
    return [p for p in schema_files() if fill_file(p)]


def dumps(data: object, old: str) -> str:
    """JSON text in the indentation and escaping of ``old``."""
    second = old.split("\n", 2)[1] if "\n" in old else ""
    indent = len(second) - len(second.lstrip(" ")) or None
    text = json.dumps(data, indent=indent, ensure_ascii="\\u" in old)
    return text + ("\n" if old.endswith("\n") else "")


def fill_file(path: Path) -> bool:
    """Write the typed fields into one schema file.

    Args:
        path: Schema file below the package.

    Returns:
        True when the file changed.
    """
    path = Path(path)
    old = path.read_text(encoding="utf-8")
    data = json.loads(old)
    before = json.dumps(data, sort_keys=True)
    data = fill(data, path)
    if json.dumps(data, sort_keys=True) == before:
        return False
    path.write_text(dumps(data, old), encoding="utf-8")
    return True
