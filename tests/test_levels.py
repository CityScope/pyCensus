"""Geometry levels: country names, global renaming, connections and the source-level choice for resampling."""
import geopandas as gpd
import pytest
from shapely.geometry import box

from pycensus import levels


def test_us_levels_and_global_names():
    assert levels.to_global("state", "usa") == ["region"]
    assert levels.to_global("county", "usa") == ["subregion", "municipality"]
    assert levels.to_global("place", "usa") == []
    assert levels.to_global("tract", "usa") == ["district"]
    assert levels.to_global("blockgroup", "usa") == ["section"]
    assert levels.to_global("puma", "usa") == []
    assert levels.from_global("subregion", "usa") == "county"
    assert levels.resolve("county", "usa") == "county" and levels.resolve("subregion", "usa") == "county"


def test_unknown_names_are_errors():
    with pytest.raises(ValueError):
        levels.from_global("province", "usa")
    with pytest.raises(ValueError):
        levels.resolve("parish", "usa")
    with pytest.raises(FileNotFoundError):
        levels.country_levels("atlantis")


def test_every_global_name_is_used_once():
    used = [g for m in levels.country_levels("usa").values() for g in levels._globals(m)]
    assert len(used) == len(set(used))
    assert set(used) <= set(levels.GLOBAL_LEVELS)


CRS = "EPSG:5070"


def _grid(x0, y0, nx, ny, w, h, shift=0.0):
    boxes = [box(x0 + i * w + shift, y0 + j * h, x0 + (i + 1) * w + shift, y0 + (j + 1) * h) for i in range(nx) for j in range(ny)]
    return gpd.GeoDataFrame(geometry=boxes, crs=CRS)


CRS = "EPSG:5070"


def _loader(**layers):
    return lambda level: layers[level]


def _us():
    """A 20 x 20 km country: 2 x 2 counties, 8 x 8 tracts, places that leave gaps."""
    return {
        "county": _grid(0, 0, 2, 2, 10_000, 10_000),
        "tract": _grid(0, 0, 8, 8, 2_500, 2_500),
        "place": gpd.GeoDataFrame(geometry=[box(1_000, 1_000, 6_000, 6_000), box(12_000, 12_000, 18_000, 18_000)], crs=CRS),
    }


def test_rule_0_existing_column_is_kept():
    assert levels.choose_source("usa", "county", {"county", "tract"}, _loader(**_us()), existing={"county"}) is None


def test_rule_1_native_at_target_is_downloaded_without_loading_polygons():
    def boom(level):
        raise AssertionError("no polygons are needed for rule 1")
    assert levels.choose_source("usa", "county", {"county", "tract"}, boom) == "county"


def test_rule_2_finer_before_coarser():
    g = {**_us(), "state": gpd.GeoDataFrame(geometry=[box(0, 0, 20_000, 20_000)], crs=CRS)}
    assert levels.choose_source("usa", "county", {"state", "tract"}, _loader(**g)) == "tract"       # finer wins although the state is complete too
    assert levels.choose_source("usa", "tract", {"state", "county"}, _loader(**g)) == "county"      # nothing finer: the nearest coarser one


def test_rule_3_complete_connection_measured_on_the_polygons():
    assert levels.choose_source("usa", "county", {"tract", "place"}, _loader(**_us())) == "tract"


def test_rule_4_least_uncovered_area_inside_the_aoi():
    g = _us()
    g["place"] = gpd.GeoDataFrame(geometry=[box(0, 0, 9_000, 10_000)], crs=CRS)                       # 10 % of the first county uncovered
    g["school_district"] = gpd.GeoDataFrame(geometry=[box(6_000, 0, 10_000, 10_000)], crs=CRS)        # 60 % uncovered, but all of the east strip
    assert levels.choose_source("usa", "county", {"place", "school_district"}, _loader(**g)) == "place"
    aoi = gpd.GeoDataFrame(geometry=[box(6_000, 0, 10_000, 10_000)], crs=CRS)
    assert levels.choose_source("usa", "county", {"place", "school_district"}, _loader(**g), aoi=aoi) == "school_district"


def test_nothing_native_returns_none():
    assert levels.choose_source("usa", "county", set(), _loader(**_us())) is None


import pytest

COUNTRIES = ["usa", "spain", "germany", "chile", "andorra", "canada", "mexico", "taiwan", "israel", "eu", "worldwide"]


@pytest.mark.parametrize("country", COUNTRIES)
def test_country_schema_is_valid(country):
    lv = levels.country_levels(country)
    names = [g for m in lv.values() for g in levels._globals(m)]
    assert set(names) <= set(levels.GLOBAL_LEVELS)
    assert len(names) == len(set(names)), "a global name is used by two levels"
    for level, meta in lv.items():
        assert levels.resolve(level, country) == level
        assert "info" in meta and "geometry" in meta
    for g in names:
        assert g in levels.to_global(levels.from_global(g, country), country)


# Rungs a country really has no equivalent for (Germany has no national level below the Gemeinde with boundaries; its grids are section and block).
NO_EQUIVALENT = {("germany", "district"), ("andorra", "district"), ("andorra", "section"), ("taiwan", "section"), ("eu", "district")}


@pytest.mark.parametrize("country", COUNTRIES)
def test_every_rung_but_block_has_a_level(country):
    for rung in levels.GLOBAL_LEVELS[:-1]:
        if (country, rung) in NO_EQUIVALENT:
            assert levels.from_global(rung, country) is None
            continue
        assert levels.from_global(rung, country) is not None, f"{country} has no level for {rung}"


def test_part_of_a_country_takes_global_names_from_the_country():
    lv = levels.country_levels("spain/euskadi")
    assert lv["territory"]["global"] == ["subregion"]
    assert lv["statistical_area"]["global"] == ["section"]
    assert lv["comarca"]["global"] == []
    assert levels.resolve("province", "spain/euskadi") == "territory"       # a Spain level name
    assert levels.resolve("subregion", "spain/euskadi") == "territory"      # a global name
    for meta in lv.values():
        assert meta["country_level"] is None or meta["country_level"] in levels.country_levels("spain")
