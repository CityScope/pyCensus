# Schemas: where each one lives and what it must contain

pyCensus has one **global schema** (the shared vocabulary) and one **source schema** per data
source (how that source fills the vocabulary). Building schemas: [pygeofeatures](https://cityscope.github.io/pyGeoFeatures/).

| Data | Global schema | Source schemas |
|---|---|---|
| Census (people, households, workplaces, ...) | `src/pycensus/census/global_schema.json` | `<domain>/<topic>/{worldwide,regions/<country>}/[<part>/]<source>/schema.json`, `clients/<family>/schema/<source>_schema.json` |

General reference data that is not a schema lives in `src/pycensus/reference/`.

In code, never build these paths by hand: `pycensus.naming.source_schema(country, source)`, `client_schema(country, source)` and
`all_schema_files()` find source schemas, and `pycensus.canonical.GLOBAL_SCHEMA_PATH` the census global schema.

## Typed fields

Every column of every schema (global, group, source) states:

| Key | Values |
|---|---|
| `scope` | `global` (the column is or maps to a shared name), `country`, `region` (part of a country or group of countries) |
| `dtype` | `int`, `float`, `str`, `bool` |
| `kind` | `count`, `numeric`, `share`, `ratio`, `categorical`, `text` |
| `range` | `[min, max]`, `null` = open; count `[0, null]`, share `[0, 1]` or `[0, 100]` as the loader returns it; missing when the scale is not established |
| `categories` | `{value: English label}` of a categorical column |
| `relative_to` | universe: the denominator column of a share |
| `resampling_weight` | weight column of the resampling |

`tools/fill_schema_types.py` derives the first five from `type`, `unit`, `count` and the name (rules and exceptions: `pycensus.schema_types`);
every schema generator ends with it. Run it after editing a schema; `--check` only reports. Columns without a `range` are listed in
`tools/schema_unclear.local.md`: add a `unit` or an exception once the loader shows the scale.

`pycensus.validate.check(table, schema)` returns one row per problem (`column`, `rule`, `rows`, `example`): wrong dtype, negative or
non-integer count, value outside range, unknown category. Pass `whole_counts=False` for tables apportioned to other areas or cells.

`pycensus.resample.aggregate(table, by)` combines units by `kind`: counts summed; shares recomputed from count and universe, else
weighted mean; numeric and ratio weighted mean; categorical: majority class and `<column>_<class>_share`.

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
| `count` | yes | `true` for a count of things that add up (population), `false` for the rest (median income); see [COLUMN_NAMES.md](COLUMN_NAMES.md) section 7 |
| `resampling_weight` | no | the weight column of the resampling, default `built_area` (built floor area); counts are divided among children by it, other columns are averaged with it |
| `resampling_up`, `resampling_down` | legacy | the previous spelling of the rule; nothing reads them to resample (it follows from `count`, `resampling_weight` and `derived_from`) |
| `relative_to` | for shares / rates | the denominator column (e.g. `households` for a share of households) |
| `constant_total` / `constant_density` | optional | whether the total / the density is preserved when resampling |

Add a global column only when a concept recurs across countries and is not already covered (see the agent guide).

## 2. Census source schema: `<source>_schema.json`

One file per source: the downloader folder's `schema.json` and, for a provider engine, `clients/<family>/schema/<source>_schema.json`. The source's `schema.py` reads it and the loader uses it to know which raw codes to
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
| `type`, `unit`, `count` | yes | as in the global schema |
| `category` | recommended | as in the global schema |
| `relative_to`, `resampling_weight` | for shares / means | as in the global schema |
| `country`, `source` | recommended | repeated from the top level |
| `native_levels` | yes | (their [class](theory/resolution.md) says how fine they are) the levels (geometry layers) at which the source publishes this column, finest first (`["block", "blockgroup", "tract", "county", "state"]` for US population): the resolution label of a value is computed on the polygons of the finest of them that holds the place (`geohierarchy.resolution`) |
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

## 4. Reference data: `reference/`

| File | What |
|---|---|
| `census/global_schema.json` | the global features (names and `info`; nothing below is listed), `originals` (twins that keep the source's own meaning), `latest_patterns` (period columns: which one is the latest) |
| `year_built_bands.json` | construction-year band edges of each source, turned into the `dwellings_built_*` shares |
| `categories.json` | the column categories |
| `currency_conversions.json` | `base_currency` and the `conversions` used for money columns |

`tools/generate_column_docs.py` rebuilds `GLOBAL_CENSUS_COLUMNS.md` from the census global schema and the equivalents.


## Layout and schema tree

Downloaders are in `<domain>/<topic>/<worldwide|regions>/<region or country>/[<subregion>/]<downloader>/`
(domains: geometry, demography, society, economy, transport, land).

* **Downloader `schema.json`**: its own columns with metadata; every column has `data_type` (`real` = a census, register or sensor: everything counted; `survey` = an estimate from a sample, with sampling error; `accurate_model` = a model you have good reason to count as accurate, written in its `accuracy_reason` (the MITMA mobile-phone study); `model` = every other model, imputed or inferred (WorldPop, built-surface population); a `derived` column takes the worst type of the columns it is derived from (real is the best, then survey, accurate_model, model the worst) (`derived_from` and, for a share, its `relative_to`; the whole source when not listed). **a column named `<x>_share` is a share computed by the package and always names its universe**: `relative_to` is the denominator column (`population`, `households`, `trips_total` ...) in the same schema and `derived_from` lists the numerator(s); a share a source provides directly keeps the source's name (`populationShare65plus`) and has neither; `tools/add_data_type.py` sets it from `measurement`) and `measurement` (`count` = actual count, `estimate` = survey estimate, `model` = modelled / raster, `derived` = computed from other columns) and `subtopic`.
* **Schema tree (names map up, one group at a time)**: a downloader column says `country_column`, its name in the group above it (a part such as `spain/euskadi`, then the country). A country's group `schema.json` is `{"level": "group", "columns": {name: {..., "global": <global name or null>}}}`.
  Nothing above lists what is below; the global schema has only names and `info`. The common names are English and exist only where they make sense (`national_left_block_share` is shared by every election downloader; `republican_share` stays in the USA). A `country_column` may be a pattern with `{year}`.
  Worldwide products keep their source in the global name (`worldpop_population`, `gba_builtFloorArea`); a plain global name is census-only.
* **Universes**: the denominator of a share is a count column named by `relative_to`; a pure table total is named `<subject>_universe` and is hidden on maps (`pycensus.universe`).
* `pycensus.naming`: `to_country(downloader)` / `to_global(downloader)` give `{source column: name}`, `validate(topic_dir)` checks the tree, `source_schema(country, source)` finds a source's schema file.
* `pycensus.resolve.plan(downloaders, scope)` lists, for the scope `source` / `country` / `global`, the one column of each name and the source columns that can fill it; `pycensus.compose` picks the value of each cell (submunicipal first, then real > survey > accurate model > model, then best resolution).
