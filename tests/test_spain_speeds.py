"""Shared speed table, state bus parser and the source naming rule of the Spanish mobility sources (offline)."""
import numpy as np
import pandas as pd

from pycensus.transport.mobility.regions.spain import speeds
from pycensus.transport.mobility.regions.spain.state_bus import parse


def test_weighted_median():
    assert speeds.weighted_median([1, 2, 3], [1, 1, 1]) == 2
    assert speeds.weighted_median([1, 2, 3], [10, 1, 1]) == 1
    assert np.isnan(speeds.weighted_median([], []))


def test_summarise_bins_and_speed():
    d = pd.DataFrame({"m": ["car"] * 3 + ["walk"] * 2, "km": [1.0, 3.0, 12.0, 0.4, 1.0], "h": [0.1, 0.1, 0.2, 0.1, 0.25], "w": [1, 1, 2, 1, 1]})
    r = speeds.summarise(d, "m", "km", "h", "w")
    car = r[r["mode"] == "car"].set_index("bin")
    assert car.loc["10-50", "median_kmh"] == 60 and car.loc["0.5-2", "median_kmh"] == 10 and car.loc["10-50", "trips"] == 2
    assert r[(r["mode"] == "walk") & (r["bin"] == "0-0.5")]["median_kmh"].iloc[0] == 4


def test_summarise_min_hours_blanks_rounded_bins():
    d = pd.DataFrame({"m": ["c"] * 3, "km": [1.0, 1.2, 1.4], "h": [0.008, 0.008, 0.2]})
    r = speeds.summarise(d, "m", "km", "h", min_hours=0.05)
    assert np.isnan(r["median_kmh"].iloc[0])


def test_state_bus_parse_wrapped_names():
    text = ("VAC-017 - TERUEL-BARCELONA CON HIJUELA A CASPE   Primero  12.558  1.044.990  131.465  63.140,84\n"
            "VAC-208 - MADRID-PAMPLONA POR BURGOS Y LOGROÑO, CON PROLONGACION A\n"
            "VALCARLOS Y FRONTERA FRANCESA DE ARNEGUI Segundo 51.088 20.027.870 639.542 834.055,84\n")
    d = parse(text, 2024)
    assert list(d["contract"]) == ["VAC-017", "VAC-208"] and d["passengers"].tolist() == [12558, 51088] and d["revenue_eur"].iloc[1] == 834055.84
    assert d["line"].iloc[1].endswith("ARNEGUI")


def test_source_naming_rule():
    cols = ["mitma_median_km", "emef_median_km", "edm2018_median_km", "emef_share", "edm2018_speed", "worldpop_density"]
    assert speeds.pick_resolution(cols, "metro") == {c: c for c in cols}                      # below national level: every source under its own prefixed name
    nat = speeds.pick_resolution(cols, "national", above=("worldpop",))
    assert nat["median_km"] == "mitma_median_km"                                              # 1. the national source wins
    assert "share" not in nat and "speed" not in nat                                          # one region only: not shown at national level
    assert nat["density"] == "worldpop_density"                                               # 3. a source above the country fills what nothing else has
    both = speeds.pick_resolution(["mitma_median_km", "worldpop_median_km"], "national", above=("worldpop",))
    assert both == {"median_km": "mitma_median_km", "worldpop_median_km": "worldpop_median_km"}   # national: plain name, no source in it; supranational: the source stays in the name
    pop = speeds.pick_resolution(["ine_population", "worldpop_population"], "national", national="ine", sources=("ine", "worldpop"), above=("worldpop",))
    assert pop == {"population": "ine_population", "worldpop_population": "worldpop_population"}   # census = population, WorldPop = worldpop_population: both selectable
    two = speeds.pick_resolution(["emef_speed", "edm2018_speed"], "national")
    assert two == {"speed": ["emef_speed", "edm2018_speed"]}                                  # 2. a combination of local sources covering two regions
    df = speeds.with_source(pd.DataFrame({"mode": ["car"], "median_kmh": [30.0]}), "mitma")
    assert list(df.columns) == ["mode", "mitma_median_kmh"]


def test_compare_two_places_on_the_common_name():
    kw = dict(national="ine", sources=("ine", "eustat", "worldpop"), above=("worldpop",), region_of={"eustat": "euskadi"})
    donostia = ["eustat_population", "ine_population", "worldpop_population"]
    bilbao = ["eustat_population", "ine_population", "worldpop_population"]
    barcelona = ["ine_population", "worldpop_population"]
    same = speeds.compare_places(donostia, bilbao, same_region=True, **kw)                      # same region: every shared source, each prefixed
    assert set(same) == {"eustat_population", "ine_population", "worldpop_population"} and same["eustat_population"] == ("eustat_population", "eustat_population")
    diff = speeds.compare_places(donostia, barcelona, **kw)                                      # different regions: the national source under the plain name + WorldPop
    assert diff == {"population": ("ine_population", "ine_population"), "worldpop_population": ("worldpop_population", "worldpop_population")}
    madrid = ["edm2018_median_km", "mitma_median_km", "edm2018_transit_share"]
    bcn = ["emef_median_km", "mitma_median_km", "emef_transit_share"]
    pairs = speeds.compare_places(madrid, bcn)
    assert pairs["median_km"] == ("mitma_median_km", "mitma_median_km")                          # a source both have
    assert pairs["transit_share"] == ("edm2018_transit_share", "emef_transit_share")             # no shared source: each place its own, same topic
    assert speeds.compare_places(["eustat_population"], ["ine_population"], **kw)["population"] == ("eustat_population", "ine_population")
    assert "population" not in speeds.compare_places(["eustat_population"], ["x_other"], **kw)
    only_ine, both = ["ine_population"], ["ine_population", "eustat_population"]
    assert speeds.compare_places(only_ine, both, same_region=True, **kw) == {"ine_population": ("ine_population", "ine_population")}   # one has ine only: ine, not eustat
    assert speeds.compare_places(only_ine, both, **kw) == {"population": ("ine_population", "ine_population")}
    assert speeds.compare_places(only_ine, ["eustat_population"], same_region=True, **kw) == {"population": ("ine_population", "eustat_population")}   # no shared source: each its own


def test_barcelona_emef_from_a_cached_file(tmp_path, monkeypatch):
    """The loader reads a file that is already in the cache folder (no network): modes, bins, hours, weights with decimal commas."""
    from pycensus.transport.mobility.regions.spain.barcelona import emef

    d = tmp_path / "spain" / "barcelona_emef"
    d.mkdir(parents=True)
    (d / "emef2024_desplacaments.csv").write_text(
        "ID;V03G_R1;DISTANCIA_ORTO_REC_R1;V03F;PESAIX;CAMB_O1;CAMB_D1;CAMB;COMARCA;V03G_R5;V03A_R1\n"
        "1;0;2;15;100,5;1;1;1;13;1;2\n2;5;3;30;50,0;1;2;2;13;1;1\n3;14;5;30;200,0;3;3;3;11;2;3\n", encoding="utf-8-sig")
    t = emef.trips(2024, cache_dir=str(tmp_path))
    assert list(t["mode"]) == ["walk", "metro", "car"] and list(t["bin"]) == ["0.5-2", "2-5", "10-50"] and t["weight"].tolist() == [100.5, 50.0, 200.0]
    assert t["hours"].tolist() == [0.25, 0.5, 0.5] and t["transit"].tolist() == [False, True, False]
    assert t["purpose"].tolist() == ["work", "home", "personal"]
    s = emef.mode_shares(2024, cache_dir=str(tmp_path))
    assert abs(s.loc["Barcelona", "share_walk"] - 1.0) < 1e-9


def test_i18n_labels_and_fallback():
    from pycensus import i18n

    assert i18n.t("transit", "es") == "Transporte público" and i18n.t("modes.walk", "ca") == "A peu"
    assert i18n.t("modes.van_truck", "ca") == "Furgoneta o camión"   # Catalan lacks it: falls back to Spanish
    assert i18n.label("share_transit", "es").endswith("Transporte público") and i18n.label("mitma_median_kmh", "es").endswith("(MITMA)")
    assert i18n.both("level_of_service", ("es", "en")) == "Nivel de servicio / Level of service" and i18n.both("legend", ("en", "en")) == "Legend"
    assert i18n.label("not_a_column", "es") == "not_a_column" and "ui.legend" not in i18n.missing("es")


def test_travel_time_mode_shares_and_stats(monkeypatch):
    import pandas as pd
    from pycensus.transport.mobility.regions.spain.mitma import travel_times as tt

    f = pd.DataFrame({"mode": ["C", "C", "FC", "AV", "C"], "bin": ["10-50", "10-50", "10-50", ">50", ">50"], "km": [20.0, 30.0, 25.0, 300.0, 80.0],
                      "hours": [0.5, 0.6, 0.4, 1.5, 1.0], "weight": [100.0, 300.0, 1.0, 1.0, 50.0], "origin_zone": ["a", "a", "a", "b", "b"], "destination_zone": ["x"] * 5})
    monkeypatch.setattr(tt, "_frames", lambda *a, **k: (["d"], f))
    s = tt.mode_shares("origin_zone", trips_per_segment=1.0)
    assert abs(s.loc["a", "share_road"] - 400 / 401) < 1e-9 and abs(s.loc["b", "share_high_speed_rail"] - 1 / 51) < 1e-9 and s.loc["a", "share_rail"] > 0
    assert set(tt.stats("all").loc[:, "mode"]) == {"all"} and set(tt.stats("mode")["bin"]) == {"all"} and len(tt.stats("mode_bin")) >= 4


def test_long_distance_layers_use_the_zone_shares(monkeypatch):
    import geopandas as gpd
    import pandas as pd
    from shapely.geometry import box

    from pycensus.transport.mobility.regions.spain.mitma import long_distance as ld, travel_times as tt

    monkeypatch.setattr(tt, "mode_shares", lambda *a, **k: pd.DataFrame({"share_rail": [0.1, 0.0], "share_air": [0.0, 0.02]}, index=["28079", "08019"]))
    monkeypatch.setattr(tt, "zones", lambda *a, **k: gpd.GeoDataFrame({"ID": ["28079", "08019", "99999"], "geometry": [box(0, 0, 1, 1), box(1, 0, 2, 1), box(2, 0, 3, 1)]}, crs=4326))
    out = ld.layers()
    assert [l.name for l in out] == ["mitma_long_distance_rail", "mitma_long_distance_air"] and len(out[0].polygons) == 2 and out[0].polygons["share_rail"].max() == 0.1
