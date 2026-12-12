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
| `levels` | yes | geometry levels the source can be read at (names from `levels.json`) |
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
| `global_feature` | optional | the global column it means, when the name differs (the global schema lists the topic and common name in its `children`) |

A local column reaches the global vocabulary in one of three ways: its `feature_name` already is a global name; it is listed
in the `children` of the global schema (`census/global_schema.json`: the topic and the common name the global feature has there, which the topic schemas map down to the source); or `derived_columns.py` computes the
global column from it.

## 3. Geometry levels of a census country: `levels.json`

In each country's `schema/` folder (and `census/worldwide/schema/`):

| Key | Meaning |
|---|---|
| `country`, `country_name`, `description` | identification |
| `native_levels` | one entry per level the country publishes: `level`, `description`, `source`, `geoid_pattern`, `is_standard`, `resample_from`, `resample_to`, `resample_intersections` |
| `levels` | the level names in order, coarse to fine |
| `global_to_country_mapping` | every global level (`reference/global_levels.json`: nation, state, province, municipality, tract, blockgroup, block) to this country's level; all seven are required (a test checks it) |
| `country_to_global_mapping` | the reverse |
| `fallback_resolution` | the level used when a requested one does not exist |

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
| `global_levels.json` | the seven global geometry levels and the resampling rules between them |
| `census/global_schema.json` | besides the global features: `children` (topic and common name: the mapping from the countries to the world), `originals` (twins that keep the source's own meaning), `latest_patterns` (period columns: which one is the latest) |
| `year_built_bands.json` | construction-year band edges of each source, turned into the `dwellings_built_*` shares |
| `categories.json` | the column categories |
| `currency_conversions.json` | `base_currency` and the `conversions` used for money columns |

`tools/generate_column_docs.py` rebuilds `GLOBAL_CENSUS_COLUMNS.md` from the census global schema and the equivalents.


## New layout and the schema tree (in progress)

Downloaders are moving from `census/` + `cadaster/` to `<domain>/<topic>/<worldwide|regions>/<region or country>/[<subregion>/]<downloader>/`
(domains: geometry, demography, society, economy, transport, land). Done so far: `society/elections` (10 downloaders) and `society/ethnocultural` (US Religion Census).
The old import paths and schema file paths keep working (`pycensus._legacy`); new code should use the new ones.

* **Downloader `schema.json`**: its own columns with metadata; every column has `data_type` (`real` = a census, register or sensor: everything counted; `survey` = an estimate from a sample, with sampling error; `model` = modelled, imputed or inferred: WorldPop, built-surface population, mobile-phone mobility; a `derived` column takes the worst type of the columns it is derived from (real is the best, model the worst) (`derived_from` and, for a share, its `relative_to`; the whole source when not listed). **a column named `<x>_share` is a share computed by the package and always names its universe**: `relative_to` is the denominator column (`population`, `households`, `trips_total` ...) in the same schema and `derived_from` lists the numerator(s); a share a source provides directly keeps the source's name (`populationShare65plus`) and has neither; `tools/add_data_type.py` sets it from `measurement`) and `measurement` (`count` = actual count, `estimate` = survey estimate, `model` = modelled / raster, `derived` = computed from other columns) and `subtopic`.
* **Group `schema.json`** (every folder above a downloader, `"level": "group"`): `{"columns": {common_name: {..., "children": {child_folder: child_column}}}}`. The common names are English and exist only where they make sense
  (`national_left_block_share` is shared by every election downloader; `republican_share` stays in the USA). A child column may be a pattern with `{year}`.
* `pycensus.naming`: `to_common(downloader)` gives `{source column: common name}`, `validate(topic_dir)` checks the tree, `schema_file` / `legacy_file` find a file by its old name.

## Source clients and topic views

`pycensus/clients/<source>/` (one folder per source: `us_census`, `ine`, `eustat`, `statcan` ...) holds the shared source code (ACS, DHC, INE, INEGI, ...): their downloaders, API code, constants and full source schemas. Each source is
published again, one folder per topic, as a **view** (`<domain>/<topic>/regions/<country>/<source>/`): a `schema.json` with only that topic's columns (each with
`measurement` and `subtopic`) and a `load` that asks the client for those columns only.

* The client keeps one cache per region and adds only the columns it lacks, so two topics of one source never download a column twice.
* `pycensus.topic_view.load_topics([view_a, view_b], aoi, level=...)` makes one request for the union of the views.
* `view.load(..., year=[2019, 2023])` loads several years and adds a `year` column.
* `tools/split_sources_by_topic.py` regenerates all views and extends the group schemas (rules in `tools/topic_rules.py`); run the `build_<domain>_schemas.py`
  tools first.

## Ethnocultural minority preset

The column ``ethnoculturalMinority`` (a count of people; ``ethnoculturalMinority_share`` follows) holds the people of the most important ethnocultural minorities of a country or
region, by the criterion that matters most to its society: the non-Jewish population in Israel, non-white people in the US, foreign-born people from countries that
are not rich in Europe (the British in Spain are not a minority in that sense), or people who do not speak the native language well where that is what divides. It is a preset,
never guessed from the data: the country schema `society/ethnocultural/regions/<country>/schema.json` (or a region folder below it) holds an `ethnoculturalMinority` entry with the
`criterion`, why it was chosen (`why`), the groups, and an `approximation` note where the census cannot cut exactly that way. `components` are summed, `majority` is subtracted from
the `universe`; all must belong to the preset's `partition`, which `pycensus.ethnocultural.validate` checks (black plus Hispanic of overlapping tables, or black plus Muslim, is
refused: only mutually exclusive groups are added). `add_ethnocultural_minority(df, country)` and `add_derived_columns(df, country=...)` write the column; a source that provides it
itself (Chile, Mexico and Taiwan: indigenous people; Toronto: visible minorities) is never overwritten.
