"""Thin ArcGIS REST client for Andorra's keyless hosted feature services.

Technical aspects:
    The statistics office has no REST/SDMX API; its ArcGIS Hub portal lists
    public FeatureServers:

    - Parish boundaries (7, codes AD-01..AD-07, ``outSR=4326``):
      ``https://www.estadistica.ad/server/rest/services/Estadistica/Cartografia_base/FeatureServer/3``
    - Population by locality (44), with its parish (``parroquia``) and one
      column per year (``pob_2003``, ``pob_2010``..``pob_2025``):
      ``https://sig.govern.ad/server/rest/services/Hosted/Poblaci%C3%B3_2010_2021/FeatureServer/0``
"""

from __future__ import annotations

import re
from typing import List, Optional

import geopandas as gpd
import pandas as pd
import requests
from shapely.geometry import MultiPolygon, Point, Polygon

_TIMEOUT = 60

PARISH_BOUNDARY_URL = (
    "https://sig.govern.ad/server/rest/services/Estadistica/"
    "Cartografia_base/FeatureServer/3"
)
# The same service on www.estadistica.ad redirects to the Hub web portal.
POPULATION_BY_LOCALITY_URL = (
    "https://sig.govern.ad/server/rest/services/Hosted/"
    "Poblaci%C3%B3_2010_2021/FeatureServer/0"
)

# Building footprints with parish name (``parròquia``); 2019 is the only year.
BUILDINGS_URL = "https://sig.govern.ad/server/rest/services/Hosted/Edificis_2019/FeatureServer/0"

# Business register points: ``PARROQUIA`` N is parish ``AD-0N``, ``Es_Activa``
# flags active ones. Current state only, whatever the requested year.
BUSINESSES_URL = "https://sig.govern.ad/server/rest/services/Estadistica/REE_Ubicaci%C3%B3/FeatureServer/1"

# Population by nationality and parish exists only in the statistics office's PDF
# bulletins (section 2.2); there is no index to find the latest, so one is pinned
# and returned whatever the requested year.
NATIONALITY_BULLETIN_URL = (
    "https://sig.govern.ad/SIGDDE.Public/Files/Documents/"
    "Notes_premsa_noticies/A001_20250313_A.pdf"
)
NATIONALITY_BULLETIN_SNAPSHOT_DATE = "2025-02-28"

# Column order of that table (PARISH_CODES order), followed by a "Total" column.
_NATIONALITY_TABLE_PARISH_ORDER = (
    "AD-01",
    "AD-02",
    "AD-03",
    "AD-04",
    "AD-05",
    "AD-06",
    "AD-07",
    "AD",
)


def query_features(
    url: str,
    where: str = "1=1",
    out_fields: str = "*",
    return_geometry: bool = True,
    out_sr: int = 4326,
) -> List[dict]:
    """Fetch every feature matching ``where`` from an ArcGIS FeatureServer layer.

    Both real services used by this module return their full result set
    (7 parishes, 44 localities) in a single unpaginated request -- verified
    live -- so no ``resultOffset`` pagination loop is needed here (unlike
    :mod:`pycensus.israel.arcgis`, which fetches much larger result sets).

    Args:
        url: Full FeatureServer layer URL.
        where: SQL ``WHERE`` clause (default ``"1=1"``, i.e. everything).
        out_fields: Comma-separated field list, or ``"*"``.
        return_geometry: Whether to request geometry.
        out_sr: Output spatial reference. Both real services here accept
            server-side reprojection to ``4326``, verified.

    Returns:
        List of raw Esri JSON feature dicts (``{"attributes": {...},
        "geometry": {...}}``).

    Raises:
        requests.HTTPError: If the request fails.
        RuntimeError: If the server returns an error payload.
    """
    params = {
        "where": where,
        "outFields": out_fields,
        "returnGeometry": str(return_geometry).lower(),
        "outSR": out_sr,
        "f": "json",
    }
    resp = requests.get(f"{url}/query", params=params, timeout=_TIMEOUT)
    resp.raise_for_status()
    data = resp.json()
    if "error" in data:
        raise RuntimeError(f"ArcGIS query error from {url}: {data['error']}")
    return data.get("features", [])


def query_group_count(url: str, group_field: str, where: str = "1=1", count_field: Optional[str] = None) -> pd.DataFrame:
    """Run a groupBy/count statistics query against an ArcGIS FeatureServer layer.

    Both real services used here (``BUILDINGS_URL``, ``BUSINESSES_URL``)
    support ``outStatistics``/``groupByFieldsForStatistics``-23.

    Args:
        url: Full FeatureServer layer URL.
        group_field: Field to group by (e.g. parish name/code field).
        where: SQL ``WHERE`` clause (default ``"1=1"``).

    Returns:
        DataFrame with ``group_field`` and a ``count`` integer column.

    Raises:
        requests.HTTPError: If the request fails.
        RuntimeError: If the server returns an error payload.
    """
    import json as _json

    params = {
        "where": where,
        "outFields": group_field,
        "groupByFieldsForStatistics": group_field,
        "outStatistics": _json.dumps(
            [{"statisticType": "count", "onStatisticField": count_field or group_field, "outStatisticFieldName": "cnt"}],
            separators=(",", ":"),
        ),
        "f": "json",
    }
    resp = requests.get(f"{url}/query", params=params, timeout=_TIMEOUT)
    resp.raise_for_status()
    data = resp.json()
    if "error" in data:
        raise RuntimeError(f"ArcGIS statistics query error from {url}: {data['error']}")
    rows = [f["attributes"] for f in data.get("features", [])]
    df = pd.DataFrame(rows)
    return df.rename(columns={"cnt": "count"})


def _esri_geometry_to_shapely(geom: dict):
    if geom is None:
        return None
    if "rings" in geom:
        rings = geom["rings"]
        polys = [Polygon(rings[0], holes=rings[1:])] if len(rings) else []
        # A feature can be a real multi-ring polygon with more than one
        # outer ring (e.g. an exclave); Esri JSON doesn't distinguish outer
        # from hole rings explicitly, but for Andorra's 7 parishes each
        # feature is a single simple polygon, so the first
        # ring is treated as the (only) outer ring.
        return polys[0] if polys else None
    if "x" in geom and "y" in geom:
        return Point(geom["x"], geom["y"])
    return None


def features_to_geodataframe(features: List[dict]) -> gpd.GeoDataFrame:
    """Convert raw Esri JSON features (from :func:`query_features`) to a GeoDataFrame in EPSG:4326.

    Args:
        features: Esri JSON features.

    Returns:
        GeoDataFrame in EPSG:4326 (empty when there are no features).
    """
    if not features:
        return gpd.GeoDataFrame({}, geometry=[], crs=4326)
    rows = [f["attributes"] for f in features]
    geoms = [_esri_geometry_to_shapely(f.get("geometry")) for f in features]
    return gpd.GeoDataFrame(rows, geometry=geoms, crs=4326)


def fetch_parish_boundaries() -> gpd.GeoDataFrame:
    """Fetch Andorra's 7 real parish (comú) boundary polygons, in EPSG:4326.

    Returns:
        GeoDataFrame with ``Nom`` (parish name), ``Codi`` (ISO 3166-2:AD
        code), and geometry columns.
    """
    features = query_features(PARISH_BOUNDARY_URL, out_fields="Nom,Codi,OID_1,Descrip")
    return features_to_geodataframe(features)


def fetch_population_by_locality() -> pd.DataFrame:
    """Fetch every locality's ("poble") population by year, real values from estadistica.ad.

    Returns:
        DataFrame with ``poblacio`` (locality name), ``parroquia`` (parish
        name -- see :data:`pycensus.andorra.constants.PARISH_NAME_ALIASES`
        for one known misspelling in this source), and one ``pob_<year>``
        integer column per year the source publishes (2003, 2010-2025).
    """
    features = query_features(POPULATION_BY_LOCALITY_URL, return_geometry=False)
    rows = [f["attributes"] for f in features]
    return pd.DataFrame(rows)


def fetch_building_counts_by_parish() -> pd.DataFrame:
    """Fetch building-footprint counts per parish, real values from the 2019 Edificis layer.

    Returns:
        DataFrame with ``parròquia`` (real parish name) and ``count``
        (integer number of building-footprint polygons in that parish).
    """
    return query_group_count(BUILDINGS_URL, group_field="parròquia")


def fetch_active_business_counts_by_parish() -> pd.DataFrame:
    """Fetch active-business counts per parish, real values from the REE business register.

    Returns:
        DataFrame with ``PARROQUIA`` (integer 1-7, matching ISO 3166-2:AD
        suffix) and ``count`` (integer number of active businesses, i.e.
        rows with ``Es_Activa = 1``, in that parish).
    """
    return query_group_count(
        BUSINESSES_URL, group_field="PARROQUIA", where="Es_Activa=1", count_field="objectID_empresa"
    )


def _cluster_pdf_number_rows(words: List[dict]) -> List[dict]:
    """Group a page's numeric words into row-bands, then column-clusters within each row.

    The bulletin PDF's data-table digits are real, horizontal (unrotated)
    text -- but the underlying PDF renders each digit/comma/dot as its own
    text run, so ``pdfplumber``'s word extraction never reassembles a full
    number like ``"1.726"`` into one token, and no ``extract_tables``
    grid is detected either. This reassembles numbers the same way a human reading
    the rendered page would: words are grouped into horizontal row-bands by
    close ``top`` (y-position), then within each row, adjacent words are
    merged into one number whenever the horizontal gap between them is
    small (real spacing between digits of the same printed number, as
    opposed to the larger gap between distinct table columns).

    Returns:
        List of ``{"top": float, "values": [str, ...]}`` dicts, one per
        row-band, each row's ``values`` sorted left-to-right.
    """
    rows: List[dict] = []
    for w in sorted(words, key=lambda w: (w["top"], w["x0"])):
        target = None
        for r in rows:
            if abs(r["top"] - w["top"]) < 1.0:
                target = r
                break
        if target is None:
            target = {"top": w["top"], "words": []}
            rows.append(target)
        target["words"].append(w)

    result = []
    for r in rows:
        ws = sorted(r["words"], key=lambda w: w["x0"])
        clusters = [[ws[0]]]
        for prev, cur in zip(ws, ws[1:]):
            if cur["x0"] - prev["x1"] > 3:
                clusters.append([cur])
            else:
                clusters[-1].append(cur)
        values = ["".join(x["text"] for x in c) for c in clusters]
        result.append({"top": r["top"], "values": values})
    return result


def _nationality_rows(content: bytes, url: str) -> list:
    """The 8 rows of 16 numbers below the "nacionalitat" heading, top to bottom."""
    import io

    import pdfplumber

    # Every page mentioning the word "nacionalitat" is checked (the table
    # of contents also contains it), rather than trusting the first/last
    # match -- the real target page is identified structurally, by
    # actually finding a page whose numeric words below that heading
    # cluster into exactly 8 rows of 16 values (the real table shape),
    # not by assuming a fixed page number.
    data_rows = None
    with pdfplumber.open(io.BytesIO(content)) as pdf:
        for page in pdf.pages:
            words = page.extract_words()
            headings = [
                w for w in words if w["text"] == "nacionalitat" and w["top"] > 100
            ]
            if not headings:
                continue
            heading_top = headings[-1]["top"]
            numeric_words = [
                w
                for w in words
                if re.fullmatch(r"[0-9.,]+", w["text"]) and w["top"] > heading_top
            ]
            rows = _cluster_pdf_number_rows(numeric_words)
            candidate_rows = [r for r in rows if len(r["values"]) == 16]
            if len(candidate_rows) == 8:
                data_rows = candidate_rows
                break

    if data_rows is None:
        raise RuntimeError(
            f"Could not find the 8-row/16-value 'Poblacio per nacionalitat' "
            f"table in any page of the PDF at {url}"
        )
    data_rows.sort(key=lambda r: r["top"])
    return data_rows


def _check_nationality_table(rows: List[List[int]], url: str) -> None:
    """Raise unless the nationality rows add up in every column."""
    andorrana1, espanyola, francesa, portuguesa, altres, andorrana2, estrangera, total = rows

    for col in range(8):
        single_sum = (
            andorrana1[col] + espanyola[col] + francesa[col] + portuguesa[col] + altres[col]
        )
        if single_sum != total[col]:
            raise RuntimeError(
                f"Nationality breakdown doesn't sum to Total in column {col} of {url}: "
                f"{single_sum} != {total[col]}"
            )
        if andorrana1[col] != andorrana2[col]:
            raise RuntimeError(
                f"Repeated Andorrana row mismatch in column {col} of {url}: "
                f"{andorrana1[col]} != {andorrana2[col]}"
            )
        if andorrana2[col] + estrangera[col] != total[col]:
            raise RuntimeError(
                f"Andorrana + Estrangera doesn't equal Total in column {col} of {url}: "
                f"{andorrana2[col]} + {estrangera[col]} != {total[col]}"
            )


def fetch_population_by_nationality_and_parish(
    url: str = NATIONALITY_BULLETIN_URL,
) -> pd.DataFrame:
    """Population and foreign nationals by parish from the statistics bulletin PDF, cross-checked.

    Args:
        url: URL of the bulletin PDF.

    Returns:
        DataFrame [GEOID (parish codes and "AD"), foreign_nationality, population].

    Raises:
        requests.HTTPError: The download failed.
        RuntimeError: The table is not found or does not add up.
    """
    resp = requests.get(url, timeout=_TIMEOUT)
    resp.raise_for_status()
    data_rows = _nationality_rows(resp.content, url)

    def _row_ints(row) -> List[int]:
        # values alternate n, %, n, %, ... -- take the n's (even indices).
        return [int(row["values"][i].replace(".", "")) for i in range(0, 16, 2)]

    rows = [_row_ints(r) for r in data_rows]
    _check_nationality_table(rows, url)
    estrangera, total = rows[6], rows[7]

    return pd.DataFrame(
        {
            "GEOID": list(_NATIONALITY_TABLE_PARISH_ORDER),
            "foreign_nationality": estrangera,
            "population": total,
        }
    )


__all__ = [
    "PARISH_BOUNDARY_URL",
    "POPULATION_BY_LOCALITY_URL",
    "BUILDINGS_URL",
    "BUSINESSES_URL",
    "NATIONALITY_BULLETIN_URL",
    "NATIONALITY_BULLETIN_SNAPSHOT_DATE",
    "query_features",
    "query_group_count",
    "features_to_geodataframe",
    "fetch_parish_boundaries",
    "fetch_population_by_locality",
    "fetch_building_counts_by_parish",
    "fetch_active_business_counts_by_parish",
    "fetch_population_by_nationality_and_parish",
]
