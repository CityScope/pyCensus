"""The transit share of Spain from every source on its own polygons, ready for ``pycensus.compose`` (the source-free ``transit_share`` column).

    from pycensus.transport.mobility.regions.spain import transit_share
    layers = transit_share.layers()                                    # SourceLayer of each source (polygons, column, schema)
    from pycensus.compose import common_column, common_column_polygons
    out = common_column("transit_share", layers, h3_cells)             # the surveys where they exist (submunicipal), INE elsewhere
    out = common_column_polygons("transit_share", layers, municipalities)   # a polygon layer: the same rule

Sources: INE Urban Indicators and ECEPOV (municipalities), the Madrid EDM 2018 (1,259 zones), the Barcelona EMEF 2022 (10 districts), the Zaragoza household survey
(14 urban districts), the Castello metropolitan survey 2018 (14 municipalities) the Valencia PMUS 2013 (158 transport zones, digitized from pie charts) and the Andalusian metropolitan transport plans' surveys (municipalities under 10,000 inhabitants), and the city surveys of all trips printed in reports (``all_trips``: 21 cities). The quality of each is the ``data_type`` of its column in its ``schema.json``.
"""
from __future__ import annotations
from typing import Sequence

from pathlib import Path
from typing import Optional

import geopandas as gpd
import numpy as np
import pandas as pd

from pycensus.compose import SourceLayer

HERE = Path(__file__).resolve().parent


def norm(name: str) -> str:
    """Comparable municipality name (article moved to the front, ASCII, lower case); a name given in two languages (``Alacant/Alicante``) gives the keys joined by ``|``."""
    from pycensus.transport.mobility.regions.spain.ecepov import norm_name

    return "|".join(sorted({norm_name(p) for p in str(name).split("/") if p.strip()}))


def _municipal_polygons(cache_dir: Optional[str] = None) -> gpd.GeoDataFrame:
    from pycensus.clients.ine.geography import municipalities_named

    g = municipalities_named(cache_dir)
    return gpd.GeoDataFrame({"key": [norm(n) for n in g["LAU_NAME"]], "geometry": g.geometry.to_numpy()}, crs=g.crs)


def _on_municipalities(values: dict, column: str, muni: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """The municipal polygons whose name matches (any of its names) a name of ``values`` ({name: value}), with the value in ``column``."""
    by_part = {}
    for k, x in values.items():
        for part in norm(k).split("|"):
            by_part.setdefault(part, x)
    val = [next((by_part[p] for p in key.split("|") if p in by_part), np.nan) for key in muni["key"]]
    g = muni.copy()
    g[column] = np.asarray(val, float)
    return g[g[column].notna()]


#: the broad groups are transit, motorized (every motorized mode that is not transit: car, motorcycle, taxi ...) and active (walking and cycling); ``walk`` is a detail of active
MEASURES = {"transit": "share_transit", "motorized": "share_motorized", "active": "share_active", "walk": "share_walk", "transit_motorized": "share_transit_motorized"}
_MEASURE_NOTE = {"motorized": "Share of trips by motorized modes that are not public transport (car, motorcycle, taxi and others).", "active": "Share of trips on foot or by bicycle.",
                 "walk": "Share of trips on foot.",
                 "transit_motorized": "Public transport over public transport plus motorized modes (active modes left out): transit / (transit + motorized)."}


#: per source: what each polygon is and the date of the survey it comes from. ``polygon_type`` is one of municipality, district, neighbourhood, survey_zone, macrozone, census_section;
#: ``survey_date`` is the year (or years) of the survey fieldwork / census the values come from. A source whose rows come from different years (``ptma``) lists the range.
POLYGON_META = {
    "ine_urban": ("municipality", "2021"), "ecepov": ("municipality", "2021"), "edm2018": ("survey_zone", "2018"), "emef_districts": ("district", "2022"),
    "encuesta_domiciliaria": ("district", "2017"), "pmome": ("municipality", "2018"), "em_capv": ("survey_zone", "2021"), "donostia_pmus": ("neighbourhood", "2021"),
    "emq_camp_tarragona": ("municipality", "2020"), "ptma": ("municipality", ""), "ptma_macrozone": ("macrozone", ""), "malaga_pmus2015": ("survey_zone", "2015"),
    "valencia_pmus2013": ("survey_zone", "2013"), "all_trips": ("municipality", "2007-2023"),
}


def _ptma_years() -> str:
    """Range of the survey years of the Andalusian plans' surveys (they differ by plan)."""
    from pycensus.transport.mobility.regions.spain.andalucia import ptma

    y = pd.to_numeric(ptma.municipalities(max_population=None)["survey_year"], errors="coerce").dropna().astype(int)
    return str(y.min()) if y.min() == y.max() else f"{y.min()}-{y.max()}"


def _schema_for(path: Path, measure: str) -> dict:
    """The source's ``schema.json`` with its ``share_transit`` feature renamed for ``measure`` (the same quality, level and resampling rules)."""
    import copy
    import json

    j = json.loads(Path(path).read_text(encoding="utf-8"))
    col = MEASURES[measure]
    for f in j["features"]:
        if f.get("feature_name") in ("share_transit", "transit_share", "transit"):
            f = copy.deepcopy(f)
            f.update(feature_name=col, original_name=col)   # the layers' column is ``share_transit`` whatever name the schema gives it
            if measure != "transit":
                f.update(info=_MEASURE_NOTE[measure].split(" (")[0], definition=_MEASURE_NOTE[measure])
            j["features"] = [f]
            return j
    raise KeyError(path)


def _modes(g, transit="share_transit", walk="share_walk", active=("share_walk", "share_bicycle")):
    """Polygons with the broad mode groups and the geometry: ``share_transit``, ``share_active`` (the ``active`` columns the source has: walk, bicycle), ``share_motorized`` = **everything that is
    neither public transport nor active** (car, motorcycle, taxi, other motorized and unspecified modes: ``1 - transit - active``) and, where the source has it, ``share_walk``."""
    out = g[[c for c in (transit, walk, "geometry") if c in g.columns]].rename(columns={transit: "share_transit", walk: "share_walk"})
    have = [c for c in active if c in g.columns]
    if have and transit in g.columns:
        out["share_active"] = g[have].astype(float).fillna(0).sum(axis=1)
        out["share_motorized"] = (1.0 - g[transit].astype(float) - out["share_active"]).clip(lower=0)
    return out


def _on_muni(frame: pd.DataFrame, muni: gpd.GeoDataFrame, mapping: dict) -> gpd.GeoDataFrame:
    """Municipal polygons carrying the standard mode columns of ``frame`` (index = municipality name); ``mapping`` = {standard column: column of ``frame``}."""
    out = None
    for std, col in mapping.items():
        if col in frame.columns:
            g = _on_municipalities(frame[col].to_dict(), std, muni)
            out = g if out is None else out.merge(g[["key", std]], on="key", how="left")
    return out


def _sources(cache_dir, muni_polys):
    """``(name, schema, builder)`` of every source; each builder gives polygons with ``share_transit`` and, where the source has them, ``share_car`` and ``share_walk``."""
    from pycensus.transport.mobility.regions.spain import all_trips, ecepov, ine_urban
    from pycensus.transport.mobility.regions.spain.andalucia import ptma
    from pycensus.transport.mobility.regions.spain.barcelona import emef_districts
    from pycensus.transport.mobility.regions.spain.castello import pmome
    from pycensus.transport.mobility.regions.spain.euskadi import donostia_pmus, em_capv
    from pycensus.transport.mobility.regions.spain.madrid import edm2018
    from pycensus.transport.mobility.regions.spain.malaga import pmus2015
    from pycensus.transport.mobility.regions.spain.tarragona import emq_camp_tarragona
    from pycensus.transport.mobility.regions.spain.valencia import pmus2013
    from pycensus.transport.mobility.regions.spain.zaragoza import encuesta_domiciliaria as zgz

    def dict_frame(d, t="transit_share", w="walk_share"):
        f = pd.DataFrame({k: {"share_transit": v.get(t), "share_walk": v.get(w), "share_motorized": v.get("car_share")} for k, v in d.items()}).T.astype(float)
        f["share_active"] = f["share_walk"]   # the commuting tables have no cycling; "company transport or other" is neither transit, motorized nor active
        f["share_motorized"] = f["share_motorized"].fillna((1.0 - f["share_transit"] - f["share_active"]).clip(lower=0))
        return f

    def shares(g, prefix):
        g = g.copy()
        tot = g[f"{prefix}_tripsTotal"].astype(float)
        g["share_transit"] = g[f"{prefix}_publicTransportTrips"].astype(float) / tot
        g["share_walk"] = g[f"{prefix}_walkTrips"].astype(float) / tot
        g["share_bicycle"] = g[f"{prefix}_bikeTrips"].astype(float) / tot
        return _modes(g)

    def malaga():
        z = pmus2015.zones(cache_dir=cache_dir)
        t = pmus2015.table()
        t = t[t["basis"] == "residents"].set_index("zone")
        z["share_walk"] = z["zone"].map(t["walk"])   # the plan has no cycling category: bicycle is in "other"
        return _modes(z)

    std = {c: c for c in ("share_transit", "share_motorized", "share_active", "share_walk")}
    return [
        ("ine_urban", "ine_urban/schema.json", lambda: _on_muni(dict_frame(ine_urban.municipalities(2021, cache_dir)), muni_polys(), std)),
        ("ecepov", "ecepov/schema.json", lambda: _on_muni(dict_frame(ecepov.municipalities(cache_dir)), muni_polys(), std)),
        ("edm2018", "madrid/edm2018/schema.json", lambda: _modes(edm2018.mode_shares_geo(cache_dir))),
        ("emef_districts", "barcelona/emef_districts/schema.json", lambda: _modes(emef_districts.districts_geo("origin", cache_dir), active=("share_active",))),
        ("encuesta_domiciliaria", "zaragoza/encuesta_domiciliaria/schema.json", lambda: _modes(zgz.districts_geo("trips", cache_dir))),
        ("pmome", "castello/pmome/schema.json", lambda: _on_muni(_modes(pmome.municipalities(cache_dir)), muni_polys(), std)),
        ("em_capv", "euskadi/em_capv/schema.json", lambda: shares(em_capv.load(cache_dir=cache_dir), "emcapv")),
        ("donostia_pmus", "euskadi/donostia_pmus/schema.json", lambda: shares(donostia_pmus.load(cache_dir=cache_dir), "donpmus")),
        ("emq_camp_tarragona", "tarragona/emq_camp_tarragona/schema.json",
         lambda: _on_muni(_modes(emq_camp_tarragona.municipalities(cache_dir), walk="share_active", active=("share_active",)).drop(columns="share_walk"), muni_polys(),
                          {"share_transit": "share_transit", "share_motorized": "share_motorized", "share_active": "share_active"})),   # the survey gives active modes together (no walk alone)
        ("ptma", "andalucia/ptma/schema.json", lambda: _on_muni(ptma.municipalities(), muni_polys(), {"share_transit": "share_transit"})),
        ("ptma_macrozone", "andalucia/ptma/schema_macrozone.json", lambda: _on_muni(ptma.macrozone_municipalities(), muni_polys(), {"share_transit": "share_transit"})),
        ("malaga_pmus2015", "malaga/pmus2015/schema.json", malaga),
        ("valencia_pmus2013", "valencia/pmus2013/schema.json", lambda: _modes(pmus2013.zones(cache_dir=cache_dir).rename(columns={"walk": "share_walk"}))),
        ("all_trips", "all_trips/schema.json", lambda: _on_muni(all_trips.municipalities(), muni_polys(), std)),
    ]


def layers(cache_dir: Optional[str] = None, municipalities: Optional[gpd.GeoDataFrame] = None, measure: str = "transit_motorized", label_resolution: bool = True) -> list:
    """One ``SourceLayer`` per source (the ones whose data can be loaded and that have the measure; a failing source is left out with a warning, a missing settlement grid is an error).

    Args:
        cache_dir: Cache folder; ``None`` = the pycensus cache.
        municipalities: GeoDataFrame with ``key`` (``norm(name)``) and the municipal polygons; ``None`` = the INE municipal boundaries.
        label_resolution: Add the standard resolution label of each polygon (``resolution`` 0-3 and ``resolution_name``; needs the 1 km settlement grid).
        measure: ``transit`` (public transport over all trips, column ``share_transit``), ``motorized`` (``share_motorized``: every motorized mode that is not transit), ``active``
            (``share_active``: walking and cycling), ``walk`` (``share_walk``, a detail of active) or ``transit_motorized`` (``share_transit_motorized`` = transit / (transit + motorized),
            active modes left out: the transit share of every fit and map, the default). Each source keeps its own
            modes; sources without the needed modes are left out of that measure.
    """
    import warnings

    if measure not in MEASURES:
        raise ValueError(f"measure must be one of {sorted(MEASURES)}")
    col = MEASURES[measure]
    out = []
    muni = municipalities
    if label_resolution:   # before the sources: without the grid every one of them would be left out
        from pygeofeatures.urbanization import download

        download()

    def muni_polys():
        nonlocal muni
        muni = muni if muni is not None else _municipal_polygons(cache_dir)
        return muni

    for name, schema, build in _sources(cache_dir, muni_polys):
        try:
            g = build()
            if measure == "transit_motorized":
                if "share_motorized" not in g.columns:
                    continue
                tot = g["share_transit"].astype(float) + g["share_motorized"].astype(float)
                g = g.assign(share_transit_motorized=np.where(tot > 0, g["share_transit"].astype(float) / tot.where(tot > 0), np.nan))
            elif col not in g.columns:
                continue
            g = g[g[col].notna()]
            kind, date = POLYGON_META.get(name, ("", ""))
            if name.startswith("ptma") and not date:
                date = _ptma_years()
            lay = SourceLayer(name, g[[col, "geometry"]], col, _schema_for(HERE / schema, measure), attrs={"polygon_type": kind, "survey_date": date})
            if label_resolution:   # the pycensus standard label of every polygon (0 very low, 1 low, 2 medium, 3 high: ``geohierarchy.resolution``), kept per polygon
                from geohierarchy.resolution import NAMES

                lab = lay.labels_of()
                lay.polygons = lay.polygons.assign(resolution=lab, resolution_name=[NAMES[int(x)] for x in lab])
            out.append(lay)
        except Exception as exc:  # noqa: BLE001 - a source that cannot be loaded must not stop the others
            warnings.warn(f"transit share source {name!r} left out: {exc}")
    return out


def long_distance_layers(dates: Optional[Sequence] = None, cache_dir: Optional[str] = None, trips_per_segment: Optional[float] = None) -> list:
    """The MITMA long-distance rail and air shares (trips over 5 km, by zone of origin) as ``SourceLayer`` s: not part of ``layers()`` because they are not shares of all trips (see
    ``mitma.long_distance``); they are kept apart until it is decided where they count as transit share (``share_rail`` is a lower bound of it wherever local buses or metro exist)."""
    from pycensus.transport.mobility.regions.spain.mitma import long_distance

    return long_distance.layers(dates, cache_dir, trips_per_segment)
