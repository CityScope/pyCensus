"""Relations that change from place to place: geographically weighted regression and partial pooling of group coefficients (multilevel with random slopes).

A census variable can act differently in different places (the share of university graduates goes with more transit in a US city and with less in a Chilean one). A single
coefficient then averages opposite effects; these models let the coefficient vary and are scored on places and blocks they have not seen.

    from pycensus.stats import varying
    m = varying.gwr_fit(X, y, w, lon, lat, anchors=150, neighbours=2000)      # one weighted regression around each anchor point
    pred = m.predict(X_new, lon_new, lat_new)                                   # each row uses the coefficients of the anchors around it
    gain = varying.gwr_heldout_r2(X, y, w, lon, lat, blocks)                    # held out by spatial block, compared with the global fit
    pp = varying.partial_pooling_fit(X, y, w, groups, shrink=3.0)               # a coefficient per group, pulled towards the pooled one (random slopes)
    pred = pp.predict(X_new, groups_new)                                        # a group not in the fit gets the pooled coefficients (or those of its ``parent`` group)

``shrink`` of the partial pooling is the weight of the pull towards the pooled coefficient, in units of the group's own information: 0 = a separate fit per group, large = one fit.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


def _design(X) -> np.ndarray:
    X = np.asarray(X, float)
    X = X.reshape(len(X), -1)
    return np.column_stack([np.ones(len(X)), X])


def _wls(A, y, w, ridge: float = 1e-6, prior=None, lam: float = 0.0) -> np.ndarray:
    """Weighted ridge least squares; ``prior`` / ``lam`` pull the coefficients (not the intercept) towards ``prior`` with weight ``lam``."""
    W = np.sqrt(w)[:, None]
    G = (A * W).T @ (A * W) + ridge * np.eye(A.shape[1])
    b = (A * W).T @ (y * W[:, 0])
    if prior is not None and lam > 0:
        R = lam * np.eye(A.shape[1])
        R[0, 0] = 0.0
        G, b = G + R, b + R @ prior
    return np.linalg.solve(G, b)


def _xy(lon, lat):
    lon, lat = np.asarray(lon, float), np.asarray(lat, float)
    return np.column_stack([lon * np.cos(np.radians(np.mean(lat))) * 111.32, lat * 110.57])   # km


@dataclass
class GWR:
    """Geographically weighted regression at anchor points: ``coef`` (anchors x (1 + variables)), ``xy`` of the anchors and the global coefficients."""

    xy: np.ndarray
    coef: np.ndarray
    global_coef: np.ndarray
    lat0: float
    k: int = 3

    def local_coef(self, lon, lat) -> np.ndarray:
        """Coefficients at each location: inverse-distance mean of the ``k`` nearest anchors."""
        from scipy.spatial import cKDTree

        P = np.column_stack([np.asarray(lon, float) * np.cos(np.radians(self.lat0)) * 111.32, np.asarray(lat, float) * 110.57])
        d, i = cKDTree(self.xy).query(P, k=min(self.k, len(self.xy)))
        d, i = d.reshape(len(P), -1), i.reshape(len(P), -1)
        wt = 1.0 / (d + 0.5)
        wt /= wt.sum(1, keepdims=True)
        return (self.coef[i] * wt[:, :, None]).sum(1)

    def anchors_lonlat(self):
        """``(lon, lat)`` of the anchor points (to draw where the local coefficients were fitted)."""
        return self.xy[:, 0] / (np.cos(np.radians(self.lat0)) * 111.32), self.xy[:, 1] / 110.57

    def predict(self, X, lon, lat) -> np.ndarray:
        """Predictions with the coefficients of each row's location."""
        return np.einsum("ij,ij->i", _design(X), self.local_coef(lon, lat))


def gwr_fit(X, y, w, lon, lat, anchors: int = 150, neighbours: int = 2000, ridge: float = 1e-3, seed: int = 0) -> GWR:
    """Fit one weighted regression around each of ``anchors`` points (k-means centres of the rows), each on its ``neighbours`` nearest rows with a bisquare kernel.

    Args:
        X: Variables (rows x variables). y: Outcome. w: Weights (people).
        lon, lat: Locations. anchors: Number of local models. neighbours: Rows in each local fit (the adaptive bandwidth).
        ridge: Small ridge on the coefficients, for stability where a variable hardly varies. seed: Seed of the anchors.
    """
    from scipy.cluster.vq import kmeans2
    from scipy.spatial import cKDTree

    A, y, w = _design(X), np.asarray(y, float), np.asarray(w, float)
    xy = _xy(lon, lat)
    a = min(anchors, len(y))
    centres, _ = kmeans2(xy, a, seed=np.random.default_rng(seed), minit="++")
    centres = centres[np.isfinite(centres).all(1)]
    tree = cKDTree(xy)
    nb = min(neighbours, len(y))
    coef = np.zeros((len(centres), A.shape[1]))
    glob = _wls(A, y, w, ridge)
    for j, c in enumerate(centres):
        d, i = tree.query(c, k=nb)
        h = d.max() + 1e-9
        k = (1 - (d / h) ** 2) ** 2
        coef[j] = _wls(A[i], y[i], w[i] * k, ridge, prior=glob, lam=ridge * len(i))
    return GWR(centres, coef, glob, float(np.mean(lat)))


def gwr_heldout_r2(X, y, w, lon, lat, blocks, **kw) -> dict:
    """Held-out weighted R2 of the global fit and of the GWR, by leaving out whole spatial blocks (``blocks``: one label per row).

    Returns:
        ``{"global": R2, "gwr": R2, "gain": gwr - global}``.
    """
    X, y, w, blocks = np.asarray(X, float), np.asarray(y, float), np.asarray(w, float), np.asarray(blocks)
    lon, lat = np.asarray(lon, float), np.asarray(lat, float)
    ug = np.unique(blocks)
    folds = np.array_split(np.random.default_rng(0).permutation(ug), 5)
    pg, pl = np.zeros(len(y)), np.zeros(len(y))
    for f in folds:
        te = np.isin(blocks, f)
        tr = ~te
        m = gwr_fit(X[tr], y[tr], w[tr], lon[tr], lat[tr], **kw)
        pg[te] = _design(X[te]) @ m.global_coef
        pl[te] = m.predict(X[te], lon[te], lat[te])
    sst = np.sum(w * (y - np.average(y, weights=w)) ** 2)
    r = lambda p: 1 - np.sum(w * (y - p) ** 2) / sst  # noqa: E731
    return {"global": float(r(pg)), "gwr": float(r(pl)), "gain": float(r(pl) - r(pg))}


@dataclass
class PartialPooling:
    """A coefficient vector per group, pulled towards the pooled one; a group that is not in the fit gets the coefficients of its ``parent`` (a region) or the pooled ones."""

    pooled: np.ndarray
    by_group: dict = field(default_factory=dict)
    by_parent: dict = field(default_factory=dict)

    def coef_of(self, group, parent=None) -> np.ndarray:
        if group in self.by_group:
            return self.by_group[group]
        if parent is not None and parent in self.by_parent:
            return self.by_parent[parent]
        return self.pooled

    def predict(self, X, groups, parents=None) -> np.ndarray:
        """Predictions; ``groups`` per row (and ``parents``: the region of each row's group, for groups not in the fit)."""
        A = _design(X)
        groups = np.asarray(groups)
        pr = [None] * len(groups) if parents is None else list(parents)
        B = np.array([self.coef_of(g, p) for g, p in zip(groups, pr)])
        return np.einsum("ij,ij->i", A, B)


def partial_pooling_fit(X, y, w, groups, parents=None, shrink: float = 3.0, ridge: float = 1e-6) -> PartialPooling:
    """Multilevel regression with random slopes, by shrinkage: the coefficients of a group minimise its weighted squared error plus ``shrink`` x (its information) x the
    squared distance to the coefficients of its parent (the region, pulled towards the pooled fit with the weight of ``shrink`` rows); groups with few or noisy rows stay close to their region.

    Args:
        X, y, w: Variables, outcome, weights. groups: Group of each row (a city, a metro area). parents: Region of each row's group (``None``: no regions).
        shrink: Strength of the pull (0 = separate fits). ridge: Numerical ridge.
    """
    A, y, w, groups = _design(X), np.asarray(y, float), np.asarray(w, float), np.asarray(groups)
    pooled = _wls(A, y, w, ridge)
    pm = PartialPooling(pooled)
    par = None if parents is None else np.asarray(parents)
    if par is not None:
        for p in np.unique(par):
            m = par == p
            pm.by_parent[p] = _wls(A[m], y[m], w[m], ridge, prior=pooled, lam=shrink * float(np.mean(w[m])))   # a region is pulled towards the pooled fit with the weight of ``shrink`` rows
    for g in np.unique(groups):
        m = groups == g
        prior = pm.by_parent[par[m][0]] if par is not None else pooled
        pm.by_group[g] = _wls(A[m], y[m], w[m], ridge, prior=prior, lam=shrink * float(w[m].sum()) / 10.0)
    return pm
