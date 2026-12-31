"""The local reading of :mod:`.controlled`: how a variable's effect changes over the map (:mod:`.varying`)."""
from __future__ import annotations
from typing import Any

from typing import Optional

import numpy as np

from . import design, varying

LOCAL_ROWS = 6000   # cells the local reading uses at most


def _some(n: int, seed: int) -> np.ndarray:
    """Mask of at most ``LOCAL_ROWS`` rows."""
    some = np.zeros(n, bool)
    some[np.random.default_rng(seed).choice(n, LOCAL_ROWS, replace=False) if n > LOCAL_ROWS else slice(None)] = True
    return some


def _own_sizes(study, where: tuple, some: np.ndarray, anchors: int) -> list:
    """Neighbourhood sizes of the intercept and the control, shared by all variables."""
    plain = (study.log[some] - study.log[some].mean(), study.y[some], study.w[some], where[0][some], where[1][some], study.groups[some])
    own = varying.gwr_fit(*plain, anchors=anchors).sizes
    if min(own) < 1 and varying.gwr_heldout_r2(*plain, own, anchors=anchors)["gain"] <= 0:
        own = [1.0, 1.0]
    return list(own)


def _fit(data: tuple, own: list, anchors: int) -> tuple:
    """The model of one variable and the held-out R2 its local coefficient adds."""
    model = varying.gwr_fit(*data, [*own, None], anchors=anchors)
    if model.sizes[2] >= 1:
        return model, 0.0
    held = [varying.gwr_heldout_r2(*data, [*own, size], anchors=anchors)["gwr"] for size in (model.sizes[2], 1.0)]
    if held[0] > held[1]:
        return model, held[0] - held[1]
    return varying.gwr_fit(*data, [*own, 1.0], anchors=anchors), 0.0


def _describe(model, data: tuple, reference: float) -> dict:
    """The ``local_*`` keys of a variable's model."""
    X, _, w, lon, lat = data[:5]
    scale = reference if reference else float("nan")
    influence = model.local_coef(lon, lat)[:, 2] / scale
    order = np.argsort(influence)
    cum = np.cumsum(w[order]) / w.sum()
    out = {"local_influence": [float(influence[order][min(np.searchsorted(cum, p), len(order) - 1)]) for p in (0.1, 0.5, 0.9)],
           "local_positive": float(np.average(influence * np.sign(reference) > 0, weights=w))}
    if model.sizes[2] < 1:
        out["local_km"] = float(f"{model.km[2]:.2g}")
        alon, alat = model.anchors_lonlat()
        out["local_map"] = {"lon": np.round(alon, 4).tolist(), "lat": np.round(alat, 4).tolist(),
                            "influence": np.round(model.coef[:, 2] / scale, 2).tolist()}
    return out


def add_local(study: Any, rows: list, columns: dict, where: tuple, seed: int, anchors: int) -> None:
    """Adds ``local_*`` to each row in place; rows that cannot be fitted keep their one effect.

    Args:
        study: Rows and control fit of :func:`~.controlled.correlation`.
        rows: Variable results.
        columns: ``name -> (values, rows read)``.
        where: ``(lon, lat)`` of the study rows.
        seed: Seed of the sample.
        anchors: Local models.
    """
    some = _some(len(study.idx), seed)
    try:
        own = _own_sizes(study, where, some, anchors)
    except (ValueError, np.linalg.LinAlgError):
        return
    for row in rows:
        values, read = columns[row["name"]]
        at = read & some
        X = np.column_stack([study.log[at] - study.log[at].mean(), design.standardise(study.within(values, read)[some[read]], study.w[at])])
        data = (X, study.y[at], study.w[at], where[0][at], where[1][at], study.groups[at])
        try:
            model, row["local_gain"] = _fit(data, own, anchors)
            row.update(_describe(model, data, study.reference))
        except (ValueError, np.linalg.LinAlgError):
            continue


def local_r2(study: Any, X: np.ndarray, common: np.ndarray, where: tuple, seed: int, anchors: int) -> Optional[float]:
    """Held-out R2 of the control and the top five with coefficients that change over the map.

    Args:
        study: As in :func:`add_local`.
        X: ``[log control, variables]`` on the ``common`` rows.
        common: Rows where all were read.
        where: ``(lon, lat)`` of the study rows.
        seed: Seed of the sample.
        anchors: Local models.

    Returns:
        R2, or None when it cannot be fitted.
    """
    some = _some(len(study.idx), seed)
    at = common & some
    try:
        return float(varying.gwr_heldout_r2(X[some[common]], study.y[at], study.w[at], where[0][at], where[1][at], study.groups[at], anchors=anchors)["gwr"])
    except (ValueError, np.linalg.LinAlgError):
        return None
