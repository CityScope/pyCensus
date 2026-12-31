# Andorra

Status words: *implemented and verified* (loader run against the live source), *implemented, not verified*, *found, not implemented*, *needs sign-up*, *blocked: needs a human*, *not published*.

The modules existed before this survey. Their verification dates are those written in the code; they were not run again for this page.

| Topic | Source | Address (page / file or API) | Publisher | Licence | Finest unit | Year | Format | Status | Module |
|---|---|---|---|---|---|---|---|---|---|
| Units | Parishes, layer `Parroquies_Pol_codi` | https://www.estadistica.ad/ ; `https://www.estadistica.ad/server/rest/services/Estadistica/Cartografia_base/FeatureServer/3` | Departament d'Estadística | not recorded in the code | parish (7) | current | ArcGIS service | implemented and verified (20 August 2026) | `clients.estadisticaad.geography` |
| Population | `Poblacio 2010-2025`, 44 localities added up to parishes | `https://sig.govern.ad/server/rest/services/Hosted/Poblaci%C3%B3_2010_2021/FeatureServer/0` | same | not recorded in the code | parish | 2003, 2010 to 2025 | ArcGIS service | implemented and verified (20 August 2026) | `demography/population/regions/andorra/estadisticaad` |
| Residents of foreign nationality | Press bulletin, section 2.2; used as the foreign-born column | https://www.estadistica.ad/ | same | not recorded in the code | parish | February 2025 | PDF | implemented and verified (23 August 2026) | `society/ethnocultural/regions/andorra/estadisticaad` |
| Active businesses | Business register `REE_Ubicacio` | sig.govern.ad ArcGIS service | same | not recorded in the code | parish | current | ArcGIS service | implemented and verified (23 August 2026) | `economy/poverty/regions/andorra/estadisticaad` |
| Number of buildings | `Edificis 2019` | sig.govern.ad ArcGIS service | same | not recorded in the code | parish (count of the outlines) | 2019 | ArcGIS service | implemented and verified (23 August 2026) | `land/housing/regions/andorra/estadisticaad` |
| Elections | General Council 2 April 2023; parish councils 17 December 2023 | https://www.eleccions.ad/documentacio/anteriors/EG_2023.pdf ; https://www.eleccions.ad/resultats | Government of Andorra | not recorded in the code | parish | 2023 | PDF read by hand, web page | implemented and verified (25 October 2026) | `society/elections/regions/andorra/eleccions_ad` |
| Transit share | Citizen survey of the National Mobility Strategy 2050: share of people who used each mode the day before (several modes per person, 403 interviews) | https://govern.ad/documents/d/guest/memoria_enm | Government of Andorra | not recorded in the code | parish | July 2021 | PDF | implemented; no check date in the code | `transport/mobility/regions/andorra/enm_mobility` |
| GTFS | National bus lines, day and night (325 stops, 16 routes, checked 31 December 2026) | <https://hoermalmeister.github.io/andorra_gtfs/andorra_gtfs.zip> | volunteer, not the government | CC BY-NC-SA 4.0 | stop | 27 December 2026 to 25 June 2027 | GTFS | implemented and verified | `pyGTFSHandler.downloaders.andorra` |
| Housing prices | no loader; the outlines of `Edificis 2019` are only counted | | | | | | | not implemented | |

## Gaps
- Nothing below the parish has polygons: the 44 localities are points.
- Age, sex, income, education, households and dwellings have no loader.
- No official GTFS. Building heights, housing prices and protected areas were not searched for this page.

## Needs a human
1. Departament d'Estadística: ask for age, households and income by parish or locality as a table.
2. Government of Andorra: ask for an official GTFS of the national bus lines.

## Sign-ups
- None is used.

## Verification
- From the code: the localities add up to 85,101 people in 2023, the published total (20 August 2026). Tests: `tests/test_andorra.py`, not run for this page.

Buildings, land use and protected areas: [pygeofeatures sources](https://cityscope.github.io/pyGeoFeatures/sources/).
