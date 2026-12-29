"""API client for Spain's Censo de Poblacion y Viviendas 2021 (SDC21) dissemination API.

Technical aspects:
    A keyless POST-JSON API (``https://www.ine.es/Censo2021/api``), separate
    from the Tempus3/Padron one; manual:
    https://www.ine.es/dyngs/DataLab/es/manual.html?cid=1259945952385. Example:
    ``{"tabla": "per.ppal", "idioma": "ES", "metrica": ["SPERSONAS"],
    "variables": ["ID_RESIDENCIA_N3", "ID_RESIDENCIA_N5"]}``.

    ``ID_RESIDENCIA_N5`` carries the 10-digit section code, as
    ``spain.api.fetch_padron_secciones``. The finest geography is the census
    section. Counts are rounded for disclosure control.

Source:
    https://www.ine.es/Censo2021/api
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import List, Optional

import pandas as pd
import requests
from pycensus.clients.ine import _http as _ine_http

CENSO2021_API_URL = "https://www.ine.es/Censo2021/api"

# The API is slow and flaky under load (stray 404s that succeed on retry, and
# ~20 MB category queries taking up to ~3 min), hence a long timeout and retries.
_DEFAULT_TIMEOUT = 300
_MAX_ATTEMPTS = 4
_RETRY_BACKOFF_SECONDS = 10

# Real table names verified against SDC21's own metadata (see module
# docstring) -- "per.ppal" is "Total de Personas" (all persons).
TABLE_PERSONS = "per.ppal"
TABLE_HOUSEHOLDS = "hog"

METRIC_PERSONS = "SPERSONAS"
METRIC_HOUSEHOLDS = "SHOGARES"

# The section-geography variable, present on every SDC21 table.
VAR_SECTION = "ID_RESIDENCIA_N5"

_SECTION_CODE_RE = re.compile(r"(\d{10})")


def fetch_section_breakdown(
    table: str,
    metric: str,
    variable: Optional[str],
    raw_cache_path: Optional[Path] = None,
    timeout: int = _DEFAULT_TIMEOUT,
) -> pd.DataFrame:
    """Fetch (or read cached) nationwide section-level breakdown of one SDC21 category variable.

    Args:
        table: SDC21 table name (e.g. ``"per.ppal"``, ``"hog"``).
        metric: SDC21 metric name for that table (e.g. ``"SPERSONAS"``).
        variable: SDC21 category variable name (e.g. ``"ID_ESREAL_GR5"``),
            combined with :data:`VAR_SECTION` in the request so every row
            is both section-located and category-labeled. If ``None`` (or
            equal to :data:`VAR_SECTION`), the request uses only
            :data:`VAR_SECTION` -- the SDC21 API 404s on a request with the
            same variable named twice -- and every row's ``category`` is
            ``None`` (there is no category breakdown, e.g. households).
        raw_cache_path: If given and it already exists, read the raw JSON
            response from there instead of hitting the network; if given
            and it does not exist, the downloaded response is written
            there for next time.
        timeout: HTTP timeout in seconds.

    Returns:
        Long-format DataFrame with columns ``GEOID`` (10-digit CUSEC
        section code), ``category`` (the raw SDC21 label string for
        ``variable``), ``value``.

    Raises:
        requests.HTTPError: If the SDC21 API request fails.
    """
    has_category = variable is not None and variable != VAR_SECTION

    payload = None
    if raw_cache_path is not None and raw_cache_path.exists():
        payload = json.loads(raw_cache_path.read_text(encoding="utf-8"))
        if not payload.get("data"):   # an empty answer cached by an earlier failed request (all-zero employed / unemployed in Gipuzkoa): ask again
            payload = None
    if payload is None:
        variables = [VAR_SECTION, variable] if has_category else [VAR_SECTION]
        params = {
            "tabla": table,
            "idioma": "ES",
            "metrica": [metric],
            "variables": variables,
        }
        last_exc: Optional[Exception] = None
        response = None
        for attempt in range(1, _MAX_ATTEMPTS + 1):
            try:
                response = _ine_http.post(
                    CENSO2021_API_URL, json=params, headers={"Content-type": "application/json"}, timeout=timeout
                )
                response.raise_for_status()
                last_exc = None
                break
            except (requests.exceptions.RequestException,) as exc:
                last_exc = exc
                response = None
                if attempt < _MAX_ATTEMPTS:
                    time.sleep(_RETRY_BACKOFF_SECONDS * attempt)
        if last_exc is not None or response is None:
            raise last_exc  # type: ignore[misc]
        payload = response.json()
        if not payload.get("data"):
            raise ValueError(f"SDC21 returned no rows for {table}/{metric}/{variable}; not caching an empty answer")
        if raw_cache_path is not None:
            raw_cache_path.parent.mkdir(parents=True, exist_ok=True)
            raw_cache_path.write_text(json.dumps(payload))

    return _parse_section_breakdown(payload, variable if has_category else None, metric)


def _parse_section_breakdown(payload: dict, variable: Optional[str], metric: str) -> pd.DataFrame:
    """Reshape SDC21's ``{"data": [{...}]}`` response into one row per (section, category)."""
    rows: List[dict] = []
    for row in payload.get("data", []):
        section_raw = row.get(VAR_SECTION, "")
        match = _SECTION_CODE_RE.search(str(section_raw))
        if match is None:
            continue
        rows.append(
            {
                "GEOID": match.group(1),
                "category": row.get(variable) if variable is not None else None,
                "value": row.get(metric),
            }
        )
    return pd.DataFrame(rows, columns=["GEOID", "category", "value"])


__all__ = [
    "fetch_section_breakdown",
    "CENSO2021_API_URL",
    "TABLE_PERSONS",
    "TABLE_HOUSEHOLDS",
    "METRIC_PERSONS",
    "METRIC_HOUSEHOLDS",
    "VAR_SECTION",
]
