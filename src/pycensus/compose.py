"""Source-free columns built from several sources (``docs/COLUMN_NAMES.md`` section 8).

The same quantity (``transit_share``) is published by several sources, each on its own native polygons. The column without a source prefix takes, for every cell or polygon
of the layer being built, one source, chosen in this order (``geohierarchy.resolution.coalesce``):

1. only the **submunicipal** sources (``SourceLayer.submunicipal``: polygons below the municipality) if any has a value there; otherwise all of them,
2. the **most accurate**: real (a count) over survey over accurate model over model (the ``data_type`` of the column in the source's ``schema.json``),
3. the **best resolution** (every native polygon has a label: ``geohierarchy.resolution``, from ``pycensus.land.urbanization``).

    from pycensus.compose import SourceLayer, common_column
    layers = [SourceLayer("ine", ine_municipalities, "transit_share", ine_schema), SourceLayer("edm2018", madrid_zones, "share_transit", edm_schema, submunicipal=True)]
    out = common_column("transit_share", layers, h3_cells)                  # cells
    out = common_column_polygons("transit_share", layers, municipalities)   # a polygon layer
    out[["transit_share", "transit_share_source", "transit_share_resolution"]]
    label_polygons(ine_sections, "ine")                                     # source and resolution of every row of one dataset

The columns of the sources keep their own prefixed names in the tables; this module only builds the common one and records, per row, the source and the
resolution of the value that was used so that a study can keep, for instance, the rows whose data is of high resolution.
"""
from __future__ import annotations
from typing import TYPE_CHECKING
from typing import Any, Union

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence

import geopandas as gpd
import numpy as np
import pandas as pd

from geohierarchy import resolution as rs
from geohierarchy.cell_resample import cell_resolution, polygon_at_cells, polygon_values_at_cells

if TYPE_CHECKING:
    from geohierarchy.resolution import ResolutionRules

DATA_TYPE_QUALITY = {"real": rs.COUNT, "survey": rs.SURVEY, "accurate_model": rs.ACCURATE_MODEL, "model": rs.MODEL}   # ``data_type`` of a column in a source schema -> quality


def _schema_dict(schema) -> dict:
    if isinstance(schema, dict):
        return schema
    return json.loads(Path(schema).read_text(encoding="utf-8"))


def column_quality(schema: Union[str, Path, dict], column: str) -> int:
    """Quality of a column from its source's ``schema.json`` (``data_type``: ``real`` = a count, ``survey``, ``accurate_model`` = a model with good reason to count as accurate (validation or a documented track record; ``accuracy_reason`` in the schema), ``model`` = every other model (WorldPop, GBA)).

    Args:
        schema: Path of the source's ``schema.json`` or the loaded dict.
        column: Column name, with or without the source prefix.

    Returns:
        ``geohierarchy.resolution.COUNT`` / ``SURVEY`` / ``ACCURATE_MODEL`` / ``MODEL``; ``KeyError`` if the schema has no such column or no ``data_type`` for it.
    """
    j = _schema_dict(schema)
    name = column[len(j["source"]) + 1:] if column.startswith(str(j.get("source", "")) + "_") else column
    for f in j.get("features") or j.get("columns") or []:
        if isinstance(f, dict) and name in (f.get("feature_name"), f.get("name"), f.get("original_name")):
            return DATA_TYPE_QUALITY[f["data_type"]]
    raise KeyError(f"column {column!r} with a data_type not found in the schema of source {j.get('source')!r}")


@dataclass
class SourceLayer:
    """One source of a quantity on its native polygons.

    Attributes:
        name: Name of the source (what ``<column>_source`` records).
        polygons: GeoDataFrame of the native polygons (any CRS) with the value column.
        column: Column of ``polygons`` with the value.
        schema: The source's ``schema.json`` (path or dict): the quality of the column is its ``data_type`` there.
        labels: Resolution label of each polygon (``None``: computed from the 1 km settlement grid by ``labels_of``).
        submunicipal: Whether the native polygons are below the municipality (district, section, block, grid); ``None`` = read from the column's ``native_level`` in its schema (:func:`column_submunicipal`).
    """

    name: str
    polygons: gpd.GeoDataFrame
    column: str
    schema: Union[str, Path, dict]
    labels: Optional[np.ndarray] = None
    submunicipal: Optional[bool] = None
    attrs: Optional[dict] = None   # scalar attributes of the source's polygons (e.g. polygon_type, survey_date): the common column gets ``<name>_<attribute>`` from the winning source

    @property
    def is_submunicipal(self) -> bool:
        """Whether the native polygons are below the municipality (the given flag, else the schema's ``native_level``)."""
        return bool(self.submunicipal) if self.submunicipal is not None else column_submunicipal(self.schema, self.column)

    @property
    def quality(self) -> int:
        """Quality of the column (``COUNT`` > ``SURVEY`` > ``ACCURATE_MODEL`` > ``MODEL``), from the schema."""
        return column_quality(self.schema, self.column)

    def labels_of(self, rules: Optional[ResolutionRules] = None) -> np.ndarray:
        """The label of every native polygon (cached on the layer)."""
        if self.labels is None:
            from pycensus.land import urbanization

            self.labels = urbanization.polygon_resolution(self.polygons, rules=rules)      # the settlement grid is in the cache of pycensus
        return np.asarray(self.labels, np.int8)


def label_polygons(polygons: gpd.GeoDataFrame, source: str, labels: Optional[np.ndarray] = None, rules: Optional[ResolutionRules] = None) -> gpd.GeoDataFrame:
    """The source and the resolution of every row of a dataset, because one dataset can mix polygons of different detail.

    Args:
        polygons: Native polygons (any CRS).
        source: Name of the source.
        labels: Resolution label of each polygon (``None``: computed from the 1 km settlement grid, downloaded once).
        rules: Resolution rules (``None`` = defaults).

    Returns:
        A copy with ``source``, ``resolution`` (0 very low, 1 low, 2 medium, 3 high, -1 unknown) and ``resolution_name`` (null when unknown).
        A ``source`` column already there is kept.
    """
    if labels is None:
        from pycensus.land import urbanization

        labels = urbanization.polygon_resolution(polygons, rules=rules)
    labels = np.asarray(labels, np.int8)
    names = np.array([rs.NAMES[int(x)] if x >= 0 else None for x in labels], dtype=object)
    out = polygons.assign(resolution=labels, resolution_name=pd.Series(names, index=polygons.index, dtype=object))
    return out if "source" in out else out.assign(source=source)


SUBMUNICIPAL_RUNGS = ("district", "section", "block")   # global rungs below the municipality


def column_submunicipal(schema: Union[str, Path, dict], column: str) -> bool:
    """Whether a column's native polygons are below the municipality, from its source's ``schema.json`` (``native_level`` / ``native_levels`` and the country's level schema).

    Args:
        schema: Path of the source's ``schema.json`` or the loaded dict.
        column: Column name, with or without the source prefix.

    Returns:
        True when any native level of the column stands for a district, section or block of its country; False when the schema does not say.
    """
    from pycensus import levels

    j = _schema_dict(schema)
    name = column[len(j["source"]) + 1:] if column.startswith(str(j.get("source", "")) + "_") else column
    for f in j.get("features") or []:
        if isinstance(f, dict) and name in (f.get("feature_name"), f.get("name"), f.get("original_name")):
            native = [f["native_level"]] if f.get("native_level") else list(f.get("native_levels") or [])
            for lv in native:
                try:
                    if set(levels.to_global(lv, j.get("country", ""))) & set(SUBMUNICIPAL_RUNGS):
                        return True
                except (KeyError, FileNotFoundError):
                    pass
            return False
    return False


def _cell_ids(cells) -> np.ndarray:
    a = np.asarray(cells)
    if a.dtype.kind in "iu":
        return a.astype(np.uint64)
    import h3ronpy

    return np.asarray(h3ronpy.cells_parse([str(c) for c in a])).astype(np.uint64)


def common_column(name: str, layers: Sequence[SourceLayer], cells: Any, rules: Optional[ResolutionRules] = None) -> pd.DataFrame:
    """The source-free column ``name`` on H3 cells.

    Args:
        name: Name of the common column.
        layers: The sources (``SourceLayer``).
        cells: H3 cells (uint64 ids or hex strings), the layer being built.
        rules: ``geohierarchy.resolution.ResolutionRules`` for the labels (``None`` = defaults).

    Returns:
        DataFrame (one row per cell, in order) with ``name``, ``<name>_source`` (the layer's name, "" where none) and ``<name>_resolution`` (label, -1 where none).
    """
    ids = _cell_ids(cells)
    vals, ress = [], []
    for ly in layers:
        at = polygon_at_cells(ly.polygons, ids)
        v = polygon_values_at_cells(ly.polygons, ids, [ly.column], at)[ly.column].to_numpy(float)
        vals.append(v)
        ress.append(cell_resolution(ly.polygons, ids, ly.labels_of(rules), at))
    return _pack(name, layers, vals, ress)


def common_column_polygons(name: str, layers: Sequence[SourceLayer], targets: gpd.GeoDataFrame, rules: Optional[ResolutionRules] = None) -> pd.DataFrame:
    """The source-free column ``name`` on a polygon layer (municipalities, districts ...): each polygon takes the value of the source polygon that holds its representative point.

    Args:
        name: Name of the common column.
        layers: The sources.
        targets: GeoDataFrame of the polygons being built.
        rules: Resolution rules (``None`` = defaults).

    Returns:
        DataFrame in the order of ``targets`` with ``name``, ``<name>_source`` and ``<name>_resolution``.
    """
    pts = gpd.GeoDataFrame(geometry=targets.to_crs(4326).geometry.representative_point(), crs=4326)
    vals, ress = [], []
    for ly in layers:
        p = ly.polygons[[ly.column, "geometry"]].to_crs(4326).reset_index(drop=True)
        j = gpd.sjoin(pts, p, how="left", predicate="within")
        j = j[~j.index.duplicated()]
        vals.append(pd.to_numeric(j[ly.column], errors="coerce").to_numpy(float))
        lab = ly.labels_of(rules)
        ix = j["index_right"].to_numpy()
        ress.append(np.where(np.isfinite(ix), lab[np.nan_to_num(ix).astype(int)], -1).astype(np.int8))
    return _pack(name, layers, vals, ress)


def _pack(name, layers, vals, ress) -> pd.DataFrame:
    quality = [ly.quality for ly in layers]
    value, src, res = rs.coalesce(vals, ress, quality=quality, submunicipal=[ly.is_submunicipal for ly in layers])
    names = np.array([ly.name for ly in layers] + [""], dtype=object)
    out = pd.DataFrame({name: value, f"{name}_source": names[np.where(src >= 0, src, len(layers))], f"{name}_resolution": res})
    pick = np.where(src >= 0, src, len(layers))
    for a in sorted({k for ly in layers for k in (ly.attrs or {})}):
        vals_a = np.array([str((ly.attrs or {}).get(a, "")) for ly in layers] + [""], dtype=object)
        out[f"{name}_{a}"] = vals_a[pick]
    return out
