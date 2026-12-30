"""Data published on an OLDER census geometry -> the latest geometry (project rule: every dataset lives on the most recent census geometry).

    from pycensus.vintage import resample_to_latest
    out, report = resample_to_latest(old_polygons, new_polygons, count_cols=["population", "households"], mean_cols=["incomeMedian"],
                                     mean_weight="population", weights=built_area_points)

Method (areal interpolation with an ancillary layer):
  * old and new polygons are intersected; every piece is weighted by the ancillary layer inside it: ``weights`` = a GeoDataFrame of points with a ``w`` column (built floor area of
    H3 cells or buildings, the same weights as ``geohierarchy.cell_resample``; population density points are the fallback). A piece with no ancillary weight takes its area, scaled so a unit
    without any ancillary weight is split by area alone;
  * each old unit's counts are split over its pieces in proportion to the piece weights (shares add up to 1 inside the old unit: every count is conserved, also where the
    new geometry does not cover the old unit completely: ``report['covered_share']`` says how much of the old total reached a new unit);
  * counts of a new unit = sum of its pieces; means / medians / shares of a new unit = average of the old values weighted by the piece's share of ``mean_weight`` (people, workplaces ...).
Identical units (same id, same geometry) are not split: they keep their values.
"""
from __future__ import annotations
from typing import Iterable

from typing import Optional, Sequence, Tuple

import re

import geopandas as gpd
import numpy as np
import pandas as pd


def resample_to_latest(old: gpd.GeoDataFrame, new: gpd.GeoDataFrame, count_cols: Sequence[str] = (), mean_cols: Sequence[str] = (), mean_weight: Optional[str] = None,
                       weights: Optional[gpd.GeoDataFrame] = None, id_col: str = "GEOID") -> Tuple[gpd.GeoDataFrame, dict]:
    """Resample the columns of an old census geometry onto the newest one: counts are split by area (or ``weights``), means weighted by ``mean_weight``."""
    crs = old.estimate_utm_crs()
    o = old[[id_col, *count_cols, *[c for c in mean_cols if c not in count_cols], *([mean_weight] if mean_weight and mean_weight not in count_cols and mean_weight not in mean_cols else []), "geometry"]].to_crs(crs).rename(columns={id_col: "_old"})
    n = new[[id_col, "geometry"]].to_crs(crs).rename(columns={id_col: "_new"})
    o["geometry"] = o.geometry.make_valid()
    n["geometry"] = n.geometry.make_valid()
    pieces = gpd.overlay(o[["_old", "geometry"]], n, how="intersection", keep_geom_type=True)
    pieces = pieces[pieces.geometry.area > 0].reset_index(drop=True)
    pieces["_area"] = pieces.geometry.area
    pieces["_w"] = 0.0
    if weights is not None and len(weights):
        pts = weights.to_crs(crs)[["w", "geometry"]]
        j = gpd.sjoin(pts, pieces[["geometry"]], how="inner", predicate="within")
        pieces["_w"] = j.groupby("index_right")["w"].sum().reindex(pieces.index).fillna(0.0).to_numpy()
    tot_w = pieces.groupby("_old")["_w"].transform("sum")
    tot_a = pieces.groupby("_old")["_area"].transform("sum")
    pieces["share"] = np.where(tot_w > 0, pieces["_w"] / tot_w.where(tot_w > 0, 1.0), pieces["_area"] / tot_a)
    pieces = pieces.merge(o.drop(columns="geometry"), on="_old")
    ids = pd.Index(new[id_col].astype(str).unique(), name=id_col)
    unit, share = ids.get_indexer(pieces["_new"].astype(str)), pieces["share"].to_numpy(float)
    total = lambda x: np.bincount(unit, x, len(ids))   # noqa: E731
    value = lambda c: pd.to_numeric(pieces[c]).to_numpy(float, na_value=np.nan)   # noqa: E731
    cols = {c: total(np.nan_to_num(value(c), posinf=np.inf, neginf=-np.inf) * share) for c in count_cols}
    weight = np.nan_to_num(value(mean_weight)) * share if mean_weight else share
    for c in mean_cols:
        v = value(c)
        den = total(np.where(np.isnan(v), 0.0, weight))
        cols[c] = np.divide(total(np.nan_to_num(v) * weight), den, out=np.full(len(ids), np.nan), where=den > 0)
    out = pd.DataFrame(cols, index=ids).reset_index()
    out = new[[id_col, "geometry"]].assign(**{id_col: new[id_col].astype(str)}).merge(out, on=id_col, how="left")
    reached = set(pieces["_old"])
    rep = {"old_units": int(len(o)), "old_units_unreached": int((~o["_old"].isin(reached)).sum())}
    for c in count_cols:
        a, b = float(pd.to_numeric(old[c], errors="coerce").sum()), float(out[c].sum())
        rep[f"{c}_conserved"] = (b / a) if a else float("nan")
    rep["covered_share"] = {c: rep[f"{c}_conserved"] for c in count_cols}
    return gpd.GeoDataFrame(out, geometry="geometry", crs=new.crs), rep


def _unchanged(old: gpd.GeoDataFrame, new: gpd.GeoDataFrame, id_col: str, min_iou: float) -> pd.Index:
    """Ids present in both layers whose polygons overlap by at least ``min_iou`` (intersection over union): the unit is the same one."""
    crs = old.estimate_utm_crs()
    o = old.set_index(id_col).to_crs(crs).geometry
    n = new.set_index(id_col).to_crs(crs).geometry
    ids = o.index.intersection(n.index)
    a, b = o.loc[ids].make_valid(), n.loc[ids].make_valid()
    inter = a.intersection(b, align=False).area
    union = a.union(b, align=False).area
    return ids[(inter / union.where(union > 0)).fillna(0).to_numpy() >= min_iou]


def to_latest(values: pd.DataFrame, old: gpd.GeoDataFrame, new: gpd.GeoDataFrame, count_cols: Sequence[str], mean_cols: Sequence[str] = (), mean_weight: Optional[str] = None,
              weights: Optional[gpd.GeoDataFrame] = None, id_col: str = "GEOID", min_iou: float = 0.95, unchanged: Optional[pd.Index] = None) -> Tuple[pd.DataFrame, dict]:
    """Values keyed by the ids of an OLDER geometry (``old``) -> values keyed by the ids of the latest one (``new``).

    Units whose id exists in both layers with the same shape (IoU >= ``min_iou``) keep their values; the others (split, merged, redrawn, renumbered) are resampled with
    :func:`resample_to_latest`. Returns the table (``id_col`` + the columns) and a report: ``same``, ``resampled`` (old units), ``new_units_filled`` and the conservation of every count of the
    resampled part. ``unchanged``: the ids already known to have kept their shape (several tables on the same two layers). Nothing is dropped for lack of a matching id (the failure of a plain join on the code)."""
    cols = [*count_cols, *[c for c in mean_cols if c not in count_cols], *([mean_weight] if mean_weight and mean_weight not in count_cols and mean_weight not in mean_cols else [])]
    v = values[[id_col, *cols]].copy()
    v[id_col] = v[id_col].astype(str)
    o = old[[id_col, "geometry"]].assign(**{id_col: old[id_col].astype(str)}).merge(v, on=id_col, how="inner")
    o = gpd.GeoDataFrame(o, geometry="geometry", crs=old.crs)
    n = new[[id_col, "geometry"]].assign(**{id_col: new[id_col].astype(str)})
    same = _unchanged(o[[id_col, "geometry"]], n, id_col, min_iou) if unchanged is None else unchanged[unchanged.isin(o[id_col])]
    kept = v[v[id_col].isin(same)]
    o_ch = o[~o[id_col].isin(same)]
    n_ch = n[~n[id_col].isin(same)]
    rep = {"same": int(len(same)), "resampled": int(len(o_ch)), "new_units_filled": int(len(n_ch))}
    if len(o_ch) and len(n_ch):
        res, r = resample_to_latest(o_ch, n_ch, count_cols, mean_cols, mean_weight, weights, id_col)
        rep.update({k: v_ for k, v_ in r.items() if k.endswith("_conserved") or k == "old_units_unreached"})
        res = pd.DataFrame(res.drop(columns="geometry"))
        res = res[res[[c for c in cols if c != mean_weight] or cols].notna().any(axis=1)]
        out = pd.concat([kept, res], ignore_index=True)
    else:
        out = kept
    return out, rep


def schema_types() -> dict:
    """feature_name -> type (count / mean / median / share / ...) of the global schema."""
    import json
    from pathlib import Path
    return {f["feature_name"]: f.get("type", "") for f in json.loads((Path(__file__).parent / "census" / "global_schema.json").read_text(encoding="utf-8"))}


_NOT_COUNT = re.compile(r"(Mean|Median|Share|share|Rate|rate|Index|index|Density|density|Percent|percent|Ratio|ratio|Average|average|Years|_pct|Speed|speed|Price|price|Rent|rent|Value|value)")


def split_columns(columns: Sequence[str]) -> Tuple[list, list]:
    """(count columns, other numeric columns): a column is a count when its global feature (name or name without the source prefix) is a count; unknown names are means unless they end like a count."""
    types = schema_types()
    counts, means = [], []
    for c in columns:
        t = types.get(c) or types.get(c.split("_", 1)[-1]) or ""
        if not t:                               # a source-specific column: a count unless its name says it is an average, share, rate, index or density
            t = "mean" if _NOT_COUNT.search(c) else "count"
        (counts if t == "count" else means).append(c)
    return counts, means


def fold_unmatched(values: pd.DataFrame, matched_ids: Iterable, parent_len: int, count_cols: Sequence[str], weight_col: Optional[str] = None, id_col: str = "GEOID") -> Tuple[pd.DataFrame, dict]:
    """Rows whose unit has no geometry in the latest layer (a block of the census that the boundary file of another vintage lacks) hand their COUNTS to the units of the same
    parent (the first ``parent_len`` characters of the id: AGEB, tract) that do have one, in proportion to ``weight_col`` (equal shares when it is 0). Counts are conserved per parent;
    a parent with no unit left cannot place them (reported). Non-count columns of the unmatched rows are dropped with the rows."""
    ids = values[id_col].astype(str)
    ok = ids.isin(set(map(str, matched_ids)))
    keep = values[ok].copy()
    lost = values[~ok]
    if lost.empty:
        return keep, {"unmatched_rows": 0, "unplaced_rows": 0}
    pk_k, pk_l = ids[ok].str[:parent_len], ids[~ok].str[:parent_len]
    w = pd.to_numeric(keep[weight_col], errors="coerce").fillna(0.0) if weight_col and weight_col in keep.columns else pd.Series(0.0, index=keep.index)
    wsum = w.groupby(pk_k).transform("sum")
    n = w.groupby(pk_k).transform("size")
    share = np.where(wsum > 0, w / wsum.where(wsum > 0, 1.0), 1.0 / n)
    placed = set(pk_k)
    for c in count_cols:
        add = pd.to_numeric(lost[c], errors="coerce").fillna(0.0).groupby(pk_l).sum()
        keep[c] = pd.to_numeric(keep[c], errors="coerce") + (pk_k.map(add).fillna(0.0).to_numpy() * share)
    return keep, {"unmatched_rows": int(len(lost)), "unplaced_rows": int((~pk_l.isin(placed)).sum())}


def schema_universe_chain(name: str) -> list:
    """The column itself, then its universe (``relative_to`` of the global schema), then that one's universe ...: ['laborForce', 'workingAgePopulation', 'population']."""
    import json
    from pathlib import Path
    rel = {f["feature_name"]: f.get("relative_to") for f in json.loads((Path(__file__).parent / "census" / "global_schema.json").read_text(encoding="utf-8"))}
    chain, cur = [name], name
    while rel.get(cur) and rel[cur] not in chain:
        cur = rel[cur]
        chain.append(cur)
    return chain
