# Column names: mapping, duplicate sources and comparison levels

Every number in pycensus has one **original name** (as the source writes it) and, when it is comparable with other data, a **common name**.
This page says exactly how they relate, what happens when two sources measure the same thing, and which name you get at which
level of comparison. The interactive figure [Common names and mapped columns](FIGURES.md) shows it for every column: click a common name to see the
source columns behind it and, under *Which one is used*, the rule for each country.

## 0. The name grammar

A column of the package is named

```
<source>_<column>[_<suffix>]          ine_households        ine_households_share        acs5_median_income        worldpop_population_per_km2_buffer_3km
```

* **Prefix = the source** (`ine_`, `acs5_`, `eustat_`, `worldpop_`, `gba_`, `mitma_`, `emef_`). One prefix per source package; it says who published the number. In a source's own
  `schema.json` the column is written without the prefix (`households`), the loader adds it (`ine_households`).
* **Column** = what is measured, in the source's own words or the common name (`households`, `population`, `median_km`).
* **Suffix = the package made the column relative to something.** A suffix is added only when the package computed the column from another one, and then the column always names
  **what it is relative to** (`relative_to`, the universe) and **what it was computed from** (`derived_from`):

| Suffix | Meaning | `relative_to` (universe) | Example |
|---|---|---|---|
| `_share` | numerator / universe, 0-1 | the total it is a part of (`population`, `households`, `trips_total`) | `ine_households_share` |
| `_per_km2` | numerator per km2 (what older names call `_density`) | the area, in km2 | `acs5_population_per_km2` |
| `_per_builtm2` | numerator per m2 of built floor area | the built area of the unit (from a cadaster, else Global Building Atlas) | `ine_population_per_builtm2` |
| `_rate` | numerator / the base of the rate (people, years ...) | the base | `elec_turnout_rate` |
| `_per_capita` | numerator per person (never `_per_person`) | the population of the unit | `income_per_capita_mean`, `cars_per_capita`, `trips_per_capita` |
| `_per_<unit>` | numerator per other unit | that unit (`m2`, `building`, `room`) | `listing_price_per_m2` |

`_per_km2_buffer_<radius>` is the buffer form: the column summed over the cells within the radius, per km2 of those cells (`population_per_km2_buffer_3km`, `gba_population_per_km2_buffer_500m`); any count column can have buffers, and the radius is `500m`, `1km`, `2km`, `3km`, `4km` or `5km`. `_per_km2` is **per square kilometre, always**: the suffix is the unit. The name `_density` is the older spelling of the same thing (`population_density`, `population_per_km2_buffer_3km`);
it is being replaced by `_per_km2` and the buffer columns by `_per_km2_buffer_<radius>`; the pipeline writes the new names next to the old ones until every consumer (maps, fits) has moved, and `tools/audit_standards.py` lists the old names.

* A value a **source provides directly keeps the source's own name with no suffix and no universe**, even when it is a share: `populationShare65plus`, `ageMedian`, `sexRatio`.
* **Aggregate suffixes** (`_total`, `_mean`, `_median`, `_min`, `_max`) say the package summarised a column over a group (buildings in a cell, cells in a unit). They are not
  "relative to": they need `derived_from` (the column summarised) and no universe.
* The data type of a suffixed column is the **worst** of the columns it is derived from, universe included (`real` best, then `survey`, `model` worst), see [SCHEMAS.md](SCHEMAS.md).

## 1. The four kinds of names

| Kind | Example | Where it is defined | Rule |
|---|---|---|---|
| **Original** (source) name | `V03G_R1`, `viajes_km`, `B01001_001E` | the source's own file; kept in the source `schema.json` as `original_name` | never changed; always kept next to a renamed column |
| **Source column** | `emef_median_km`, `mitma_median_km`, `worldpop_residents` | source schema; `<source>_<name>[_<suffix>]` (section 0) | the source is a **prefix**, the suffix says the package made it relative to something |
| **Common name** | `median_km`, `transit_share`, `population` | a `schema.json` of a group folder (topic, region, country), `children` maps it down | the same name means the same quantity in every source mapped to it |
| **Global census name** | `population`, `medianHouseholdIncome` | `census/global_schema.json` | used to compare places in different countries (the *world* tier) |

The mapping goes **down the folder tree**. A group `schema.json` lists each common name with `children: {<folder>: <name there>}`; the folder below is
either another group (the same step again) or a source (the name is then a column of that source, `{year}` patterns match every year). Folders:
`<domain>/<topic>/{worldwide|regions}/<country>/[<subregion>]/<source>` (see [SCHEMAS.md](SCHEMAS.md), [TRANSPORT_SOURCES.md](TRANSPORT_SOURCES.md)).
A column that no common name groups with a column of another source has **no equivalent**: it is listed as such in the figure and is never compared.

## 2. Two sources measuring the same thing

The same quantity can come from a worldwide source (WorldPop), a national one (a census, MITMA, INE) and a local one (a city survey, EMEF, EDM2018). Each source keeps its own
prefixed column in every table (`ine_transit_share`, `edm2018_transit_share`). A column **without a prefix** (`transit_share`, the common name) is built from them **per polygon and
for the resolution of the layer**, by three priorities in this order:

1. a source whose polygon has the **target resolution or better** (every native polygon has a label, `geohierarchy.resolution`; the layer has a target: the label of its own polygons,
   or `high` for H3 res 9 and finer and for census sections);
2. the **fewest sources**: a source that meets the target everywhere is used alone; a finer one is added only where the target needs it;
3. the **best quality**: a count (`data_type` `real`) before a survey (`survey`) before a model (`model`), from the schema of each source.

Where no source reaches the target the finest one available is used. Next to the common column the pipeline writes `<column>_source` (which source) and `<column>_resolution` (the
label), so a study can keep only the rows whose value is of high resolution (the level-of-service fits use only those). `pycensus.compose.common_column` (cells) and
`common_column_polygons` (a polygon layer) build it; the choice itself is `geohierarchy.resolution.coalesce`.

Worked example, transit share in Spain:

* A municipal layer of Spain (target = the label of the municipalities): `transit_share` is the INE source in every municipality, because it meets the target; no survey is mixed in.
* A layer of H3 res 9 cells or census sections (target `high`): `transit_share` is the Madrid EDM2018 survey in the zones it covers, the Barcelona survey in its districts, the INE
  municipal figure everywhere else (no source is better there, so the finest available is used), and `transit_share_resolution` says which cells have survey detail.
* A country with only one source: that source, whatever its resolution; the label says what it is.

Which column is shown on a map depends on its tier (`col_select.py`): *world* = the global names (section 1, mapped from each country's common names), *country* = the common names of
the country, *local* = the prefixed columns of the sources that cover the place. Between two selected places (the *Compare with* control) the common name of the topic is compared:
the same region uses every source both places have; places of different regions use the shared national source under the plain name (`pycensus.transport.mobility.regions.spain.speeds.with_source`,
`pick_resolution`, `compare_places`).

## 3. How to add a column so that it maps correctly

1. Keep the original name in the source schema (`original_name`).
2. Name the column `<source>_<name>` where `<name>` is the common name when one exists (look in the topic `schema.json` and in `global_schema.json` first).
3. Add `children` entries from the group above (`"<source folder>": "<name>"`), at every level between the topic and the source.
4. Run `python tools/build_schema_figures.py` and look at the new column in *Common names and mapped columns*: it must appear under its common name
   with the rule *Which one is used* correct for each country. If it appears under *No equivalent*, the `children` chain is broken.
5. Do not add a new global name for a quantity that exists only in one country.

## 4. Labels and languages

Names are identifiers. What a map or a table shows is a **label**, translated with `pycensus.i18n` (English, Spanish, Catalan, Basque; a missing
translation falls back along ca/eu/gl, es, en): `i18n.label("share_transit", "es")`, `i18n.t("modes.walk", "ca")`, `i18n.both("level_of_service", ("es", "en"))`
for a bilingual map. A prefixed column is labelled by its common name plus the source (`Velocidad mediana (km/h) (MITMA)`). Translations live in
`src/pycensus/i18n/data/<lang>.json`; `i18n.missing("ca")` lists what a language still lacks.

## 5. Supranational sources (WorldPop, Eurostat, GHSL ...)

Sources have a **scope**, from narrow to wide: *local* (a city or region) < *national* < *continental* (Eurostat, the European census grid) < *worldwide* (WorldPop,
Global Building Atlas). The value of a place always comes from the **narrowest source that has it** (local, then national, then continental, then worldwide);
the wider ones fill the gaps and never replace a more local source. **The national (or regional) source has no source in its name; the supranational source keeps it.** Census population at national level is `population`;
WorldPop is `worldpop_population` and Eurostat `eurostat_population`, each next to it. So you can compare places with the census population or with the WorldPop
population, whichever column you choose:

| Situation | What is used |
|---|---|
| A Spanish district with a city survey | the survey (local) |
| A Spanish region without any survey | MITMA / INE (national) |
| A Portuguese or Greek municipality with no national table in pycensus | Eurostat (continental) |
| A place in a country with nothing in pycensus | WorldPop / GBA (worldwide) |

Two consequences you must keep in mind when comparing places:

* **Comparing places of different countries** needs the same definition on both sides. National sources use different definitions, so the comparison shows which
  source each place used (the figure and the column labels carry the source), and a supranational source is the choice when the definition itself must be identical
  (population density from WorldPop for every city of the world map).
* A supranational source is also the natural **cross-check** of the national one (WorldPop total against the census total; the rescale factor is saved).

In code, `pick_resolution` returns the plain name (narrowest source, no source in the name) **and** every supranational column under its prefixed name; the order is the order of the `above=` argument of `speeds.pick_resolution` (narrowest first, for example `("eurostat", "worldpop")`); in the figure,
worldwide and continental sources are listed in the rule of every country that has no national source of its own.

## 6. Derived columns (buffers, densities, shares) keep the source of their input

A derived column is computed from one population (or jobs, area ...) column, so it inherits that column's source. The **operation goes in the name after the common
name**, the **source stays in front only when it is not the default** for the comparison level:

| Column | Computed from | Name (older name, still written) |
|---|---|---|
| People per km2 within 3 km of each cell | the best census population (default) | `population_per_km2_buffer_3km` (`population_per_km2_buffer_3km`) |
| The same | WorldPop population | `worldpop_population_per_km2_buffer_3km` (`worldpop_population_per_km2_buffer_3km`) |
| The same | Global Building Atlas population estimate | `gba_population_per_km2_buffer_3km` (`gba_population_per_km2_buffer_3km`) |
| People per km2 within 500 m, 1, 2, 4, 5 km | the same three populations | `<population>_per_km2_buffer_500m`, `_1km`, `_2km`, `_4km`, `_5km` |
| Another count, e.g. jobs, within 2 km | that column | `jobs_per_km2_buffer_2km` |
| Share of transit trips | one survey | `<survey>_transit_share` (plain `transit_share` only when that survey is the country's default) |

**The three population buffers exist by default for every place** (the census one wherever there is a census, WorldPop and the GBA estimate wherever those exist). Other count columns get buffers on request with the same pattern (`transitlos.neighbourhood.buffer_column(column, radius_m)`).

The same rules as for any other column then apply: at national level the plain name is the national source and the supranational variants stay as prefixed
columns; below it every source is shown prefixed; between two places a source both have is used on both sides. The radius is part of the name (`3km`, `500m`) and the
unit is people per km2. **A study that classifies cells by buffer density (the five urban classes of `transitlos.goals`) must use one source for every place it
compares**: the default `pop_density_{3,4,5}km`, or the `worldpop_` variant for all places when the places come from countries with different census definitions.

**Which population feeds the default `pop_density_*`:** the **best census population source available for the place**: the one with the highest *resolution class* (`high`, then `normal`, then `low`; see
[AGENT_GUIDE_NEW_CITY_OR_COUNTRY.md](AGENT_GUIDE_NEW_CITY_OR_COUNTRY.md), section 1b) and, within a class, the finest unit (blocks or manzanas before sections before municipalities), resampled to the map's cells
(blocks to cells by built area; the rest resampled normally) and rescaled to the census total with one saved factor. Only when a place has no census population at all does WorldPop
(or GBA) take the plain name; the census-based and the WorldPop-based columns are then both present, the second one prefixed.

## 7. Resampling (the procedure that is always applied)

Every column is moved between geometries (census units, buildings, H3 cells, coarser units) with **one procedure**, decided by two things stored on the column in its schema:

* **`count`**: `true` if the column is a count of things that add up (population, households, jobs, votes, buildings), `false` for everything else (median income, a mean, an index,
  a rate or share that a source provides). Median income is not a count; population is.
* **`resampling_weight`**: the column the resampling is weighted by. Two weights work for any column and are the defaults, chosen **by the topic of the column**:
  * **`built_area`** (built floor area, m2): for what lives in buildings: people, households, jobs, votes, income, education, health, vehicles, trips of residents, housing. Default of every
    topic below except the ones in the next line.
  * **`area`** (the area of the geometry, km2): for columns that make no sense to assign to buildings: terrain, geology, hydrography, land cover, and geometry-only layers. It also works **everywhere
    and always** (it needs no cadaster and no GBA), so it is the **fallback** wherever built area is missing for the study area or a unit.
  A column may name another weight column (votes weighted by `total_votes`, a mean weighted by `population`). Default by topic: `demography/*`, `society/*`, `economy/*`, `transport/*`,
  `land/housing`, `land/cadaster` -> `built_area`; `land/geology`, `land/hydrography`, `land/terrain`, `geometry/*` -> `area`. `tools/add_data_type.py` writes the default into every
  schema column that does not name a weight.

**Counts**

* **Going to a finer geometry** (a unit to its buildings or cells): divide the value among the children **in proportion to their weight**: value x (child weight / sum of the children's
  weights). For the default weight this is `<column>_per_builtm2` of the unit times the built area of the child. The children add up to the unit's value: the total never changes.
* **Going to a coarser geometry**: sum the values. When every fine geometry lies inside one coarse geometry that is all. A fine geometry that straddles **two or more** coarse ones is
  first split between them by the same weight, then summed.

**Everything that is not a count** (median income, means, indexes, a share provided by a source)

* The destination takes the **mean of the values of its sources weighted by the weight column**: coming from a finer geometry (several children for one parent) it is the weighted mean of
  the children; when a destination overlaps several sources it is the weighted mean of those.
* Going to a finer geometry with one parent, the child **inherits the parent's value**.

**Derived columns** (`_share`, `_per_km2`, `_per_builtm2`, `_rate`, `_per_<unit>`): **never resampled.** The columns they derive from (the numerators in `derived_from` and the universe in `relative_to`)
are resampled by the rules above and the derived column is **recomputed** from the resampled values at the new resolution.

**Order**: layers like buildings and H3 cells have no census columns of their own. The **weight columns are resampled first**, so the weights already exist in the destination layer; then the other
columns are resampled with them; then the derived columns are recomputed.

**Built floor area, the default weight**, comes from

1. a **cadaster** when the whole study area has it at building level with the **footprint** and the **number of floors or the height**: floors = `max(round(height / 3), 1)` when only the height is
   given (`pycensus.land.floors.floors_from_height`), built floor area = footprint x floors;
2. else the **Global Building Atlas** (footprint and height of every building, the same floors rule).

A unit with no built area is split by `area` and flagged.

**Which coarse unit a fine unit goes to** (`geohierarchy.assignment.choose_method`, decided automatically): nested levels (US block, block group, tract, county) use the **centroid**. Every other pair, **H3 cell layers and building layers included** (given as polygons, H3 cell ids or an H3 resolution), is decided by the **areas of the two layers** first (median, maximum and minimum area): if the largest fine unit is up to 2 % of the smallest coarse unit the centroid is enough, if the typical fine unit is half the typical coarse unit or more the **exact intersection** is needed (tract to place); H3 res 10 cells (about 15,000 m2) or building footprints against census units of about a km2 therefore come out as centroid, H3 res 8 cells against the same units as intersection; in between, the share of weight a centroid would put in the wrong unit is computed (up to 2 % the centroid, above it the intersection). With the intersection a fine unit is split between the coarse units it touches in proportion to its weight inside each. The result is rescaled to the census total with one saved factor (the rule of the maps).

`resampling_up` / `resampling_down` in the older schemas (`sum`, `weighted_mean`, `weighted_divide`, `relative`, `divide_area_weighted`, `recompute` ...) are the previous way of saying this and follow from
`count` and `resampling_weight`; `tools/audit_standards.py` (checks `count_flag`, `resampling_rule`) lists the columns that disagree. Population buffers (`population_<r>km_per_km2`) are computed on
the H3 grid after this resampling (section 6).


### Where the procedure lives in code

`pycensus.resample` reads the schemas: `is_count(column)` (the `count` flag), `weight_of(column)` (`built_area` or `area`), `is_derived(column)` and `recompute_derived(df)` (numerator / universe of every derived column). The study pipelines call it instead of guessing from the column name; `geohierarchy.assignment.choose_method` decides centroid or intersection per census level (logged as `[pipeline] assignment <level>: ...`). Buffer densities are written only as `<population column>_per_km2_buffer_<radius>`.
