# Harmonisation

One name for comparable quantities only. Mapping goes source → country → global (`census/global_schema.json`); source columns are kept. Unmatched columns are never compared.

Check definition, universe, year, geometry, units and data type (`real`, `survey`, `model`). For duplicates, `geohierarchy.resolution.coalesce` picks submunicipal, then count over survey over model, then finest ([rules](../COLUMN_NAMES.md)).

**Example.** US ACS "population 65+" for Cambridge and another country's "60+" must keep different names.
