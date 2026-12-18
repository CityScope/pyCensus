"""Do the residuals of a model cluster in space? If they do, a geographic term (region effects, a smooth surface) is worth adding."""
from __future__ import annotations

import numpy as np

from ._deps import need


def residual_moran(x: np.ndarray, y: np.ndarray, residual: np.ndarray, weight: np.ndarray | None = None, k: int = 8, sample: int = 100000, seed: int = 0) -> dict:
    """Moran's I of the residuals with k nearest neighbours and a permutation test.

    Args:
        x: Easting in metres (projected CRS).
        y: Northing in metres.
        residual: Model residuals.
        weight: Optional weights for the mean.
        k: Neighbours.
        sample: Maximum rows used.
        seed: Random seed.

    Returns:
        dict I, perm_mean, perm_sd, z, n. I near 0 = no spatial structure left.

    Example:
        >>> rng = np.random.default_rng(0); x, y = rng.uniform(0, 1e4, (2, 500))
        >>> abs(residual_moran(x, y, rng.normal(size=500))["I"]) < 0.2
        True
    """
    sp, = need("scipy.spatial")
    r = np.asarray(residual, float)
    xy = np.column_stack([x, y])
    ok = np.isfinite(r) & np.isfinite(xy).all(1)
    idx = np.where(ok)[0]
    rng = np.random.default_rng(seed)
    if len(idx) > sample:
        idx = rng.choice(idx, sample, replace=False)
    r = r[idx] - np.average(r[idx], weights=None if weight is None else np.asarray(weight, float)[idx])
    nb = sp.cKDTree(xy[idx]).query(xy[idx], k + 1)[1][:, 1:]
    I = float((r[:, None] * r[nb]).sum() / (r ** 2).sum() / k)
    perm = [float((r[:, None] * rng.permutation(r)[nb]).sum() / (r ** 2).sum() / k) for _ in range(30)]
    return {"I": I, "perm_mean": float(np.mean(perm)), "perm_sd": float(np.std(perm)), "z": (I - np.mean(perm)) / (np.std(perm) + 1e-12), "n": int(len(r))}
