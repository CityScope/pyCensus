# Adding a geometry, a source or a country

Every downloader sits in one folder, `<domain>/<topic>/<worldwide|regions>/<country>/[<part>/]<downloader>/`
(domains: geometry, demography, society, economy, transport, land), and the schema files above it say what its names mean.

```
src/pycensus/
  census/global_schema.json                      the global names (+ info); nothing below is listed here
  geometry/census_units/regions/<country>/schema.json     the country's levels (own names -> global rungs) and their geometry downloaders
  <domain>/<topic>/regions/<country>/schema.json          the country's columns (own names -> global names, or null)
  <domain>/<topic>/regions/<country>/<part>/schema.json   optional: a part of a country (spain/euskadi) -> the country's names
  <domain>/<topic>/regions/<country>/[<part>/]<source>/   __init__.py (load), schema.json (its own columns), loader code
  clients/<source family>/                                shared API, geography and constants of one provider
```

What each schema key means: [SCHEMAS.md](SCHEMAS.md). Level names and the global ladder: [GEOMETRY_LEVELS.md](GEOMETRY_LEVELS.md).
Column names, universes and the duplicate rule: [COLUMN_NAMES.md](COLUMN_NAMES.md). The step list for an AI agent: [AGENT_GUIDE_NEW_CITY_OR_COUNTRY.md](AGENT_GUIDE_NEW_CITY_OR_COUNTRY.md).

## A new country (or a part of one)

1. Write `geometry/census_units/regions/<country>/schema.json`: the country's **own** level names, coarse to fine, each with `global`
   (`nation, region, subregion, municipality, district, section, block`; a string, a list or `null`) and `geometry` (the downloader folder, `null` while none exists).
   One global name belongs to at most one level of the country. Only `block` may be missing. A part of a country (`spain/euskadi`) uses `country_level` (the parent's level) in place of `global`.
2. Add a `tests/test_<country>.py` check that `pycensus.levels.resolve("<level>", "<country>")` returns what the loaders expect (copy `tests/test_chile.py`).
3. If the provider has an API or boundary service, put the shared code in `clients/<family>/` (`geography.py`, `constants.py`, `api.py`) and register the country in `pycensus.naming.CLIENT_FOLDER`.

## A new geometry (a level of an existing country)

1. Add the level to the country's `schema.json` (own name, `global`, `info`, `geometry`).
2. In `clients/<family>/geography.py` add the level to `IMPLEMENTED_LEVELS` with its id column and its download (official file, else the provider's boundary service), output EPSG:4326 with a `GEOID` column.
   Resolve the requested name with `pycensus.levels.resolve(level, "<country>")`; there are no fallback tables.
3. Do not declare how it relates to other levels: `geohierarchy.connections` measures containment and completeness from the polygons (and works on H3 cells and rasters without polygons).

## A new source (a downloader)

1. Create the folder in the right topic and region. `__init__.py` exposes `load(aoi, level=..., year=..., data_dir=...)` returning a GeoDataFrame with `GEOID`, geometry and the source's columns,
   named `<source>_<feature_name>`. Download once into the cache (`pycensus.cache`), never into the repository; keys come from `pycensus.api_keys`.
   A source that is one view of a larger provider table uses `pycensus.topic_view.make_view`.
2. `schema.json` of the folder: every column with `feature_name`, `original_name`, `definition`, `type`, `unit`, `measurement`
   (`count` / `estimate` / `model` / `derived`), `data_type` (`real` / `survey` / `accurate_model` / `model`; an accurate model also needs `accuracy_reason`),
   `native_levels`, resampling keys and `country_column`. A share names its universe in `relative_to`; a total that only serves as a denominator is named `<subject>_universe`.
3. Map the columns up: each column's `country_column` must be a column of the country group above (add it there with `global` = a global name or `null`).
   Add a global name to `census/global_schema.json` only when the concept recurs across countries; worldwide products keep their source in it (`worldpop_population`).
4. Check: `python tools/audit_standards.py` (no findings except the informational `no_equivalent`) and `pytest tests` (`test_layout`, `test_universe`, `test_resolve` read every schema).

## A worldwide census source

The same under `<domain>/<topic>/worldwide/<source>/`; its global names carry the source (`worldpop_population`, `gba_builtFloorArea`).

## Which column fills a plain name

When several sources fill one name, a cell takes only submunicipal sources if any has a value, then the most accurate class (real > survey > accurate model > model),
then the best resolution, then the given order. Every source keeps its own prefixed column. `pycensus.resolve.plan` lists the names of a scope and their candidate sources;
`pycensus.compose` builds the values.

## A cadaster (buildings) source

1. `land/cadaster/regions/<country>/<source>/` (or `land/cadaster/worldwide/<source>/`) with `schema.json` (source key, country,
   name, url, license, coverage, `api_key`, how each unified field is obtained, `use_map`) and `loader.py` with
   `load(aoi, cache_dir=None)` returning one row per building through `standardize(df, source, country)`.
2. Register it in `cadaster/__init__.py`: `SOURCES[<key>] = "regions.<country>.<source>"` and its place in
   `BY_COUNTRY[<ISO3>]` (most local first: a regional cadastre before the national one).

## A transport / mobility source

See [TRANSPORT_SOURCES.md](TRANSPORT_SOURCES.md): where it goes (`transport/mobility/regions/<country>/<subregion>/<source>`),
downloading and cache rules, what the docstring must say, the shared vocabulary of modes, distance bins and speeds, the source prefix
in column names and which source to show at which level.

## Before you open a pull request

* Tests in `tests/` that run without network (a small saved answer or a hand-made table); live downloads only in tests
  named `test_real_*`, marked `network`.
* The docs build: `mkdocs build --strict` (regenerate the API pages when you add modules).
* No keys, local paths or downloaded data in the commit.
