"""Write the housing schemas: ``measurement`` and ``subtopic`` of the columns, and the group ``schema.json`` files.

    python tools/build_land_schemas.py

Idempotent.
"""
from __future__ import annotations

import json
from pathlib import Path

from build_economy_schemas import PKG, _first, write_groups

LAND = PKG / "land"
HOUSING = {  # downloader dir -> (measurement, {regex: subtopic}, {regex: measurement override})
    "usa/housing": ("estimate", {r"^house_price|cagr": "price_index", r"^hud_": "rent", r"^listing": "listing", r"rent_burden": "affordability", r"^rent": "rent",
                                 r"owner|renter": "tenure", r"home_value": "value", r"rooms": "stock"}, {r"^(house_price|hud_)": "model", r"^listing": "derived"}),
    "taiwan/moi_realprice": ("derived", {r"Rent": "rent", r".": "price"}, {r"Count$": "count"}),
}
HOUSING_COMMON = {"housing": {
    "home_value_median": ("Median value of owner-occupied units.", "median", "currency", {"usa/housing": "home_value_median"}),
    "rent_median": ("Median monthly gross rent.", "median", "currency/month", {"usa/housing": "rent_median"}),
    "owner_share": ("Owner-occupied share of occupied units.", "rate", "0-1", {"usa/housing": "owner_share"}),
    "renter_share": ("Renter-occupied share of occupied units.", "rate", "0-1", {"usa/housing": "renter_share"}),
    "house_price_index": ("House price index of the small area.", "index", "index", {"usa/housing": "house_price_index_fhfa"}),
    "sale_price_per_m2_median": ("Median transaction price per m2 of residential floor area.", "median", "currency/m2", {"taiwan/moi_realprice": "realPriceSaleM2"}),
    "rent_per_m2_median": ("Median monthly rent per m2.", "median", "currency/m2/month", {"taiwan/moi_realprice": "realRentM2"}),
}}


if __name__ == "__main__":
    for rel, (default, subs, over) in HOUSING.items():
        f = LAND / "housing" / "regions" / rel / "schema.json"
        j = json.loads(f.read_text())
        for x in (j["features"] if isinstance(j, dict) else j):
            x["measurement"] = _first(over, x["feature_name"]) or default
            x["subtopic"] = _first(subs, x["feature_name"])
        f.write_text(json.dumps(j, indent=1, ensure_ascii=False) + "\n")
    write_groups(LAND, HOUSING_COMMON)
    from pycensus.schema_types import fill_all
    fill_all()
