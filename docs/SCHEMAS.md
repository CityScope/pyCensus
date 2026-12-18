# Schemas: where each one lives and what it must contain

pyCensus has two kinds of data, each with one **global schema** (the shared vocabulary) and one **source schema** per data
source (how that source fills the vocabulary):

| Data | Global schema | Source schemas |
|---|---|---|
| Census (people, households, jobs, ...) | `src/pycensus/census/global_schema.json` | `census/countries/<country>/schema/<source>_schema.json`, `census/worldwide/schema/<source>_schema.json` |
| Cadaster (buildings) | `src/pycensus/cadaster/global_schema.json` | `cadaster/countries/<country>/<source>/schema.json`, `cadaster/worldwide/<source>/schema.json` |

General reference data that is not a schema lives in `src/pycensus/reference/`.

In code, never build these paths by hand: `pycensus.schema.schema_dir(country)` gives a census source folder's `schema/`
(`"worldwide"` for the worldwide sources), `pycensus.schema.schema_dirs()` all of them, and
`pycensus.canonical.GLOBAL_SCHEMA_PATH` the census global schema.

## 1. Census global schema: `census/global_schema.json`

A list with one entry per global column. Every source column that means the same thing is renamed to (or computed as)
this column, so the maps and studies work the same in every country. Worldwide sources (WorldPop, GBA) are covered too.

| Key | Required | Meaning |
|---|---|---|
| `feature_name` | yes | the global column name (camelCase, e.g. `medianHouseholdIncome`) |
| `category` | yes | topic: `population`, `housing`, `income`, `employment`, `education`, `transport`, `buildings`, `elections`, ... |
| `definition` | yes | what the column measures, in words |
| `type` | yes | `count` (a total), `mean`, `median` or `ratio` |
| `unit` | yes | unit (`""` for plain counts, `m2`, `EUR`, `%`, ...) |
| `resampling_up` | yes | how it aggregates to a coarser geometry: `sum`, `weighted_mean` or `recompute` |
| `count` | yes | `true` for a count of things that add up (population), `false` for the rest (median income); see [COLUMN_NAMES.md](COLUMN_NAMES.md) section 7 |
| `resampling_weight` | no | the weight column of the resampling, default `built_area` (built floor area); counts are divided among children by it, other columns are averaged with it |
| `resampling_down` | legacy | the previous spelling of the rule (it follows from `count` and `resampling_weight`) |
| `resampling_weight` | for means / medians | the column used as weight (e.g. `population`, `households`) |
| `relative_to` | for shares / rates | the denominator column (e.g. `households` for a share of households) |
| `constant_total` / `constant_density` | optional | whether the total / the density is preserved when resampling |

Add a global column only when a concept recurs across countries and is not already covered (see the agent guide).

## 2. Census source schema: `<source>_schema.json`

One file per source, in the `schema/` folder of its country (`census/countries/<country>/schema/`) or of the worldwide
sources (`census/worldwide/schema/`). The source's `schema.py` reads it and the loader uses it to know which raw codes to
fetch and how to name the columns.

Top level:

| Key | Required | Meaning |
|---|---|---|
| `country` | yes | the country folder name (`usa`, `spain`, ...) or `worldwide` |
| `source` | yes | the source key, also the column prefix (`acs5_population`) |
| `full_name` | yes | the source's own name |
| `years` | yes | years available |
| `levels` | yes | geometry levels the source can be read at (the country's own level names, see section 3) |
| `native_levels` | optional | levels the source publishes itself (others are resampled) |
| `description`, `url` / `source_url`, `resolution` | optional | where it comes from and how fine it is |
| `features` | yes | the list below |

Each entry of `features`:

| Key | Required | Meaning |
|---|---|---|
| `feature_name` | yes | the local name (kept as `<source>_<feature_name>`; never renamed away from the source's meaning) |
| `original_name` | yes | the source's own variable name |
| `codes` | yes | raw source codes summed to build the column |
| `definition` | yes | what it measures |
| `type`, `unit`, `resampling_up`, `resampling_down` | yes | as in the global schema |
| `category` | recommended | as in the global schema |
| `relative_to`, `resampling_weight` | for shares / means | as in the global schema |
| `country`, `source` | recommended | repeated from the top level |
| `native_levels` | yes | the levels (geometry layers) at which the source publishes this column, finest first (`["block", "blockgroup", "tract", "county", "state"]` for US population): the resolution label of a value is computed on the polygons of the finest of them that holds the place (`geohierarchy.resolution`) |
| `info` | yes | at most 60 characters on what the column measures (`tools/add_info.py`) |
| `partitions` | optional | ids of the partitions the feature belongs to: groups that together cover the people once, so that nobody is in two of them (`"us_race_hispanic_origin"`: the non-Hispanic races plus the Hispanic group). Only the groups of one partition may be added together (`pycensus.minority`) |
| `country_column` | for the schema tree | the name of this column in the schema of the group above (the part, or the country); see the schema tree below |
| `universe_note` | optional | the denominator of a share in words, when it is not a column of the source (`registered electors`) |

A column reaches the global vocabulary through the schema tree: source column -> `country_column` -> the country's `global` name (or `null`).

## 3. Geometry levels of a country: `geometry/census_units/regions/<country>/schema.json`

One file per country (and per part of a country, `spain/euskadi`). The global ladder is only a vocabulary: `nation, region, subregion, municipality, district, section, block`.

```json
{"country": "usa", "levels": {"state": {"global": "region", "info": "...", "geometry": "state"},
                              "county": {"global": ["subregion", "municipality"], "info": "...", "geometry": "county"}}}
```

| Key | Meaning |
|---|---|
| `levels` | the country's own level names, in the order coarse to fine; each has `global`, `info` and `geometry` |
| `global` | the global name(s) the level stands for: a string, a list (one polygon layer may be two rungs, `county` is subregion and municipality) or `null` (`place` has none). A global name belongs to at most one level of a country |
| `geometry` | the geometry downloader folder that returns it (`null` when no source exists yet) |
| part of a country | `levels` with `country_level` (the parent's level it is a refinement of) instead of `global`; its global names come from the parent |

Only `block` may be missing in a country; every other rung needs an equivalent when one exists (exceptions are listed in `tests/test_levels.py`).
`pycensus.levels` reads these files: `resolve(name, country)` (the country's own names win over global ones), `to_global`, `from_global`, `country_levels`.
How polygons of two levels are related (contained, complete, crossing) is **measured** by `geohierarchy.connections`, never declared here.

## 4. Cadaster global schema: `cadaster/global_schema.json`

Every cadaster source returns one row per building with these columns (unknown values stay null):

| Key | Meaning |
|---|---|
| `description`, `version` | what the schema is |
| `fields` | the unified columns, each with `name`, `type`, `definition` and, where it applies, `unit` and `values` (allowed categories): `building_id`, `source`, `country`, `footprint_m2`, `floors_above`, `floors_below`, `height_m`, `built_area_m2`, `built_area_method`, `use_class`, `use_original`, `dwellings`, `units`, `population_night`, `population_day`, `year_built` |
| `floor_height_m` | metres per floor used to turn a height into floors (3.0) |

## 5. Cadaster source schema: `schema.json`

In each source folder (`cadaster/countries/<country>/<source>/schema.json`, `cadaster/worldwide/<source>/schema.json`):

| Key | Meaning |
|---|---|
| `source` | the source key (`<iso2>_<name>`, e.g. `es_araba`; `gba` for the worldwide one) |
| `country` | ISO3 code (or `worldwide`) |
| `name`, `url`, `license`, `coverage` | what it is and where it comes from |
| `api_key` | `true` when downloading it needs a key |
| `fields` | for each unified field the source fills: how it is obtained from the source's own fields, in words (every name must be a field of the cadaster global schema; a test checks the worldwide ones) |
| `use_map` | the source's use codes to `use_class` |

Register a new source in `cadaster/__init__.py`: `SOURCES[<key>] = "countries.<country>.<source>"` (or `"worldwide.<source>"`)
and its place in `BY_COUNTRY[<ISO3>]`, best first.

## 6. Reference data: `reference/`

| File | What |
|---|---|
| `census/global_schema.json` | the global features (names and `info`; nothing below is listed), `originals` (twins that keep the source's own meaning), `latest_patterns` (period columns: which one is the latest) |
| `year_built_bands.json` | construction-year band edges of each source, turned into the `dwellings_built_*` shares |
| `categories.json` | the column categories |
| `currency_conversions.json` | `base_currency` and the `conversions` used for money columns |

`tools/generate_column_docs.py` rebuilds `GLOBAL_CENSUS_COLUMNS.md` from the census global schema and the equivalents.


## New layout and the schema tree (in progress)

Downloaders are moving from `census/` + `cadaster/` to `<domain>/<topic>/<worldwide|regions>/<region or country>/[<subregion>/]<downloader>/`
(domains: geometry, demography, society, economy, transport, land). Done so far: `society/elections` (10 downloaders) and `society/ethnocultural` (US Religion Census).
There are no old paths: the layout above is the only one.

* **Downloader `schema.json`**: its own columns with metadata; every column has `data_type` (`real` = a census, register or sensor: everything counted; `survey` = an estimate from a sample, with sampling error; `accurate_model` = a model you have good reason to count as accurate, written in its `accuracy_reason` (the MITMA mobile-phone study); `model` = every other model, imputed or inferred (WorldPop, built-surface population); a `derived` column takes the worst type of the columns it is derived from (real is the best, then survey, accurate_model, model the worst) (`derived_from` and, for a share, its `relative_to`; the whole source when not listed). **a column named `<x>_share` is a share computed by the package and always names its universe**: `relative_to` is the denominator column (`population`, `households`, `trips_total` ...) in the same schema and `derived_from` lists the numerator(s); a share a source provides directly keeps the source's name (`populationShare65plus`) and has neither; `tools/add_data_type.py` sets it from `measurement`) and `measurement` (`count` = actual count, `estimate` = survey estimate, `model` = modelled / raster, `derived` = computed from other columns) and `subtopic`.
* **Schema tree (names map up, one group at a time)**: a downloader column says `country_column`, its name in the group above it (a part such as `spain/euskadi`, then the country). A country's group `schema.json` is `{"level": "group", "columns": {name: {..., "global": <global name or null>}}}`.
  Nothing above lists what is below; the global schema has only names and `info`. The common names are English and exist only where they make sense (`national_left_block_share` is shared by every election downloader; `republican_share` stays in the USA). A `country_column` may be a pattern with `{year}`.
  Worldwide products keep their source in the global name (`worldpop_population`, `gba_builtFloorArea`); a plain global name is census-only.
* **Universes**: the denominator of a share is a count column named by `relative_to`; a pure table total is named `<subject>_universe` and is hidden on maps (`pycensus.universe`).
* `pycensus.naming`: `to_country(downloader)` / `to_global(downloader)` give `{source column: name}`, `validate(topic_dir)` checks the tree, `source_schema(country, source)` finds a source's schema file.
* `pycensus.resolve.plan(downloaders, scope)` lists, for the scope `source` / `country` / `global`, the one column of each name and the source columns that can fill it; `pycensus.compose` picks the value of each cell (submunicipal first, then real > survey > accurate model > model, then best resolution).
