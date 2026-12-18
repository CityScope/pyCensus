# pyCensus

Census and building data for many countries, in **one shared set of column names**.

Each loader downloads an official source once (cached), and returns a GeoDataFrame: one row per census unit (block, tract,
section, grid cell...), a `GEOID`, and its columns. A column keeps its source name (`acs5_povertyBelow100`), and when the
concept is shared across countries it is also given the global name (`povertyPopulation`), so the same code works for
the US ACS, Spain's INE or Chile's census.

```python
from pycensus.demography.population.regions.usa import acs5
from pycensus.economy.income.regions.usa import acs5 as income
from pycensus.topic_view import load_topics

tracts = acs5.load(aoi=my_area, level="tract")
both = load_topics([acs5, income], my_area, level="tract")      # two topics, one request
tracts.acs5["population"]                  # the column; .density and .relative give per-area and per-total values
```

## What is inside

| Part | What |
|---|---|
| `pycensus.<domain>.<topic>` | the downloaders, one folder per topic, then `worldwide` / `regions`, country, source (demography, society, economy, transport, land, geometry) |
| `pycensus.clients.<source>` | shared code of a source: API access, constants, boundaries, helpers (not the way to use the downloaders) |
| `pycensus.clients.eurostat` | shared code of the EU-wide Eurostat / GISCO sources |
| `pycensus.demography.population.worldwide` | WorldPop population grids and GlobalBuildingAtlas population model, for anywhere |
| `pycensus.land.cadaster` | buildings (floor area, floors, use, dwellings) from cadastres in one schema |
| `pycensus.land.urbanization` | degree of urbanisation of every 1 km cell of the world (GHSL), and the high / medium / low / very low resolution label of any native polygon |
| `pycensus/census/global_schema.json` | the global columns |

## Resolution classes

* **low**: municipalities or larger. Never used in regressions.
* **normal**: split below the municipality wherever a municipality has 10,000 people or more.
* **high**: normal, and no unit with more than 5,000 people is larger than 1 km². Only `high` data go into the census tab
  of the maps.

## Caching and keys

Downloads go to the shared cache root (`PTLOS_CACHE_DIR` or `geohierarchy.set_cache_root`; a temporary folder by default). Two sources need a free API key (US Census, Destatis
GENESIS); put it in `api_keys.json` or the environment variable. Everything else is keyless.

## Guides

* [Agent guide](AGENT_GUIDE_NEW_CITY_OR_COUNTRY.md): how to add a census, a cadastre or another source, what to search,
  what to check.
* [Global columns](GLOBAL_CENSUS_COLUMNS.md): every shared column, its definition and which sources supply it.
