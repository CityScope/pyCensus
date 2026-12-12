"""Shared code of the data sources: one folder per source (API access, constants, boundaries, helpers and the source engines the topic downloaders call).

Users load data from the topic folders (``pycensus.<domain>.<topic>.regions.<country>.<source>``), not from here; see ``pycensus.topic_view``.

Each folder is a source (``us_census``, ``ine``, ``eustat``, ``statcan``, ...) with its own ``api`` / ``constants`` / ``geography`` / ``utils`` and one subpackage per
dataset of the source (``us_census.acs5``, ``ine.censo2021``). ``pycensus._legacy.CLIENT_FOLDER`` maps the old country names (``usa``, ``spain``) to the folders.
"""

from pycensus.clients import (
    catastro,
    cbs,
    destatis,
    estadisticaad,
    eurostat,
    eustat,
    ine,
    ine_chile,
    inegi,
    moi,
    statcan,
    toronto,
    us_census,
)

__all__ = ["catastro", "cbs", "destatis", "estadisticaad", "eurostat", "eustat", "ine", "ine_chile", "inegi", "moi", "statcan", "toronto", "us_census"]
