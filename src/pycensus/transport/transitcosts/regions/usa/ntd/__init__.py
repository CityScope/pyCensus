"""Operating cost of US public transport by mode (Federal Transit Administration, National Transit Database).

Operating expenses by function (https://data.transportation.gov/d/dkxx-zjd6) and service by mode and time period (https://data.transportation.gov/d/wwdp-t4re),
directly operated service, one report year. Modes: bus, brt, tram (streetcar), light_rail, metro (heavy rail), regional_rail (commuter rail), trolleybus.

    from pycensus.transport.transitcosts.regions.usa.ntd import operating_costs
    operating_costs(2023)["modes"]["metro"]["usd_per_vehicle_hour"]

Per mode: operating expense per vehicle revenue hour and km, the split by function, revenue hours per vehicle per day, speed, facility maintenance per route km, and the
cost function ``expense = hours x a + km x b + fixed`` fitted across the agencies of the mode (non-negative least squares on the relative error).
"""
from __future__ import annotations

import json
import urllib.parse
from typing import Dict

import numpy as np
import pandas as pd

from pycensus._http import fetch

SOCRATA = "https://data.transportation.gov/resource/{}.json?"
OPERATING_EXPENSES, SERVICE = "dkxx-zjd6", "wwdp-t4re"
MODES = {"MB": "bus", "RB": "brt", "SR": "tram", "LR": "light_rail", "HR": "metro", "CR": "regional_rail", "TB": "trolleybus"}
KM_PER_MILE = 1.609344


def _query(dataset: str, **params: str) -> list:
    return json.loads(fetch(SOCRATA.format(dataset) + urllib.parse.urlencode(params)))


def operating_costs(year: int = 2023) -> Dict[str, object]:
    """National operating cost figures by mode for one report year.

    Args:
        year: NTD report year.

    Returns:
        ``{"year", "modes": {mode: {"usd_per_vehicle_hour", "usd_per_vehicle_km", "hours_per_vehicle_day", "speed_kmh", "share", "vehicles_in_maximum_service",
        "facility_maintenance_usd_per_route_km_year", "cost_function"}}}``.
    """
    from scipy.optimize import nnls

    y = str(year)
    where_s = f"report_year='{y}' AND time_period='Annual Total' AND type_of_service='DO'"
    where_o = f"report_year='{y}' AND type_of_service='DO'"
    svc = _query(SERVICE, **{"$select": "mode,sum(actual_vehicles_passenger_car_revenue_hours) as vrh,sum(actual_vehicles_passenger_car_revenue_miles) as vrm,sum(mode_voms) as voms",
                             "$where": where_s, "$group": "mode", "$limit": "50"})
    oe = _query(OPERATING_EXPENSES, **{"$select": "mode,sum(total) as oe,sum(vehicle_operations) as vo,sum(vehicle_maintenance) as vm,sum(facility_maintenance) as fm,sum(general_administration) as ga",
                                       "$where": where_o, "$group": "mode", "$limit": "50"})
    S, O = {r["mode"]: r for r in svc}, {r["mode"]: r for r in oe}
    ag_s = pd.DataFrame(_query(SERVICE, **{"$select": "_5_digit_ntd_id as id,mode,sum(actual_vehicles_passenger_car_revenue_hours) as vrh,sum(actual_vehicles_passenger_car_revenue_miles) as vrm,sum(directional_route_miles) as drm",
                                           "$where": where_s, "$group": "_5_digit_ntd_id,mode", "$limit": "50000"}))
    ag_o = pd.DataFrame(_query(OPERATING_EXPENSES, **{"$select": "ntd_id as id,mode,sum(total) as oe,sum(facility_maintenance) as fm", "$where": where_o, "$group": "ntd_id,mode", "$limit": "50000"}))
    ag = ag_s.merge(ag_o, on=["id", "mode"]).astype({"vrh": float, "vrm": float, "drm": float, "oe": float, "fm": float})
    out: Dict[str, dict] = {}
    for code, name in MODES.items():
        s, o = S[code], O[code]
        vrh, vrm, voms, tot = float(s["vrh"]), float(s["vrm"]), float(s["voms"]), float(o["oe"])
        row = {"ntd_mode": code, "usd_per_vehicle_hour": round(tot / vrh, 1), "usd_per_vehicle_km": round(tot / (vrm * KM_PER_MILE), 2),
               "hours_per_vehicle_day": round(vrh / voms / 365.0, 2), "speed_kmh": round(vrm * KM_PER_MILE / vrh, 1),
               "share": {"vehicle_operations": round(float(o["vo"]) / tot, 3), "vehicle_maintenance": round(float(o["vm"]) / tot, 3),
                         "facility_maintenance": round(float(o["fm"]) / tot, 3), "administration": round(float(o["ga"]) / tot, 3)},
               "vehicles_in_maximum_service": int(voms)}
        a = ag[(ag["mode"] == code) & (ag.vrh > 0) & (ag.oe > 0)]
        row["facility_maintenance_usd_per_route_km_year"] = round(float(a.fm.sum() / (a.drm.sum() * KM_PER_MILE)), 0) if a.drm.sum() > 0 else None
        if len(a) >= 8:
            X = np.column_stack([a.vrh.to_numpy(), a.vrm.to_numpy() * KM_PER_MILE, np.ones(len(a))])
            w = 1.0 / np.maximum(a.oe.to_numpy(), 1.0)
            coef, _ = nnls(X * w[:, None], a.oe.to_numpy() * w)
            row["cost_function"] = {"usd_per_vehicle_hour": round(float(coef[0]), 1), "usd_per_vehicle_km": round(float(coef[1]), 2), "fixed_usd_per_year": round(float(coef[2]), 0), "agencies": int(len(a))}
        out[name] = row
    return {"year": y, "modes": out}
