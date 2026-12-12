import json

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


def test_common_column_on_polygons_follows_target_then_fewest_sources_then_quality():
    national = _layer("ine", 0, 4, 0.20, "transit_share", NAT, rs.MEDIUM)     # municipal source covering everything
    local = _layer("loc", 0, 2, 0.50, "share_transit", LOC, rs.HIGH)         # a local count in the western half
    targets = gpd.GeoDataFrame(geometry=[box(0.4, 0.4, 0.6, 0.6), box(2.9, 0.4, 3.1, 0.6)], crs=4326)
    # a municipal layer (target medium): the national source meets it everywhere, one source
    out = compose.common_column_polygons("transit_share", [national, local], targets, target=rs.MEDIUM)
    assert out["transit_share_source"].tolist() == ["ine", "ine"] and out["transit_share"].tolist() == [0.2, 0.2]
    # a high-resolution layer: the local count where it exists, the national source elsewhere (nothing better there)
    out = compose.common_column_polygons("transit_share", [national, local], targets, target=rs.HIGH)
    assert out["transit_share_source"].tolist() == ["loc", "ine"] and out["transit_share_resolution"].tolist() == [rs.HIGH, rs.MEDIUM]
