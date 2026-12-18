"""Construction costs of urban rail projects worldwide (Transit Costs Project, NYU Marron Institute).

Levy, A., Goldwyn, E., Ensari, E., Chitti, M. (2025). *Construction costs of urban rail projects worldwide* [data set]. New York University.
https://doi.org/10.58153/9wnjp-kez15 (CC BY-NC 4.0). More than 800 metro, light rail and regional rail projects in about 60 countries, with the length by structure
(tunnel, elevated, at grade), the stations and the cost in 2023 US dollars at purchasing power parity.

    from pycensus.transport.transitcosts.worldwide.transit_costs_project import projects, construction_costs
    projects()                  # the table of projects (downloaded once)
    c = construction_costs()    # {"unit_cost_musd_per_km": {...}, "station_musd": ..., "country_factor": {...}, ...}

The country factor is the cost level of a country's own projects for the same structure (observed, not a price index): an efficient builder comes out low.
The raw table is not redistributed; only what is derived from it.
"""
from __future__ import annotations

import io
from typing import Dict, Optional

import numpy as np
import pandas as pd

from pycensus._http import cached

URL = "https://ultraviolet.library.nyu.edu/api/records/9wnjp-kez15/files/Merged-Costs-1-4.csv/content"
COLUMNS = ("Country", "City", "Line", "Length", "Tunnel", "Elevated", "Stations", "RR", "Real_cost_2023_dollars")


def projects(cache_dir: Optional[str] = None) -> pd.DataFrame:
    """The projects with a length and a cost: country (ISO 3166 alpha-2, ``UK`` for the United Kingdom), city, line, length (km) by structure (``Tunnel``,
    ``Elevated``, ``Atgrade``), ``Stations``, ``RR`` (1 = regional rail) and ``Real_cost_2023_dollars`` (million USD, PPP).

    Args:
        cache_dir: Cache folder; None = the pycensus cache.
    """
    d = pd.read_csv(cached("transit_costs_project.csv", URL, cache_dir))
    for c in ("Length", "Tunnel", "Elevated", "Stations", "Real_cost_2023_dollars"):
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d = d[(d.Length > 0) & (d.Real_cost_2023_dollars > 0)].dropna(subset=["Tunnel", "Elevated", "Stations"]).copy()
    d["Atgrade"] = (d.Length - d.Tunnel - d.Elevated).clip(lower=0)
    d["RR"] = pd.to_numeric(d.RR, errors="coerce").fillna(0)
    return d.reset_index(drop=True)


def fit_costs(d: pd.DataFrame, shrink: float = 0.5) -> Dict[str, object]:
    """Unit costs by structure, cost per station and country factors from a table of projects.

    The cost of a project is ``factor[country] x (km of tunnel x t + km elevated x e + km at grade x g + stations x s)``; the unit costs and the factors are fitted on
    the log of the cost. Country effects shrink towards the world level (``shrink``), so a country with one project is not read as a law, and their mean is pinned to 0.

    Args:
        d: ``projects()``.
        shrink: Penalty on the country effects (0 = none).

    Returns:
        ``{"unit_cost_musd_per_km": {"tunnel", "elevated", "at_grade"}, "station_musd", "country_factor", "country_projects", "projects", "countries",
        "regional_rail_ratio"}``; money in million USD 2023 (PPP).
    """
    from scipy.optimize import least_squares

    countries = sorted(d.Country.unique())
    idx = {c: i for i, c in enumerate(countries)}
    ci = d.Country.map(idx).to_numpy()
    km = d[["Tunnel", "Elevated", "Atgrade"]].to_numpy(float)
    st = d.Stations.to_numpy(float)
    total = d.Real_cost_2023_dollars.to_numpy(float)

    def predict(p):
        return np.exp(p[4:])[ci] * (km @ p[:3] + st * p[3])

    def resid(p):
        r = np.log(np.maximum(predict(p), 1e-6)) - np.log(total)
        return np.concatenate([r, shrink * p[4:], [10 * np.mean(p[4:])]])

    n = len(countries)
    lo = np.concatenate([[1, 1, 1, 0], -3 * np.ones(n)])
    hi = np.concatenate([[3000, 3000, 3000, 500], 3 * np.ones(n)])
    fit = least_squares(resid, np.concatenate([[300.0, 150.0, 100.0, 40.0], np.zeros(n)]), bounds=(lo, hi))
    unit, station, logf = fit.x[:3], fit.x[3], fit.x[4:]
    rr = d.RR.to_numpy() == 1
    count = d.Country.value_counts()
    return {
        "unit_cost_musd_per_km": {"tunnel": round(float(unit[0]), 1), "elevated": round(float(unit[1]), 1), "at_grade": round(float(unit[2]), 1)},
        "station_musd": round(float(station), 1),
        "country_factor": {c: round(float(np.exp(logf[idx[c]])), 3) for c in countries},
        "country_projects": {c: int(count[c]) for c in countries},
        "projects": int(len(d)), "countries": n,
        "regional_rail_ratio": round(float(np.exp(np.mean(np.log(total[rr] / np.maximum(predict(fit.x)[rr], 1e-6))))), 3) if rr.any() else 1.0,
    }


def construction_costs(cache_dir: Optional[str] = None, shrink: float = 0.5) -> Dict[str, object]:
    """``fit_costs(projects())``: the construction cost tables of the Transit Costs Project data.

    Args:
        cache_dir: Cache folder; None = the pycensus cache.
        shrink: Penalty on the country effects.
    """
    return fit_costs(projects(cache_dir), shrink)
