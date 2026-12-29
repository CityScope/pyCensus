"""The universe of every fit and prediction of the studies: **transit against the motorized modes**, walking and cycling left out.

The broad groups are always *transit*, *motorized* (everything that is neither public transport nor an active mode: car, motorcycle, taxi, other motorized and unspecified modes; "car"
in the code and the columns is this group) and *active* (walking and cycling). The datasets keep the ordinary shares of all trips or commuters, with the detailed modes where they make
sense (walk, bicycle, car, bus ...), for correlation work; the fits and the predictions use ``transit / (transit + motorized)``.

    from pycensus.transport.mode_groups import motorized_commuters, active_commuters, transit_over_motorized
    car = motorized_commuters(df)                   # commuters by motorized modes (not transit, not active), from the columns the table has
    y, n = transit_over_motorized(transit, car)     # share and the number of commuters it is of
"""
from __future__ import annotations
from typing import Tuple

import numpy as np
import pandas as pd

#: totals of the commuters who travel to work (working at home excluded), by prefix of the source, in order of preference
TOTALS = ("acs5_commutersNotWorkingFromHome", "statcan_commuteTotalPopulation", "commutersNotWorkingFromHome")


def motorized_commuters(df: pd.DataFrame, prefix: str = "") -> np.ndarray:
    """Commuters by a mode that is neither public transport nor walking nor cycling.

    Uses ``total - transit - walk - bike`` where the table has the total of commuters who travel to work; otherwise ``motorizedCommuters`` (car and motorcycle) and last ``carCommuters``.

    Args:
        df: Table with ``[<prefix>]publicTransportCommuters``, ``walkCommuters``, ``bikeCommuters`` and ``carCommuters`` (some with the source prefix).
        prefix: Source prefix of the commuter columns (``statcan_`` for Canada, empty for the US and the global names).
    """
    def col(name):
        for n in (prefix + name, name):
            if n in df.columns:
                return pd.to_numeric(df[n], errors="coerce").to_numpy(float)
        return None

    car = col("carCommuters")
    transit, walk, bike = col("publicTransportCommuters"), col("walkCommuters"), col("bikeCommuters")
    total = next((pd.to_numeric(df[t], errors="coerce").to_numpy(float) for t in TOTALS if t in df.columns), None)
    if total is not None and transit is not None and walk is not None and bike is not None:
        broad = total - transit - walk - bike
        # the residual cannot be smaller than the car commuters nor negative (rounded tables)
        return np.where(np.isfinite(broad), np.maximum(broad, car if car is not None else 0.0), car if car is not None else np.nan)
    m = col("motorizedCommuters")
    if m is not None:
        return np.where(np.isfinite(m), np.maximum(m, car if car is not None else 0.0), car if car is not None else np.nan)
    return car


car_commuters = motorized_commuters   # the earlier name of the group


def active_commuters(df: pd.DataFrame, prefix: str = "") -> np.ndarray:
    """Commuters on foot or by bicycle (the active group)."""
    def col(name):
        for n in (prefix + name, name):
            if n in df.columns:
                return pd.to_numeric(df[n], errors="coerce").to_numpy(float)
        return np.zeros(len(df))

    return col("walkCommuters") + col("bikeCommuters")


def transit_over_motorized(transit: np.ndarray, car: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """``(share, n)``: transit / (transit + car) and the number of commuters behind it (NaN share where there are none)."""
    t, c = np.asarray(transit, float), np.asarray(car, float)
    n = t + c
    return np.where(n > 0, t / np.where(n > 0, n, 1.0), np.nan), n


transit_over_car = transit_over_motorized   # the earlier name
