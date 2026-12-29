"""Write the transport schema tree: ``measurement`` / ``subtopic`` of every transport downloader column and the group ``schema.json`` above them.

    python tools/build_transport_schemas.py

Idempotent. Same mechanism as ``build_economy_schemas.py``.
"""
from __future__ import annotations

import json
from pathlib import Path

from build_economy_schemas import PKG, _first, write_groups

TRANS = PKG / "transport"
META = {  # downloader dir -> (measurement, {regex: subtopic}, {regex: measurement override})
    "mobility/regions/germany/ba_pendler": ("count", {r".": "commuting_flows"}, {}),
    "mobility/regions/germany/hamburg/mid": ("estimate", {r".": "trips_by_mode"}, {}),
    "mobility/regions/israel/cbs_commute": ("estimate", {r".": "commute_mode"}, {}),
    "mobility/regions/mexico/guadalajara/imeplan_eod": ("estimate", {r".": "commute_mode"}, {}),
    "mobility/regions/mexico/inegi_movilidad": ("estimate", {r".": "commute_mode"}, {}),
    "mobility/regions/spain/euskadi/donostia_pmus": ("estimate", {r".": "trips_by_mode"}, {}),
    "mobility/regions/spain/euskadi/em_capv": ("estimate", {r".": "trips_by_mode"}, {}),
    "mobility/regions/taiwan/taipei/mode_use": ("estimate", {r"commute": "commute_mode", r".": "trips_by_mode"}, {r"^sample_": "count"}),
}
_ALL = {"cbs": "israel/cbs_commute", "eod": "mexico/guadalajara/imeplan_eod", "inegi": "mexico/inegi_movilidad"}
COMMON = {"mobility": {
    "commuters_total": ("Workers with a reported main means of transport to work.", "count", "people", {p: "commuteTotal" for p in _ALL.values()}),
    "commuters_public_transport": ("Workers commuting mainly by public transport.", "count", "people", {p: "publicTransportCommuters" for p in _ALL.values()}),
    "commuters_car": ("Workers commuting mainly by car.", "count", "people", {p: "carCommuters" for p in _ALL.values()}),
    "commuters_walk": ("Workers commuting mainly on foot.", "count", "people", {p: "walkCommuters" for p in _ALL.values()}),
    "commuters_bike": ("Workers commuting mainly by bicycle.", "count", "people", {p: "bikeCommuters" for p in _ALL.values()}),
    "trips_total": ("Weekday trips starting in the zone.", "count", "trips", {"spain/euskadi/donostia_pmus": "tripsTotal", "spain/euskadi/em_capv": "tripsTotal"}),
    "trips_public_transport": ("Weekday trips by public transport.", "count", "trips",
                               {"spain/euskadi/donostia_pmus": "publicTransportTrips", "spain/euskadi/em_capv": "publicTransportTrips"}),
    "trips_car": ("Weekday trips by car.", "count", "trips", {"spain/euskadi/donostia_pmus": "carTrips", "spain/euskadi/em_capv": "carTrips"}),
    "trips_walk": ("Weekday trips on foot.", "count", "trips", {"spain/euskadi/donostia_pmus": "walkTrips", "spain/euskadi/em_capv": "walkTrips"}),
    "trips_bike": ("Weekday trips by bicycle.", "count", "trips", {"spain/euskadi/donostia_pmus": "bikeTrips", "spain/euskadi/em_capv": "bikeTrips"}),
    "transit_trip_share": ("Public transport share of residents' trips.", "percentage", "%",
                           {"germany/hamburg/mid": "transit_trip_share", "taiwan/taipei/mode_use": "transit_trip_share"}),
    "walk_trip_share": ("Walking share of residents' trips.", "percentage", "%", {"germany/hamburg/mid": "walk_trip_share", "taiwan/taipei/mode_use": "walk_trip_share"}),
    "car_trip_share": ("Car share of residents' trips.", "percentage", "%", {"germany/hamburg/mid": "car_trip_share", "taiwan/taipei/mode_use": "car_trip_share"}),
    "workplace_in_commuters": ("Employees who work in the municipality and live elsewhere.", "count", "people", {"germany/ba_pendler": "einpendler"}),
    "workplace_out_commuters": ("Employees who live in the municipality and work elsewhere.", "count", "people", {"germany/ba_pendler": "auspendler"}),
}}

if __name__ == "__main__":
    for rel, (default, subs, over) in META.items():
        f = TRANS / rel / "schema.json"
        j = json.loads(f.read_text())
        for x in (j["features"] if isinstance(j, dict) else j):
            x["measurement"] = _first(over, x["feature_name"]) or default
            x["subtopic"] = _first(subs, x["feature_name"])
        f.write_text(json.dumps(j, indent=1, ensure_ascii=False) + "\n")
    write_groups(TRANS, COMMON)
    from pycensus.schema_types import fill_all
    fill_all()
