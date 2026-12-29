"""API client info for Euskadi's Eustat Data Bank.

Technical aspects:
    Keyless API: ``GET https://www.eustat.eus/bankupx/api/v1/{lang}/DB``
    (``es``/``eu``/``en``) lists tables, ``GET .../DB/{table_id}`` gives
    metadata and ``POST`` there with ``{"query": [...]}`` gives data
    (JSON-stat by default). The Euskadi web portals reject clients without a
    browser ``User-Agent``.

    This module only documents the API: ``eustat/loader.py`` uses GISCO LAU
    2021. Section geometry and population exist
    (``geo.euskadi.eus``, "elementos" CSV pages), but Eustat's section totals
    are less accurate than INE's, so Euskadi routes through ``spain``.

Source:
    https://es.eustat.eus/ayuda_banco_API.html
"""

from __future__ import annotations

BASE_URL = "https://www.eustat.eus/bankupx/api/v1"


def list_tables_url(lang: str = "es") -> str:
    """URL that lists every table in Eustat's Data Bank.

    Args:
        lang: Language code.

    Returns:
        The URL.
    """
    return f"{BASE_URL}/{lang}/DB"


def table_url(table_id: str, lang: str = "es") -> str:
    """URL for one table's metadata (``GET``) or data (``POST`` with a JSON ``{"query": [...]}`` body).

    Args:
        table_id: Eustat table id.
        lang: Language code.

    Returns:
        The URL.
    """
    return f"{BASE_URL}/{lang}/DB/{table_id}"


__all__ = ["BASE_URL", "list_tables_url", "table_url"]
