"""Buffer densities (people, workplaces, people + workplaces per km2 within a radius) from point data such as H3 cells carrying people and workplaces, and the choice of radius."""
from __future__ import annotations
import numpy as np
import pandas as pd
from ._deps import need
from .design import spline_basis


def buffer_densities(lon: np.ndarray, lat: np.ndarray, population: np.ndarray, workplaces: np.ndarray, unit_lon: np.ndarray, unit_lat: np.ndarray,
                     radii_km: tuple[float, ...] = (0.5, 1, 1.5, 2, 3, 4, 5, 6, 8, 10), crs: str = "EPSG:5070", grid_m: float = 500.0) -> pd.DataFrame:
    """Log density of people, workplaces and both within a radius of every unit, from point data (e.g. H3 cells).

    The points go on a ``grid_m`` raster smoothed with a circular window (same for every radius, so radii are comparable).

    Args:
        lon: Longitude of the points.
        lat: Latitude of the points.
        population: People per point.
        workplaces: Workplaces per point.
        unit_lon: Longitude of the units to describe.
        unit_lat: Latitude of the units.
        radii_km: Radii.
        crs: Equal-area CRS of the study area (default: contiguous US).
        grid_m: Raster cell in metres.

    Returns:
        Columns ``pop_<r>``, ``workplaces_<r>``, ``popworkplaces_<r>`` = log1p(density per km2), one row per unit.

    Example:
        >>> rng = np.random.default_rng(0); lon = rng.uniform(-100, -99.9, 500); lat = rng.uniform(40, 40.1, 500)
        >>> list(buffer_densities(lon, lat, np.ones(500), np.ones(500), lon[:3], lat[:3], (1,)).columns)
        ['pop_1', 'workplaces_1', 'popworkplaces_1']
    """
    pj, = need("pyproj"); sig, = need("scipy.signal")
    t = pj.Transformer.from_crs(4326, crs, always_xy=True)
    x, y = t.transform(np.asarray(lon), np.asarray(lat)); ux, uy = t.transform(np.asarray(unit_lon), np.asarray(unit_lat))
    x0, y0 = x.min(), y.min(); ix = ((x - x0) / grid_m).astype(np.int32); iy = ((y - y0) / grid_m).astype(np.int32); shape = (iy.max() + 1, ix.max() + 1)
    G = {}
    for name, v in (("pop", population), ("workplaces", workplaces)):
        g = np.zeros(shape, np.float32); np.add.at(g, (iy, ix), np.nan_to_num(np.asarray(v, float)).astype(np.float32)); G[name] = g
    bi = np.clip(((ux - x0) / grid_m).astype(int), 0, shape[1] - 1); bj = np.clip(((uy - y0) / grid_m).astype(int), 0, shape[0] - 1); out = {}; km = grid_m / 1000.0
    for r in radii_km:
        k = int(np.ceil(r / km)); a, b = np.mgrid[-k:k + 1, -k:k + 1]; K = (((a * km) ** 2 + (b * km) ** 2) <= r * r).astype(np.float32); area = K.sum() * km * km
        P = sig.fftconvolve(G["pop"], K, mode="same")[bj, bi] / area; J = sig.fftconvolve(G["workplaces"], K, mode="same")[bj, bi] / area
        out[f"pop_{r}"] = np.log1p(np.maximum(P, 0)); out[f"workplaces_{r}"] = np.log1p(np.maximum(J, 0)); out[f"popworkplaces_{r}"] = np.log1p(np.maximum(P + J, 0))
    return pd.DataFrame(out)


def scan_radii(D: pd.DataFrame, y: np.ndarray, w: np.ndarray, groups: np.ndarray, folds: int = 5) -> pd.DataFrame:
    """Which radius and kind (people, workplaces, both) of density explains the outcome best on its own.

    Args:
        D: Density columns (see ``buffer_densities``).
        y: Outcome.
        w: Weights.
        groups: Group (metro) per row; folds are whole groups.
        folds: Group folds.

    Returns:
        Held-out R2 (``r2``) and R2 inside groups (``r2_within_group``) per column, best first.
    """
    lin, ms = need("sklearn.linear_model", "sklearn.model_selection"); from .metrics import weighted_r2_score as _wr2
    from .design import group_demean
    y = np.asarray(y, float); w = np.asarray(w, float); gi = pd.factorize(np.asarray(groups))[0]; rows = []
    for c in D:
        M = spline_basis(D[c].to_numpy(), 6, quantile=True); pred = np.zeros(len(y))
        for tr, te in ms.GroupKFold(folds).split(M, y, gi):
            pred[te] = lin.Ridge(alpha=1e-3).fit(M[tr], y[tr], sample_weight=w[tr]).predict(M[te])
        rows.append((c, _wr2(y, pred, w), _wr2(group_demean(y, w, gi), group_demean(pred, w, gi), w)))
    return pd.DataFrame(rows, columns=["column", "r2", "r2_within_group"]).set_index("column").sort_values("r2", ascending=False)
