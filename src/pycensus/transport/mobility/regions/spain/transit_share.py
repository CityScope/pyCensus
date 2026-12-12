"""The transit share of Spain from every source on its own polygons, ready for ``pycensus.compose`` (the source-free ``transit_share`` column).

    from pycensus.transport.mobility.regions.spain import transit_share
    layers = transit_share.layers()                                    # SourceLayer of each source (polygons, column, schema)
    from pycensus.compose import common_column, common_column_polygons
    out = common_column("transit_share", layers, h3_cells)             # a high-resolution layer: the surveys where they exist, INE elsewhere
    out = common_column_polygons("transit_share", layers, municipalities, target=None)   # a municipal layer: INE alone where it meets the target

Sources: INE Urban Indicators and ECEPOV (municipalities), the Madrid EDM 2018 (1,259 zones), the Barcelona EMEF 2022 (10 districts), the Zaragoza household survey
(14 urban districts) and the Castello metropolitan survey 2018 (14 municipalities). The quality of each is the ``data_type`` of its column in its ``schema.json``.
"""
from __future__ import annotations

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


def layers(cache_dir: Optional[str] = None, municipalities: Optional[gpd.GeoDataFrame] = None) -> list:
    """One ``SourceLayer`` per source (the ones whose data can be loaded; a failing source is left out with a warning).

    Args:
        cache_dir: Cache folder; ``None`` = the pycensus cache.
        municipalities: GeoDataFrame with ``key`` (``norm(name)``) and the municipal polygons; ``None`` = the INE municipal boundaries.
    """
    import warnings

    out = []

    def add(name, schema, column, build):
        try:
            out.append(SourceLayer(name, build(), column, HERE / schema))
        except Exception as exc:  # noqa: BLE001 - a source that cannot be loaded must not stop the others
            warnings.warn(f"transit share source {name!r} left out: {exc}")

    muni = municipalities if municipalities is not None else None

    def muni_polys():
        nonlocal muni
        muni = muni if muni is not None else _municipal_polygons(cache_dir)
        return muni

    from pycensus.transport.mobility.regions.spain import ecepov, ine_urban
    from pycensus.transport.mobility.regions.spain.barcelona import emef_districts
    from pycensus.transport.mobility.regions.spain.castello import pmome
    from pycensus.transport.mobility.regions.spain.madrid import edm2018
    from pycensus.transport.mobility.regions.spain.zaragoza import encuesta_domiciliaria as zgz

    add("ine_urban", "ine_urban/schema.json", "transit_share",
        lambda: _on_municipalities({k: v["transit_share"] for k, v in ine_urban.municipalities(2021, cache_dir).items()}, "transit_share", muni_polys()))
    add("ecepov", "ecepov/schema.json", "transit_share",
        lambda: _on_municipalities({k: v["transit_share"] for k, v in ecepov.municipalities(cache_dir).items()}, "transit_share", muni_polys()))
    add("edm2018", "madrid/edm2018/schema.json", "share_transit", lambda: edm2018.mode_shares_geo(cache_dir)[["zone", "share_transit", "geometry"]])
    add("emef_districts", "barcelona/emef_districts/schema.json", "share_transit", lambda: emef_districts.districts_geo("origin", cache_dir)[["district", "share_transit", "geometry"]])
    add("encuesta_domiciliaria", "zaragoza/encuesta_domiciliaria/schema.json", "transit", lambda: zgz.districts_geo("trips", cache_dir)[["district", "transit", "geometry"]])
    add("pmome", "castello/pmome/schema.json", "share_transit",
        lambda: _on_municipalities(pmome.municipalities(cache_dir)["share_transit"].to_dict(), "share_transit", muni_polys()))
    from pycensus.transport.mobility.regions.spain.euskadi import donostia_pmus, em_capv

    def shares(g, prefix):
        g = g.copy()
        g["share_transit"] = g[f"{prefix}_publicTransportTrips"].astype(float) / g[f"{prefix}_tripsTotal"].astype(float)
        return g[["share_transit", "geometry"]]

    add("em_capv", "euskadi/em_capv/schema.json", "share_transit", lambda: shares(em_capv.load(cache_dir=cache_dir), "emcapv"))
    add("donostia_pmus", "euskadi/donostia_pmus/schema.json", "share_transit", lambda: shares(donostia_pmus.load(cache_dir=cache_dir), "donpmus"))
    from pycensus.transport.mobility.regions.spain.tarragona import emq_camp_tarragona

    add("emq_camp_tarragona", "tarragona/emq_camp_tarragona/schema.json", "share_transit",
        lambda: _on_municipalities(emq_camp_tarragona.municipalities(cache_dir)["share_transit"].to_dict(), "share_transit", muni_polys()))
    return out
