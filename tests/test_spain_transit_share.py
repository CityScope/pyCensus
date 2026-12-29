import geopandas as gpd
import pandas as pd
from shapely.geometry import box

from pycensus.transport.mobility.regions.spain import transit_share as ts


def test_municipal_names_are_matched_across_languages_and_articles():
    assert ts.norm("Alacant/Alicante") == "alacant|alicante" and ts.norm("Rozas de Madrid, Las") == "las rozas de madrid"
    muni = gpd.GeoDataFrame({"key": [ts.norm("Alacant/Alicante"), ts.norm("Albacete"), ts.norm("Teruel")], "geometry": [box(0, 0, 1, 1), box(1, 0, 2, 1), box(2, 0, 3, 1)]}, crs=4326)
    g = ts._on_municipalities({"Alicante/Alacant": 0.18, "Albacete": 0.076, "Nowhere": 0.5}, "transit_share", muni)
    assert g["transit_share"].round(3).tolist() == [0.18, 0.076]   # the polygon with no value (Teruel) is left out


def test_andalusian_plans_table_has_sources_and_respects_the_size_limit():
    from pycensus.transport.mobility.regions.spain.andalucia import ptma

    all_rows = ptma.municipalities(max_population=None)
    assert len(all_rows) == 29 and all_rows["source_url"].str.startswith("https://").all() and all_rows["source_table"].str.len().gt(10).all()
    small = ptma.municipalities()
    assert (small["population"] <= 10_000).all() and "Jaén" not in small.index and small["share_transit"].between(0, 1).all()


def test_malaga_pmus_table_has_sources_and_zones_cover_the_city():
    from pycensus.transport.mobility.regions.spain.malaga import pmus2015

    t = pmus2015.table()
    assert {"zone", "basis", "pdf_page", "source_url"} <= set(t.columns)
    assert t["source_url"].str.startswith("https://").all()
    assert t["share_transit"].between(0, 0.5).all()
    m = pd.read_csv(pmus2015.HERE / "data" / "barrio_zone.csv")
    assert set(m["zone"]) == set(t["zone"]) | {"Litoral Oeste (Este)"}
    assert m["barrio_id"].is_unique


def test_almeria_macrozones_cover_the_plan_municipalities():
    from pycensus.transport.mobility.regions.spain.andalucia import ptma

    m = ptma.macrozones()
    assert m["source_url"].str.startswith("https://").all()
    assert (m[["walk", "bike", "private", "transit"]].sum(axis=1).between(0.95, 1.01)).all()
    mm = ptma.macrozone_municipalities()
    assert mm.index.is_unique and {"Almería", "Huelva", "Lepe"} <= set(mm.index)


def test_all_trips_cities_have_sources_and_complete_shares():
    from pycensus.transport.mobility.regions.spain import all_trips

    t = all_trips.table()
    assert t["source_url"].str.startswith("https://").all() and t["source_table"].str.len().gt(10).all() and t["place"].is_unique
    m = all_trips.municipalities()
    assert len(m) == 21 and m["share_transit"].between(0.01, 0.35).all() and m["share_motorized"].between(0.1, 0.9).all()
    assert (m[["share_transit", "share_car", "share_active"]].sum(axis=1).between(0.85, 1.001)).all()   # the rest: bicycle, motorcycle, others
