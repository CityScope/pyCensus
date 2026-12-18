import geopandas as gpd
from shapely.geometry import box

from pycensus.transport.mobility.regions.spain import transit_share as ts


def test_municipal_names_are_matched_across_languages_and_articles():
    assert ts.norm("Alacant/Alicante") == "alacant|alicante" and ts.norm("Rozas de Madrid, Las") == "las rozas de madrid"
    muni = gpd.GeoDataFrame({"key": [ts.norm("Alacant/Alicante"), ts.norm("Albacete"), ts.norm("Teruel")], "geometry": [box(0, 0, 1, 1), box(1, 0, 2, 1), box(2, 0, 3, 1)]}, crs=4326)
    g = ts._on_municipalities({"Alicante/Alacant": 0.18, "Albacete": 0.076, "Nowhere": 0.5}, "transit_share", muni)
    assert g["transit_share"].round(3).tolist() == [0.18, 0.076]   # the polygon with no value (Teruel) is left out
