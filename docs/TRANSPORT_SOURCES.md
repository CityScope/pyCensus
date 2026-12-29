# Transport and mobility sources: how to write a downloader

Everything under `src/pycensus/transport/` (mobility surveys, MITMA flows, transit costs, fuel prices, vehicles). Read
[CONTRIBUTING.md](https://github.com/CityScope/pyCensus/blob/main/CONTRIBUTING.md) and [SCHEMAS.md](SCHEMAS.md) first: the rules there (cache, keys, no
fabricated values, schema per source) apply here too. This page adds what is specific to trips, modes, distances and speeds.

## 1. Where a source goes

```
src/pycensus/transport/<topic>/                       mobility, transitcosts, vehicles, fuel_prices
  <topic>/worldwide/<source>/                         one source for the whole world
  <topic>/regions/<country>/<source>/                 one source of a country (national: MITMA, state_bus, ecepov)
  <topic>/regions/<country>/<subregion>/<source>/     a city or region: spain/madrid/edm2018, spain/barcelona/emef, spain/euskadi/donostia_pmus
  schema.json at every level                          `country_column` / `global` map the source columns up to the common names
```

* A survey of one city goes under that city (`spain/madrid/edm2018`), not at the country level; a national source under the
  country (`spain/mitma`). One folder per source, one `__init__.py` with the public functions, a docstring (see 3).
* Each level has an `__init__.py` whose docstring is its name (`"""Madrid."""`).
* A source that returns census-like columns registers a schema (`schema.py` + `schema.json`, `register_source_accessor`);
  a source that returns a table of its own (speeds per mode and distance bin) documents the table in the docstring.

## 2. Downloading

* Use `pycensus.clients.ine._http.download(url, dest)` (streams, browser-like headers, skips an existing file). Some
  ministry servers (`transportes.gob.es`) answer 404 to anything that is not a browser: they need a real `User-Agent`, an
  `Accept-Language` and a `Referer`; `www.omc.cat` and `www.arcgis.com` need only a browser `User-Agent`. Look at the
  response, not at the status: a 200 can be an HTML error page (check the first bytes / the column names).
* Pause at least 0.5 s between calls (`pycensus.clients.ine._http` / `transitcosts._http.fetch` do it), retry with a longer
  pause, and cache. Never loop a download over hundreds of files without asking: the MITMA daily files are 12-140 MB each,
  take a few typical days.
* Cache in `pycensus.cache.default_cache_dir()` under `<country>/<source>/` (`spain/barcelona_emef/`), never in the repository.
  Download only what the request needs (one year, one day, the zones file once).
* File URLs that change every release (the OMC has a folder id per upload) go in a dict keyed by year (`FILES`), with the
  years whose column names were checked listed in `VERIFIED_YEARS`. Find the links by reading the landing page, not by guessing.
* Open data first. If a file needs a key or a sign-up, follow *API keys* of [AGENT_GUIDE_NEW_CITY_OR_COUNTRY.md](AGENT_GUIDE_NEW_CITY_OR_COUNTRY.md)
  (`resolve_api_key`, one key file `~/.config/ptlos/api_keys.json`); say so in the docstring.
* A figure published only in a PDF or a web page: `pycensus.published_shares.fetch` (URL + pattern that must appear in the
  document); an official table in a PDF: `pdfplumber`, joining wrapped lines (see `state_bus.parse`). Never type numbers by hand.

## 3. What the module docstring must say (this is the documentation)

1. The source: organisation, name, the landing page URL, the file URLs or the pattern, the licence, the date you read it.
2. Whether it needs a key, a user agent or a referer.
3. The unit of the data: what a row is (trip, stage, segment, concession-quarter), the weights (`PESAIX`, `legs`, none),
   the geography (zones, how to join them to census units), the years, the distance and time definitions.
4. Each column used with its original name and meaning; code lists copied from the dictionary (modes, bins).
5. **What it does not contain** (no walking mode, no durations, no counts for rail, only comarca). The next reader should not
   have to rediscover it. Put the longer research history in `README.local.md` of the country (not in the public docs).

## 4. Modes, distances, speeds (the shared vocabulary)

* Modes (`spain/speeds.py` and the Madrid / Barcelona groupings): `walk, bicycle, motorcycle, car, taxi, bus, metro, tram, rail,
  van_truck, other`; `transit` = `bus + metro + tram + rail`. MITMA adds `road` (car and bus together), `conventional_rail`,
  `high_speed_rail`, `air`, `maritime`, `undetermined`. Map a source's own codes to these in a dict at the top of the module
  and keep the original code in the docstring.
* Distance bins: `0-0.5, 0.5-2, 2-5, 5-10, 10-50, >50` km (`speeds.LABELS`, the MITMA bins). A survey with continuous
  distance is binned with `speeds.distance_bin`; one with only bins uses the middle of the bin and says so.
* Duration in **hours**. Speed = distance over duration of each row, **median** weighted by the trip weight
  (`speeds.summarise`, `weighted_median`). Door to door speed, not vehicle speed. Durations that are rounded (MITMA rounds
  short trips) are left out with `min_hours`; a bin where most durations are below the limit gets no speed.
* Output table of `speed_by_mode_distance`: `mode, bin, rows, trips, mean_km, median_km, median_hours, median_kmh`.
  A source without counts (MITMA rail) reports `segments` and leaves `trips` empty instead of inventing a count.
* Mode shares: `share_<mode>` columns of the trips of the residents of a zone, plus `share_transit`, and the weighted number of trips.

## 5. Column names, duplicated sources and levels

* A column of a source is **prefixed with the source**: `mitma_median_km`, `emef_median_km`, `edm2018_median_kmh`, like
  `worldpop_residents`. `speeds.with_source(df, "mitma")` does it; `speeds.SOURCES` lists the prefixes.
* The same quantity can come from a national and a local source. **Below the national level (metro area, municipality, section)
  show every source under its own prefixed name. At the national level, in this order: the national source under the plain name; a combination of
  local sources when they cover at least two regions (a quantity of one region only is not shown above the regional level); a source above the country**
  (`speeds.pick_resolution(columns, level)`). Full rule and the table by comparison level: [COLUMN_NAMES.md](COLUMN_NAMES.md).
* Keep the original column name of the source next to a renamed one (global names are in `census/global_schema.json`; a new
  concept that recurs across countries is added there).
* Resolution: say which unit the numbers are valid for (MITMA mode data: trips over 5 km; EMEF: comarca / metro zone; EDM2018: 1,259 zones
  with ~40 households each, so aggregate to 208 zones or municipalities).

## 6. Tests

* No network in the default tests: a small hand-made table or text (`tests/test_spain_speeds.py` parses a wrapped line of the state
  bus PDF, the speed table, the naming rule). To test a loader that downloads, put a tiny file at the cache path (`download` skips
  an existing file).
* Live checks in `test_real_*` marked `network`, with one number compared with the publication (Madrid city: 33.8 % transit in
  EDM2018; state bus 2024: 32,044,021 passengers, the total printed in the PDF).
* Run `ruff check` on the new files and `mkdocs build --strict` for the docs.

## 7. The Spanish mobility sources written so far

| Source | Module | Unit | Mode | Distance | Duration | Geography |
|---|---|---|---|---|---|---|
| MITMA, big-data study (travel-time zones) | `spain/mitma/travel_times.py` | stage segment per zone pair and day | C, FC, AV, A, M, ND (trips over 5 km; no walk, no bus apart from interregional) | bins (road also `legs_km/legs`) | median of the segment | 2,714 travel-time zones (municipality or district) |
| MITMA, basic study (district trips) | `spain/mitma/__init__.py` | trips per district pair | none | bins | none | MITMA districts, INE sections |
| Madrid EDM2018 | `spain/madrid/edm2018` | 222,744 surveyed trips | 24 codes grouped | km (continuous) | start and arrival time | 1,259 zones, municipality |
| Barcelona EMEF (2018-2025) | `spain/barcelona/emef` | displacements | 25 groups | 7 bins | minutes | metro zone, comarca |
| State bus lines | `spain/state_bus` | concession and quarter | bus (state lines) | mean trip = passenger-km / passengers | none | line name only |
| INE ECEPOV 2021 | `spain/ecepov` | persons 16+ | main mode of commuting | none | none | municipality |
