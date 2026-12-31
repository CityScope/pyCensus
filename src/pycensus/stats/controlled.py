"""Which variables go with a target once a control (density, say) is taken into account.

Gain: rise of held-out R2 when the variable joins a smooth curve of the log control. Influence: target per SD of the variable at the same control,
relative to the target per SD of the control.

    out = correlation(target, control, weight, {"poverty_share": x}, groups)

A variable of large units looks stronger than the same data at a fine resolution, because averages of large areas hide what differs inside them. The
variables named in ``coarse`` are corrected: the fine variables are averaged over the same units, and the median rise of their influence is divided out
(``docs/theory/resolution.md``).

With ``places`` every place is compared only with itself: place means are taken out of the target, the control and the variables.
"""
from __future__ import annotations

from typing import Mapping, Optional, Sequence

import numpy as np

from . import design, partial
from .folds import MIN_GROUPS
from .local import add_local, local_r2

SAME_R = 0.995   # |correlation| from which two columns are the same data
MIN_ROWS = 300
MAX_ROWS = 60_000
MIN_UNITS, MIN_REFERENCES, MAX_REFERENCES = 30, 8, 40   # units of a coarse variable; fine variables that tell its correction
FINE = 2   # lowest resolution label read (geohierarchy.resolution.MEDIUM)


class _Study:
    """The rows used and the density-only fit."""

    def __init__(self, target: np.ndarray, control: np.ndarray, weight: np.ndarray, groups: np.ndarray, idx: np.ndarray,
                 places: Optional[np.ndarray] = None) -> None:
        self.idx = idx
        self.w = weight[idx]
        self.places = None if places is None else np.unique(places[idx], return_inverse=True)[1]
        every = np.ones(len(idx), bool)
        log = np.log(control[idx])
        self.y, self.log = self.within(target[idx], every), self.within(log, every)
        self.groups = np.unique(groups[idx], return_inverse=True)[1]
        self.base = self.within(design.spline_basis(log, 6, True), every)
        self.r2_base = partial.heldout_ridge_r2(self.base, self.y, self.w, self.groups, False)
        self.reference = float(partial.partial_slopes(self.y, design.standardise(self.log, self.w)[:, None], None, self.w)[0])

    def within(self, values: np.ndarray, keep: np.ndarray) -> np.ndarray:
        """``values`` of the rows ``keep`` less the mean of their place; as they are without places."""
        return values if self.places is None else design.group_demean(values, self.w[keep], self.places[keep])

    def enough(self, keep: np.ndarray) -> bool:
        """Whether the rows ``keep`` can be fitted."""
        return keep.sum() >= MIN_ROWS and len(np.unique(self.groups[keep])) >= MIN_GROUPS

    def r2(self, keep: np.ndarray, extra: Optional[np.ndarray] = None) -> float:
        """Held-out R2 on ``keep`` of the control curve plus ``extra`` columns."""
        if extra is None and keep.all():
            return self.r2_base
        X = self.base[keep] if extra is None else np.hstack([self.base[keep], extra])
        return partial.heldout_ridge_r2(X, self.y[keep], self.w[keep], self.groups[keep], False)


def _rows(target: np.ndarray, control: np.ndarray, weight: np.ndarray, seed: int) -> np.ndarray:
    """Positions with a target, a positive control and weight; at most ``MAX_ROWS``."""
    idx = np.flatnonzero(np.isfinite(target) & np.isfinite(control) & (control > 0) & np.isfinite(weight) & (weight > 0))
    if len(idx) > MAX_ROWS:
        idx = np.sort(np.random.default_rng(seed).choice(idx, MAX_ROWS, replace=False))
    return idx


def _variable(study: _Study, name: str, values: np.ndarray, resolution: Optional[np.ndarray], min_resolution: int,
              weight: np.ndarray, used: np.ndarray) -> Optional[tuple]:
    """``(result, filled values, rows)`` of one variable, or None when it cannot be read."""
    has = used & np.isfinite(values)
    good = has if resolution is None else has & (resolution >= min_resolution)
    total = float(weight[used].sum())
    keep = np.ones(len(study.idx), bool) if resolution is None else resolution[study.idx] >= min_resolution
    if resolution is not None and not study.enough(keep):
        return None
    x = values[study.idx]
    fin = np.isfinite(x) & keep
    if fin.sum() / keep.sum() < 0.7 or np.nanstd(x[keep]) == 0:
        return None
    xk = np.where(fin, x, np.average(x[fin], weights=study.w[fin]))[keep]
    inside = study.within(xk, keep)
    if np.std(inside) <= 1e-9 * np.std(xk):   # one value per place
        return None
    z = design.standardise(inside, study.w[keep])
    gain = study.r2(keep, study.within(design.spline_basis(xk, 4, True), keep)) - study.r2(keep)
    slope = float(partial.partial_slopes(study.y[keep], z[:, None], study.base[keep], study.w[keep])[0])
    row = {"name": name, "gain": float(gain), "slope": slope, "influence": slope / study.reference if study.reference else float("nan"),
           "n": int(keep.sum()), "cover": round(float(weight[has].sum()) / total, 3), "cover_ok": round(float(weight[good].sum()) / total, 3),
           "res_known": resolution is not None}
    return row, xk, keep


def _factor(study: _Study, values: np.ndarray, rows: Sequence[dict], columns: dict, weight: np.ndarray, used: np.ndarray, known: dict) -> Optional[tuple]:
    """``(influence, gain, units)``: how many times stronger the fine variables look when averaged over the units of a coarse one (cells of equal value).

    None with fewer than ``MIN_UNITS`` units or ``MIN_REFERENCES`` fine variables. ``known``: results of units already seen.
    """
    x = values[study.idx]
    fin = np.isfinite(x)
    unit = np.unique(np.where(fin, x, np.nan), return_inverse=True)[1]
    first = np.unique(unit, return_index=True)[1]
    unit = np.argsort(np.argsort(first))[unit]      # numbered as they come, so equal units give equal numbers
    n, key = len(first) - int(not fin.all()), unit.tobytes()
    if n < MIN_UNITS:
        return None
    if key in known:
        return known[key]
    people, fine, coarse = np.bincount(unit, study.w), [], []
    whole = [r for r in rows if columns[r["name"]][1].all()]
    for row in sorted(whole, key=lambda r: -abs(r["influence"]))[:MAX_REFERENCES]:
        mean = np.full(len(values), np.nan)
        mean[study.idx] = (np.bincount(unit, study.w * columns[row["name"]][0]) / people)[unit]
        found = _variable(study, row["name"], mean, None, 0, weight, used)
        if found:
            fine.append((row["slope"], max(row["gain"], 0)))
            coarse.append((found[0]["slope"], max(found[0]["gain"], 0)))
    if len(fine) < MIN_REFERENCES:
        known[key] = None
        return None
    a, b = np.array(fine), np.array(coarse)
    slope = float(np.median(b[:, 0] / np.where(a[:, 0] == 0, np.nan, a[:, 0])))
    gain = float(b[:, 1].sum() / a[:, 1].sum()) if a[:, 1].sum() > 0 else 1.0
    known[key] = (max(slope, 1.0), max(gain, 1.0), n) if np.isfinite(slope) else None
    return known[key]


def _full(study: _Study, column: tuple) -> np.ndarray:
    """A variable back on all study rows (NaN where not read)."""
    out = np.full(len(study.idx), np.nan)
    out[column[1]] = column[0]
    return out


def _distinct(study: _Study, rows: list, columns: dict, top: int) -> list:
    """The best ``top`` rows without near copies of a better one."""
    keep: list = []
    for row in sorted(rows, key=lambda r: -r["gain"]):
        a = _full(study, columns[row["name"]])
        for other in keep:
            b = _full(study, columns[other["name"]])
            both = np.isfinite(a) & np.isfinite(b)
            if both.sum() >= MIN_ROWS and np.std(a[both]) > 0 and np.std(b[both]) > 0 and abs(np.corrcoef(a[both], b[both])[0, 1]) >= SAME_R:
                break
        else:
            keep.append(row)
        if len(keep) >= top:
            break
    return keep


def _top_five(study: _Study, rows: list, columns: dict) -> tuple:
    """``(R2 with the top five on all rows, the columns [log control, top five], rows where all were read)``."""
    names = [r["name"] for r in rows[:5]]
    common = np.ones(len(study.idx), bool)
    for name in names:
        common &= columns[name][1]
    if not names or common.mean() < 0.7 or not study.enough(common):
        return study.r2_base, None, common
    base = study.r2(common)
    extra = study.within(np.hstack([design.spline_basis(_full(study, columns[n])[common], 4, True) for n in names]), common)
    share = (study.r2(common, extra) - base) / (1 - base)
    X = np.column_stack([study.log[common] - study.log[common].mean()] + [study.within(_full(study, columns[n])[common], common) for n in names])
    return max(float(study.r2_base + share * (1 - study.r2_base)), float(study.r2_base)), X, common


def correlation(target: np.ndarray, control: np.ndarray, weight: np.ndarray, variables: Mapping[str, np.ndarray], groups: np.ndarray,
                top: int = 12, seed: int = 0, resolution: Optional[Mapping[str, np.ndarray]] = None, min_resolution: int = FINE,
                lon: Optional[np.ndarray] = None, lat: Optional[np.ndarray] = None, local_top: int = 12, anchors: int = 60,
                places: Optional[np.ndarray] = None, coarse: Sequence[str] = ()) -> Optional[dict]:
    """Held-out gain and influence of each variable beyond a control.

    Args:
        target: Value explained, per cell.
        control: Positive control (people per km2); its log is used.
        weight: Weight per cell.
        variables: ``name -> values``; missing cells take the mean.
        groups: Spatial block per cell (:func:`~.folds.spatial_groups`).
        top: Variables kept.
        seed: Seed of the subsample above ``MAX_ROWS``.
        resolution: ``name -> resolution label per cell``; a variable is read only where at least ``min_resolution``.
        min_resolution: Lowest label.
        lon: Longitudes, for the local reading.
        lat: Latitudes.
        local_top: Variables read locally (multiscale GWR).
        anchors: Local models.
        coarse: Variables of large units; their influence and gain are divided by ``factor``, the rise of the fine variables over the same units. Left out
            with too few units; not read locally nor in ``r2_top``.
        places: Place of each cell (a city, a country); effects are then those inside the places, and the R2 is of the differences inside them.

    Returns:
        ``{"n", "r2_density", "r2_top", "r2_top_local", "reference_slope", "variables", "min_resolution"}``, or None with too few cells or blocks.
    """
    y, d, w, g = (np.asarray(a) for a in (target, control, weight, groups))
    y, d, w = y.astype(float), d.astype(float), w.astype(float)
    used = np.isfinite(y) & np.isfinite(d) & (d > 0) & np.isfinite(w) & (w > 0)
    if used.sum() < MIN_ROWS or len(np.unique(g[used])) < MIN_GROUPS:
        return None
    study = _Study(y, d, w, g, _rows(y, d, w, seed), None if places is None else np.asarray(places))
    rows, columns = [], {}
    for name, values in variables.items():
        if name in coarse:
            continue
        res = None if resolution is None or name not in resolution else np.asarray(resolution[name])
        found = _variable(study, name, np.asarray(values, float), res, min_resolution, w, used)
        if found:
            rows.append(found[0])
            columns[name] = found[1:]
    if not rows:
        return None
    keep, known = _distinct(study, rows, columns, top), {}
    fine = list(rows)
    for name in (n for n in coarse if n in variables):
        values = np.asarray(variables[name], float)
        by = _factor(study, values, fine, columns, w, used, known)
        found = _variable(study, name, values, None, min_resolution, w, used) if by else None
        if found:
            row = found[0]
            row.update(gain=row["gain"] / by[1], slope=row["slope"] / by[0], influence=row["influence"] / by[0], factor=round(by[0], 3), gain_factor=round(by[1], 3), units=by[2])
            rows.append(row)
            columns[name] = found[1:]
    whole = _distinct(study, rows, columns, top) if len(rows) > len(fine) else keep
    located = lon is not None and lat is not None
    where = (np.asarray(lon, float)[study.idx], np.asarray(lat, float)[study.idx]) if located else None
    if located:
        add_local(study, keep[:local_top], columns, where, seed, anchors)
    r2_top, X, common = _top_five(study, keep, columns)
    local = local_r2(study, X, common, where, seed, anchors) if located and X is not None else None
    if local is not None:   # on all rows, as ``r2_top``
        both = study.r2(common)
        local = float(study.r2_base + (local - both) / (1 - both) * (1 - study.r2_base))
    return {"n": int(len(study.idx)), "r2_density": float(study.r2_base), "r2_top": float(r2_top),
            "r2_top_local": local, "reference_slope": study.reference, "variables": whole,
            "min_resolution": int(min_resolution) if resolution is not None else None}
