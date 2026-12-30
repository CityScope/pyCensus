
import geopandas as gpd
import numpy as np
import pytest
from shapely.geometry import box

from geohierarchy import resolution as rs
from pycensus import compose
from pycensus.compose import SourceLayer, column_quality

NAT = {"source": "ine", "features": [{"feature_name": "transit_share", "data_type": "survey"}]}
LOC = {"source": "loc", "features": [{"feature_name": "share_transit", "data_type": "real"}]}


def _layer(name, x0, x1, value, col, schema, label):
    g = gpd.GeoDataFrame({col: [value]}, geometry=[box(x0, 0, x1, 1)], crs=4326)
    return SourceLayer(name, g, col, schema, labels=np.array([label], np.int8))


def test_quality_comes_from_the_schema_data_type():
    assert column_quality(NAT, "transit_share") == rs.SURVEY and column_quality(NAT, "ine_transit_share") == rs.SURVEY
    assert column_quality(LOC, "share_transit") == rs.COUNT
    with pytest.raises(KeyError):
        column_quality(NAT, "other")


def test_common_column_on_polygons_follows_submunicipal_then_quality_then_resolution():
    national = _layer("ine", 0, 4, 0.20, "transit_share", NAT, rs.MEDIUM)     # a municipal survey covering everything
    local = _layer("loc", 0, 2, 0.50, "share_transit", LOC, rs.HIGH)         # a local count in the western half
    local.submunicipal = True
    targets = gpd.GeoDataFrame(geometry=[box(0.4, 0.4, 0.6, 0.6), box(2.9, 0.4, 3.1, 0.6)], crs=4326)
    # the submunicipal count where it exists, the municipal survey elsewhere (nothing else there)
    out = compose.common_column_polygons("transit_share", [national, local], targets)
    assert out["transit_share_source"].tolist() == ["loc", "ine"] and out["transit_share_resolution"].tolist() == [rs.HIGH, rs.MEDIUM]
    # a municipal count and a submunicipal survey: the submunicipal source competes alone
    mun_count = _layer("cnt", 0, 4, 0.30, "share_transit", LOC, rs.MEDIUM)
    sub_survey = _layer("sv", 0, 2, 0.10, "transit_share", NAT, rs.HIGH)
    sub_survey.submunicipal = True
    out = compose.common_column_polygons("transit_share", [mun_count, sub_survey], targets)
    assert out["transit_share_source"].tolist() == ["sv", "cnt"]


def test_submunicipal_is_read_from_the_native_level_of_the_schema():
    sections = {"country": "spain", "source": "s", "features": [{"feature_name": "a", "native_level": "section"}, {"feature_name": "m", "native_levels": ["municipality"]}]}
    assert compose.column_submunicipal(sections, "a") and not compose.column_submunicipal(sections, "s_m")
    assert not compose.column_submunicipal(sections, "unknown")
    assert SourceLayer("s", gpd.GeoDataFrame({"a": [1]}, geometry=[box(0, 0, 1, 1)], crs=4326), "a", sections).is_submunicipal


def test_every_row_of_a_dataset_says_its_source_and_resolution():
    mixed = gpd.GeoDataFrame({"v": [1, 2, 3]}, geometry=[box(0, 0, 1, 1), box(1, 0, 9, 9), box(20, 0, 21, 1)], crs=4326)
    out = compose.label_polygons(mixed, "census", labels=[rs.HIGH, rs.MEDIUM, -1])
    assert out["source"].tolist() == ["census"] * 3 and out["resolution"].tolist() == [rs.HIGH, rs.MEDIUM, -1]
    assert out["resolution_name"].tolist() == ["high", "medium", None] and "source" not in mixed
    assert compose.label_polygons(mixed.assign(source="own"), "census", labels=[0, 0, 0])["source"].tolist() == ["own"] * 3
