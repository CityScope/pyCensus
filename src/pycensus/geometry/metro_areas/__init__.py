"""Metropolitan areas of a country as groups of its municipalities (or counties), the same call for every country.

* Europe: the functional urban areas of Eurostat (GISCO URAU 2024): a municipality belongs to the area its inner point lies in.
* United States: the core based statistical areas of the Census Bureau (2023 delineation): a county belongs to the area the table says.

    metro_areas.members(municipalities, "ES")      # {"areas": {code: name}, "members": {municipality id: code}}

The files are downloaded once into the cache (``<cache root>/urau`` and ``<cache root>/census_cbsa``).
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

import geopandas as gpd
import pandas as pd

URAU = "URAU_RG_100K_2024_4326.geojson"
URAU_URL = f"https://gisco-services.ec.europa.eu/distribution/v2/urau/geojson/{URAU}"
CBSA = "list1.xlsx"
CBSA_URL = "https://www2.census.gov/programs-surveys/metro-micro/geographies/reference-files/2023/delineation-files/list1_2023.xlsx"
GISCO_CODE = {"GR": "EL", "GB": "UK"}   # Eurostat's own country codes


def _file(folder: str, name: str, url: str, cache_dir: Optional[str]) -> Path:
    from geohierarchy.cache import package_cache_dir

    from pycensus._http import cached

    return cached(name, url, str(cache_dir or package_cache_dir("", "PYCENSUS_CACHE_DIR", folder)))


def functional_urban_areas(country: str, cache_dir: Optional[str] = None) -> gpd.GeoDataFrame:
    """``code, name, geometry`` (EPSG:4326) of Eurostat's functional urban areas of a country.

    Args:
        country: Country key, name or ISO code.
        cache_dir: Folder of the file; None = the shared cache.
    """
    from pycensus import levels

    code = levels.iso2(country)
    g = gpd.read_file(_file("urau", URAU, URAU_URL, cache_dir))
    g = g[(g["CNTR_CODE"] == GISCO_CODE.get(code, code)) & (g["URAU_CATG"] == "F")]
    return g.rename(columns={"URAU_CODE": "code", "URAU_NAME": "name"})[["code", "name", "geometry"]].to_crs(4326).reset_index(drop=True)


def us_delineation(micro: bool = True, cache_dir: Optional[str] = None) -> pd.DataFrame:
    """``county, code, name, micro`` of the core based statistical areas, one row per county (5-digit FIPS).

    Args:
        micro: With the micropolitan areas.
        cache_dir: Folder of the file; None = the shared cache.
    """
    d = pd.read_excel(_file("census_cbsa", CBSA, CBSA_URL, cache_dir), header=2, dtype=str).dropna(subset=["CBSA Code", "FIPS State Code", "FIPS County Code"])
    small = d["Metropolitan/Micropolitan Statistical Area"].str.startswith("Micro")
    t = pd.DataFrame({"county": d["FIPS State Code"] + d["FIPS County Code"], "code": d["CBSA Code"], "name": d["CBSA Title"], "micro": small})
    return (t if micro else t[~small]).reset_index(drop=True)


def members(units: gpd.GeoDataFrame, country: str, cache_dir: Optional[str] = None) -> dict:
    """``{"areas": {code: name}, "members": {unit id: code}}`` of the metropolitan areas of a country.

    Args:
        units: ``GEOID, geometry`` of every municipality (US: counties; their geometry is not used).
        country: Country key, name or ISO code.
        cache_dir: Folder of the source file; None = the shared cache.
    """
    from pycensus import levels

    ids = units["GEOID"].astype(str).to_numpy()
    if levels.country_key(country) == "usa":
        t = us_delineation(micro=False, cache_dir=cache_dir)
        t = t[t["county"].isin(set(ids))]
        return {"areas": dict(zip(t["code"], t["name"])), "members": dict(zip(t["county"], t["code"]))}
    fua = functional_urban_areas(country, cache_dir)
    pts = gpd.GeoDataFrame({"id": ids}, geometry=units.geometry.representative_point().to_numpy(), crs=units.crs).to_crs(4326)
    j = gpd.sjoin(pts, fua, how="inner", predicate="within").drop_duplicates("id")
    return {"areas": dict(zip(fua["code"], fua["name"])), "members": dict(zip(j["id"], j["code"]))}
