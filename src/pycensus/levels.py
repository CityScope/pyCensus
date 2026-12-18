"""Geometry levels of a country, how they connect, and which level a column should be resampled from.

    levels.country_levels("usa")                      # {"state": {"global": "region", ...}, ...}
    levels.to_global("county", "usa")                 # ["subregion", "municipality"]
    levels.from_global("subregion", "usa")            # "county"
    levels.choose_source("usa", "county", {"tract", "place"}, load)   # "tract": measured on the polygons

Layers (same idea as the column schemas, mapping always goes up):

* Country: ``geometry/census_units/regions/<country>/schema.json`` lists the country's own level names, each with the global name it renames (or ``null``).
* Connections are not declared: they are measured on the polygons when a column is resampled (:mod:`geohierarchy.connections`, :func:`choose_source`).
* Source: a source schema says which levels it publishes natively.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Iterable, Optional

import geopandas as gpd
import numpy as np
from geohierarchy import connections as cn

ROOT = Path(__file__).resolve().parent / "geometry" / "census_units" / "regions"
GLOBAL_LEVELS = ("nation", "region", "subregion", "municipality", "district", "section", "block")


def _read(path: Path) -> dict[str, Any]:
    """Read a JSON file.

    Args:
        path: File to read.

    Returns:
        The parsed object.
    """
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def _schema(country: str) -> dict[str, Any]:
    """Country level schema (cached).

    Args:
        country: Country key, e.g. ``usa``.

    Returns:
        The parsed ``schema.json``.

    Raises:
        FileNotFoundError: If the country has no level schema.
    """
    path = ROOT / country / "schema.json"
    if not path.is_file():
        raise FileNotFoundError(f"No level schema for country {country!r} ({path})")
    return _read(path)


def country_levels(country: str) -> dict[str, dict[str, Any]]:
    """Levels of a country, or of a part of a country (``"spain/euskadi"``), with their metadata.

    A part of a country does not name global levels itself: each of its levels gives the ``country_level`` it is
    (``null`` if none) and the global names come from the country's schema.

    Args:
        country: Country key, or ``"<country>/<part>"``.

    Returns:
        ``{level name: {"global": [...], "country_level": ..., "info": ..., "geometry": ...}}``.
    """
    schema = _schema(country)
    if "/" not in country:
        return dict(schema["levels"])
    parent = country.rsplit("/", 1)[0]
    out = {}
    for name, meta in schema["levels"].items():
        cl = meta.get("country_level")
        out[name] = {**meta, "global": to_global(cl, parent) if cl else []}
    return out


def _globals(meta: dict[str, Any]) -> list[str]:
    """Global names of a level entry (``global`` is a name, a list of names or null).

    Args:
        meta: One entry of a country schema's ``levels``.

    Returns:
        The names, possibly empty.
    """
    g = meta.get("global")
    return [] if g is None else [g] if isinstance(g, str) else list(g)


def to_global(level: str, country: str) -> list[str]:
    """Global names a country level stands for (a level can stand for several, e.g. the US county is a subregion and a municipality).

    Args:
        level: Country level name.
        country: Country key.

    Returns:
        The global names; empty when the level has none.

    Raises:
        KeyError: If the country has no such level.
    """
    return _globals(country_levels(country)[level])


def from_global(name: str, country: str) -> Optional[str]:
    """Country level that renames a global name.

    Args:
        name: Global level name (``subregion``...).
        country: Country key.

    Returns:
        The country level, or None when the country has no level for it.

    Raises:
        ValueError: If ``name`` is not a global level.
    """
    if name not in GLOBAL_LEVELS:
        raise ValueError(f"{name!r} is not a global level; use one of {GLOBAL_LEVELS}")
    for level, meta in country_levels(country).items():
        if name in _globals(meta):
            return level
    return None


def resolve(name: str, country: str) -> str:
    """Country level for a name that may be a country level or a global name.

    Args:
        name: Country level name or global name.
        country: Country key.

    Returns:
        The country level.

    Raises:
        ValueError: If the country has no such level.
    """
    levels = country_levels(country)
    if name in levels:
        return name
    own = [lv for lv, m in levels.items() if m.get("country_level") == name]
    if own:
        return own[0]
    if name in GLOBAL_LEVELS:
        level = from_global(name, country)
        if level is not None:
            return level
    raise ValueError(f"{country} has no level {name!r}; levels: {list(levels)}")


def _clip(gdf: gpd.GeoDataFrame, aoi: Optional[gpd.GeoDataFrame]) -> gpd.GeoDataFrame:
    """Polygons cut to the AOI.

    Args:
        gdf: Polygons.
        aoi: Area of interest, same CRS; None keeps everything.

    Returns:
        The polygons inside the AOI.
    """
    if aoi is None:
        return gdf
    clipped = gdf.clip(aoi.union_all())
    return clipped[~clipped.geometry.is_empty & (clipped.geometry.area > 0)]


def choose_source(
    country: str,
    target: str,
    native: Iterable[str],
    load: Callable[[str], gpd.GeoDataFrame],
    existing: Iterable[str] = (),
    aoi: Optional[gpd.GeoDataFrame] = None,
) -> Optional[str]:
    """Level to get a column at ``target`` from. Connections are measured on the polygons inside the AOI, not declared.

    Rules, in order: 0 a column already at the target is kept; 1 a level the census publishes natively at the target is downloaded;
    2 finer levels (smaller median polygon) before coarser ones; 3 complete connections (:func:`geohierarchy.connections.connection_report`) before incomplete ones;
    4 the least uncovered area (:func:`geohierarchy.connections.uncovered_fraction`). The polygons are only loaded for levels that reach rule 2.

    Args:
        country: Country key.
        target: Level wanted (country or global name).
        native: Levels at which the source publishes the column.
        load: Returns the polygons of a level, in a metric CRS.
        existing: Levels at which the column is already present.
        aoi: Area of interest, same CRS as the polygons; None uses everything.

    Returns:
        The level to take the column from (the target itself for rule 1), or None when nothing needs doing (rule 0) or nothing is available.
    """
    target = resolve(target, country)
    if target in set(existing):
        return None
    native = [resolve(n, country) for n in native]
    if target in native:
        return target
    if not native:
        return None
    geoms = {n: _clip(load(n), aoi) for n in {target, *native}}
    size = {n: float(g.geometry.area.median()) if len(g) else float("inf") for n, g in geoms.items()}
    finer = [n for n in native if size[n] <= size[target]]
    group = finer or native

    layers = {n: cn.PolygonLayer(g) for n, g in geoms.items()}

    def complete(n: str) -> bool:
        fine, coarse = (n, target) if n in finer else (target, n)
        return cn.is_complete(cn.connection_report(layers[fine], layers[coarse]))

    done = [n for n in group if complete(n)]
    group = done or group
    return min(group, key=lambda n: (cn.uncovered_fraction(layers[target], layers[n]), abs(np.log(size[n] / size[target])) if size[n] and size[target] else 0.0))
