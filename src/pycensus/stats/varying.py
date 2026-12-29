"""Relations that change from place to place: geographically weighted regression and partial pooling of group coefficients (multilevel with random slopes).

A census variable can act differently in different places (the share of university graduates goes with more transit in a US city and with less in a Chilean one). A single
coefficient then averages opposite effects; these models let the coefficient vary and are scored on places and blocks they have not seen.

    from pycensus.stats import varying
    m = varying.gwr_fit(X, y, w, lon, lat, blocks)                              # every variable has a neighbourhood size of its own (m.sizes, m.km)
    pred = m.predict(X_new, lon_new, lat_new)                                   # each row uses the coefficients of the anchors around it
    gain = varying.gwr_heldout_r2(X, y, w, lon, lat, blocks)                    # held out by spatial block, compared with the global fit
    pp = varying.partial_pooling_fit(X, y, w, groups, shrink=3.0)               # a coefficient per group, pulled towards the pooled one (random slopes)
    pred = pp.predict(X_new, groups_new)                                        # a group not in the fit gets the pooled coefficients (or those of its ``parent`` group)

``shrink`` of the partial pooling is the weight of the pull towards the pooled coefficient, in units of the group's own information: 0 = a separate fit per group, large = one fit.
"""
from __future__ import annotations
from typing import Any, Optional, Sequence, Tuple

import hashlib
from collections import OrderedDict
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


_KEPT: OrderedDict = OrderedDict()   # the last few results of `_surroundings`: the variables of one study are read on the same rows, so the neighbours are the same


def _kept(make, *key):
    """``make()``, or what it gave for the same arrays and numbers."""
    key = make.__qualname__, *(hashlib.blake2b(np.ascontiguousarray(k).tobytes(), digest_size=16).digest() if isinstance(k, np.ndarray) else k for k in key)
    if key not in _KEPT:
        _KEPT[key] = make()
        while len(_KEPT) > 40:
            _KEPT.popitem(last=False)
    _KEPT.move_to_end(key)
    return _KEPT[key]


SIZES = (0.02, 0.05, 0.1, 0.2, 0.4, 1.0)    # neighbourhood sizes tried, as parts of the rows; 1: one coefficient everywhere
MIN_NEIGHBOURS = 80
SE = 1.5         # standard errors within which a larger neighbourhood is as good
FOLDS, NEAREST, PULL_ROWS = 5, 3, 10        # folds of whole blocks; anchors a row reads its coefficient from; rows' worth of pull of a local coefficient towards the one of the whole area


def _folds(blocks) -> np.ndarray:
    """The fold of every row: whole blocks, the largest first into the fold with fewest rows."""
    _, b, n = np.unique(np.asarray(blocks), return_inverse=True, return_counts=True)
    of, load = np.zeros(len(n), int), np.zeros(FOLDS)
    for k in np.argsort(-n, kind="stable"):
        of[k] = load.argmin()
        load[of[k]] += n[k]
    return of[b]


def _nearest(centres: np.ndarray, xy: np.ndarray) -> tuple:
    """``(numbers, weights)`` of the :data:`NEAREST` anchors of every row (inverse distance, sum 1)."""
    from scipy.spatial import cKDTree

    d, i = cKDTree(centres).query(xy, k=min(NEAREST, len(centres)))
    d, i = d.reshape(len(xy), -1), i.reshape(len(xy), -1)
    wt = 1.0 / (d + 0.5)
    return i, wt / wt.sum(1, keepdims=True)


def _surroundings(xy: np.ndarray, anchors: int, seed: int) -> tuple:
    """The anchor points (k-means centres of the locations); for every size below 1 the rows around each anchor, their bisquare weights and the radius (km); and :func:`_nearest`."""
    def make():
        from scipy.cluster.vq import kmeans2
        from scipy.spatial import cKDTree

        centres, _ = kmeans2(xy, min(anchors, len(xy)), seed=np.random.default_rng(seed), minit="++")
        centres = centres[np.isfinite(centres).all(1)]
        near = {}
        for s in SIZES[:-1]:
            k = min(max(MIN_NEIGHBOURS, int(s * len(xy))), len(xy))
            d, i = cKDTree(xy).query(centres, k=k)
            d, i = d.reshape(len(centres), k), i.reshape(len(centres), k)
            radius = d.max(1, keepdims=True) + 1e-9
            near[s] = i, (1 - (d / radius) ** 2) ** 2, float(np.median(radius))
        return centres, near, _nearest(centres, xy)

    return _kept(make, xy, anchors, seed)


@dataclass
class GWR:
    """Multiscale geographically weighted regression: ``coef`` (anchors x (1 + variables), the intercept first), ``xy`` of the anchors and, of every column, the ``sizes`` of its neighbourhood (part of the rows;
    1: one coefficient everywhere) and its radius ``km`` (NaN for 1)."""

    xy: np.ndarray
    coef: np.ndarray
    global_coef: np.ndarray
    lat0: float
    sizes: list = field(default_factory=list)
    km: list = field(default_factory=list)

    def local_coef(self, lon: np.ndarray, lat: np.ndarray) -> np.ndarray:
        """Coefficients at each location: inverse-distance mean of the nearest anchors."""
        i, wt = _nearest(self.xy, np.column_stack([np.asarray(lon, float) * np.cos(np.radians(self.lat0)) * 111.32, np.asarray(lat, float) * 110.57]))
        return np.einsum("ijk,ij->ik", self.coef[i], wt)

    def anchors_lonlat(self) -> Tuple[np.ndarray, np.ndarray]:
        """``(lon, lat)`` of the anchor points (to draw where the local coefficients were fitted)."""
        return self.xy[:, 0] / (np.cos(np.radians(self.lat0)) * 111.32), self.xy[:, 1] / 110.57

    def predict(self, X: np.ndarray, lon: np.ndarray, lat: np.ndarray) -> np.ndarray:
        """Predictions with the coefficients of each row's location."""
        return np.einsum("ij,ij->i", _design(X), self.local_coef(lon, lat))


def gwr_fit(X: np.ndarray, y: np.ndarray, w: np.ndarray, lon: np.ndarray, lat: np.ndarray, blocks: np.ndarray, sizes: Optional[Sequence] = None, anchors: int = 60, seed: int = 0, rounds: int = 15) -> GWR:
    """Multiscale geographically weighted regression: the coefficient of every column (and the intercept) changes over the map at a scale of its own, from a few streets to not at all.

    The columns are fitted in turn to what the others leave (back-fitting), each around ``anchors`` points on its nearest rows. The size of its neighbourhood is the largest one that predicts blocks of rows left
    out as well as the best size does (within :data:`SE` standard errors of the difference between the folds): a coefficient only changes from place to place where that is reliably better, which keeps the
    result stable.

    Args:
        X: Variables (rows x variables).
        y: Outcome.
        w: Weights (people).
        lon: Longitude of every row.
        lat: Latitude of every row.
        blocks: Spatial block of every row.
        sizes: Of the intercept and every variable, one of :data:`SIZES` or None (found here); default all None.
        anchors: Number of points (k-means centres of the rows).
        seed: Seed of the anchors.
        rounds: Most rounds of back-fitting.
    """
    A, y, w = _design(X), np.asarray(y, float), np.asarray(w, float)
    p = A.shape[1]
    glob = _wls(A, y, w, 1e-9 * float(w.sum()))
    xy = _xy(lon, lat)
    centres, near, (at, share) = _surroundings(xy, anchors, seed)
    fold, na = _folds(blocks), len(centres)
    slots = {s: (np.arange(na)[:, None] * FOLDS + fold[i]).ravel() for s, (i, _, _) in near.items()}
    sizes = list(sizes) if sizes is not None else [None] * p
    fixed = [s is not None for s in sizes]
    info = {}       # (column, size) -> weight of the evidence of every anchor in every fold

    def sums(j, s, r=None):
        """By anchor and fold: sum of w kernel x r, or of w kernel x x."""
        i, k, _ = near[s]
        x = A[:, j]
        v = w * x * (x if r is None else r)
        return np.bincount(slots[s], (v[i] * k).ravel(), na * FOLDS).reshape(na, FOLDS)

    def local(j, s, r, beta):
        """The coefficients of column ``j`` at the anchors: from every fold's other rows, and from all."""
        if (j, s) not in info:
            info[j, s] = sums(j, s)
        N, D = sums(j, s, r), info[j, s]
        pull = PULL_ROWS * float(np.average(D.sum(1))) / near[s][0].shape[1]
        out = (N.sum(1, keepdims=True) - N + pull * beta) / (D.sum(1, keepdims=True) - D + pull)
        return out, (N.sum(1) + pull * beta) / (D.sum(1) + pull)

    spread = lambda c: (c[at] * share).sum(1)   # noqa: E731
    parts, coef = A * glob, np.tile(glob, (na, 1))
    fit = parts.sum(1)
    total = float(np.sum(w * (y - np.average(y, weights=w)) ** 2)) or 1.0
    for turn in range(rounds):
        before = fit.copy()
        for j in range(p):
            x, r = A[:, j], y - fit + parts[:, j]
            xr, xx = np.bincount(fold, w * x * r, FOLDS), np.bincount(fold, w * x * x, FOLDS)
            beta = xr.sum() / max(xx.sum(), 1e-300)
            if not fixed[j] and turn < 4:       # then the sizes stay and the coefficients settle
                other = (xr.sum() - xr) / np.maximum(xx.sum() - xx, 1e-300)
                loss, found = {}, {}
                for s in SIZES:
                    if s < 1:
                        c, found[s] = local(j, s, r, beta)
                        b = (c[at, fold[:, None]] * share).sum(1)
                    else:
                        b = other[fold]
                    loss[s] = np.bincount(fold, w * (r - x * b) ** 2, FOLDS)
                best = min(SIZES, key=lambda s: loss[s].sum())
                for s in SIZES[::-1]:
                    d = loss[s] - loss[best]
                    if s == best or d.sum() <= SE * np.sqrt(FOLDS) * d.std(ddof=1):
                        sizes[j] = s
                        break
            coef[:, j] = beta if sizes[j] == 1 else local(j, sizes[j], r, beta)[1]
            new = x * (beta if sizes[j] == 1 else spread(coef[:, j]))
            fit += new - parts[:, j]
            parts[:, j] = new
        if turn >= (0 if all(fixed) else 4) and np.sum(w * (fit - before) ** 2) < 1e-6 * total:
            break
    return GWR(centres, coef, glob, float(np.mean(lat)), sizes, [near[s][2] if s < 1 else float("nan") for s in sizes])


def gwr_heldout_r2(X: np.ndarray, y: np.ndarray, w: np.ndarray, lon: np.ndarray, lat: np.ndarray, blocks: np.ndarray, sizes: Optional[Sequence] = None, **kw: Any) -> dict:
    """Held-out weighted R2 of one regression for the whole area and of the multiscale one, by leaving out whole spatial blocks (``blocks``: one label per row).

    Returns:
        ``{"global": R2, "gwr": R2, "gain": gwr - global}``. The sizes of the neighbourhoods are those given, or found on all rows.
    """
    X, y, w, blocks = np.asarray(X, float), np.asarray(y, float), np.asarray(w, float), np.asarray(blocks)
    lon, lat = np.asarray(lon, float), np.asarray(lat, float)
    sizes = sizes or gwr_fit(X, y, w, lon, lat, blocks, **kw).sizes
    pg, pl, fold = np.zeros(len(y)), np.zeros(len(y)), _folds(blocks)
    for f in range(FOLDS):
        te = fold == f
        tr = ~te
        m = gwr_fit(X[tr], y[tr], w[tr], lon[tr], lat[tr], blocks[tr], sizes, **kw)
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

    def coef_of(self, group: Any, parent: Any = None) -> np.ndarray:
        """The group's coefficients, else its parent's, else the pooled ones."""
        if group in self.by_group:
            return self.by_group[group]
        if parent is not None and parent in self.by_parent:
            return self.by_parent[parent]
        return self.pooled

    def predict(self, X: np.ndarray, groups: np.ndarray, parents: Optional[np.ndarray] = None) -> np.ndarray:
        """Predictions; ``groups`` per row (and ``parents``: the region of each row's group, for groups not in the fit)."""
        A = _design(X)
        groups = np.asarray(groups)
        pr = [None] * len(groups) if parents is None else list(parents)
        B = np.array([self.coef_of(g, p) for g, p in zip(groups, pr)])
        return np.einsum("ij,ij->i", A, B)


def partial_pooling_fit(X: np.ndarray, y: np.ndarray, w: np.ndarray, groups: np.ndarray, parents: Optional[np.ndarray] = None, shrink: float = 3.0, ridge: float = 1e-6) -> PartialPooling:
    """Regression with one coefficient vector per group, shrunk towards its region (else the pooled fit).

    A group minimises its weighted squared error plus the penalty of ``shrink`` rows of mean weight on the distance to the prior
    (intercept free), so groups with few rows or little variation stay close to it. Noise is not taken into account.

    Args:
        X: Variables (rows x variables).
        y: Outcome.
        w: Weights.
        groups: Group of each row (a city, a metro area).
        parents: Region of each row's group; None for no regions. Regions are shrunk towards the pooled fit the same way.
        shrink: Strength of the pull, in rows (0 = separate fits).
        ridge: Numerical ridge.

    Returns:
        The fitted coefficients.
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
        pm.by_group[g] = _wls(A[m], y[m], w[m], ridge, prior=prior, lam=shrink * float(np.mean(w[m])))
    return pm
