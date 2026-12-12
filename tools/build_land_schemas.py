"""Write the land schema tree: ``measurement`` / ``subtopic`` of the housing columns and the group ``schema.json`` of cadaster and housing.

    python tools/build_land_schemas.py

Idempotent. Cadaster sources all return the unified building schema (``land/cadaster/global_schema.json``), so every cadaster group column maps to the same
name in each source.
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
CADASTER_SOURCES = ["spain/catastro", "spain/euskadi/araba", "spain/euskadi/bizkaia", "spain/euskadi/gipuzkoa", "spain/navarra", "usa/nsi", "canada/toronto/massing",
                    "germany/hamburg/lod2"]
HOUSING_COMMON = {"housing": {
    "home_value_median": ("Median value of owner-occupied units.", "median", "currency", {"usa/housing": "home_value_median"}),
    "rent_median": ("Median monthly gross rent.", "median", "currency/month", {"usa/housing": "rent_median"}),
    "owner_share": ("Owner-occupied share of occupied units.", "rate", "0-1", {"usa/housing": "owner_share"}),
    "renter_share": ("Renter-occupied share of occupied units.", "rate", "0-1", {"usa/housing": "renter_share"}),
    "house_price_index": ("House price index of the small area.", "index", "index", {"usa/housing": "house_price_index_fhfa"}),
    "sale_price_per_m2_median": ("Median transaction price per m2 of residential floor area.", "median", "currency/m2", {"taiwan/moi_realprice": "realPriceSaleM2"}),
    "rent_per_m2_median": ("Median monthly rent per m2.", "median", "currency/m2/month", {"taiwan/moi_realprice": "realRentM2"}),
}}


def _cadaster_common() -> dict:
    fields = json.loads((LAND / "cadaster" / "global_schema.json").read_text())["fields"]
    have = {p: set(json.loads((LAND / "cadaster" / "regions" / p / "schema.json").read_text()).get("fields", {})) for p in CADASTER_SOURCES}
    return {"cadaster": {f["name"]: (f["definition"], f["type"], "", {p: f["name"] for p in CADASTER_SOURCES if f["name"] in have[p]}) for f in fields}}


if __name__ == "__main__":
    for rel, (default, subs, over) in HOUSING.items():
        f = LAND / "housing" / "regions" / rel / "schema.json"
        j = json.loads(f.read_text())
        for x in (j["features"] if isinstance(j, dict) else j):
            x["measurement"] = _first(over, x["feature_name"]) or default
            x["subtopic"] = _first(subs, x["feature_name"])
        f.write_text(json.dumps(j, indent=1, ensure_ascii=False) + "\n")
    write_groups(LAND, HOUSING_COMMON)
    write_groups(LAND, _cadaster_common())
    # the worldwide branch of cadaster (GlobalBuildingAtlas) returns the same unified schema
    cols = {n: dict(c) for n, c in json.loads((LAND / "cadaster" / "schema.json").read_text())["columns"].items()}
    gba = set(json.loads((LAND / "cadaster" / "worldwide" / "gba" / "schema.json").read_text()).get("fields", {}))
    cols = {n: c for n, c in cols.items() if c["children"] or n in gba}
    for n, c in cols.items():
        if n in gba:
            c["children"]["worldwide"] = n
    (LAND / "cadaster" / "schema.json").write_text(json.dumps({"level": "group", "columns": cols}, indent=1, ensure_ascii=False) + "\n")
    (LAND / "cadaster" / "worldwide" / "schema.json").write_text(json.dumps(
        {"level": "group", "columns": {n: {**{k: v for k, v in c.items() if k != "children"}, "children": {"gba": n}} for n, c in cols.items() if n in gba}}, indent=1, ensure_ascii=False) + "\n")
