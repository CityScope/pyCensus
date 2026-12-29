# Spain

Status words: *implemented and verified* (loader run against the live source), *implemented, not verified*, *found, not implemented*, *needs sign-up*, *blocked: needs a human*, *not published*.

This page describes modules that existed before the survey of the European countries. They were read, not run, for it: *implemented* means that the loader exists, and its checks are in its own documentation and tests.

| Topic | Source | Address (page / file or API) | Publisher | Finest unit | Year | Format | Status | Module |
|---|---|---|---|---|---|---|---|---|
| GTFS | National access point, the only source used for Spain | https://nap.transportes.gob.es ; API `https://nap.transportes.gob.es/api` | Ministry of Transport | stop | current | GTFS | implemented, needs the key `NAP_API_KEY` | `pyGTFSHandler.downloaders.spain` |
| Population, units | Municipal register, population by section | `https://servicios.ine.es/wstempus/js/ES/DATOS_TABLA/29005` | INE | census section | yearly | JSON | implemented | `demography/population/regions/spain/ine` |
| Households, education, employment, birthplace | Census 2021 | `https://www.ine.es/Censo2021/api` | INE | census section | 2021 | API | implemented | `demography/households`, `society/education`, `society/ethnocultural`, `economy/employment` : `regions/spain/censo2021` |
| Income, inequality | Household income atlas (ADRH) | `https://www.ine.es/jaxiT3/files/t/es/csv_bd/{id}.csv` | INE | census section | yearly | CSV | implemented | `economy/income/regions/spain/adrh` |
| Elections | Congress 2023, municipal 2023, Basque parliament 2024 | https://infoelectoral.interior.gob.es/min/ ; `https://www.euskadi.eus/contenidos/informacion/w_em_descargas/es_def/adjuntos/csv/Cas-csv.zip` | Ministry of the Interior, Basque Government | census section | 2023, 2024 | files in a zip, CSV | implemented | `society/elections/regions/spain/infoelectoral` |
| Building stock by section | the cadastres above, added up | same | same | census section | current | | implemented | `land/housing/regions/spain/catastro_sections` |
| Rents | State reference system of rents (SERPAVI) | https://cdn.mivau.gob.es/portal-web-mivau/vivienda/serpavi/ | Ministry of Housing | census section | yearly | Excel | implemented | `land/housing/regions/spain/serpavi` |
| Sale prices | Appraised value of homes, municipalities over 25,000 people | https://apps.fomento.gob.es/BoletinOnline2/sedal/35103500.XLS | Ministry of Housing | municipality | quarterly | Excel | implemented | `land/housing/regions/spain/valor_tasado` |
| Basque municipal statistics | Eustat data bank | https://www.eustat.eus/bankupx/api/v1 | Eustat | municipality | yearly | PxWeb API | implemented | `regions/spain/euskadi/eustat_municipal` in each topic |

## Transit share
There is no national source by section. The package puts these together; all modules are under `transport/mobility/regions/spain/`.

| Area | Source | Address | Finest unit | Year | Module |
|---|---|---|---|---|---|
| Spain, 126 larger cities | Urban Indicators, table 69334 | `https://www.ine.es/jaxiT3/files/t/csv_bd/69334.csv` | municipality | 2021 | `ine_urban` |
| Spain, over 50,000 people and provincial capitals | ECEPOV survey, tables 55377 and 55371 | `https://www.ine.es/jaxi/files/tpx/es/csv_bdsc/55377.csv` | municipality, province | 2021 | `ecepov` |
| Spain | Mobile-phone mobility study: trips and distance, no mode | https://movilidad-opendata.mitma.es | mobility district | daily | `mitma` |
| Spain | State bus lines, passengers by concession | page "Datos de viajeros de los servicios públicos" of https://www.transportes.gob.es | bus concession | 2017 to 2024 | `state_bus` |
| Madrid | Household survey EDM 2018, microdata | https://datos.crtm.es | 1,259 zones | 2018 | `madrid/edm2018` |
| Barcelona | EMEF working day survey, microdata | https://www.omc.cat/en/w/enquesta-emef | zone of the survey | 2018 to 2025 | `barcelona/emef` |
| Barcelona city | EMEF report 2022 | https://www.omc.cat/documents/662112/1182871/EMEF+2022_Informe+BCN_setembre2023.pdf | district | 2022 | `barcelona/emef_districts` |
| Valencia | Mobility plan, read from pie charts (approximate) | plan of 2013, see module | transport zone | 2013 | `valencia/pmus2013` |
| Zaragoza | Household survey | https://www.zaragoza.es/contenidos/movilidad/resultados-encuesta-domiciliaria.pdf | district | 2017 | `zaragoza/encuesta_domiciliaria` |
| Málaga | Mobility plan, read from pie charts | plan of 2015, see module | 13 zones | 2014 | `malaga/pmus2015` |
| Tarragona | Daily mobility survey | https://omc.cat/en/web/observatori/w/emq-camptarragona-en | municipality | 2020 | `tarragona/emq_camp_tarragona` |
| Castelló | Survey of the metropolitan plan | http://www.pmome.es/castello/ | municipality | 2018 | `castello/pmome` |
| Andalusia | Metropolitan transport plans (Jaén so far) | see module | municipality | see module | `andalucia/ptma` |
| 21 cities | Household mobility surveys of all trips printed in reports (metropolitan mobility observatory, Las Palmas, Balearics) | see module | municipality | 2007-2023 | `all_trips` |
| Basque Country | Mobility study 2021 | https://www.euskadi.eus/contenidos/documentacion/em2021/es_def/adjuntos/Informe_encuesta+telefonia-CAST.pdf | comarca, three capitals | 2021 | `euskadi/em_capv` |
| Donostia / San Sebastián | Mobility plan 2024 to 2029 | https://www.euskadi.eus/contenidos/informacion/eaes_649inet_pmus_dss/es_def/adjuntos/PMUS-SS-2024-2029.pdf | neighbourhood (15) | 2021 | `euskadi/donostia_pmus` |

## Gaps
- **Transit share**: no figure for small municipalities outside the surveyed areas, and none by district in the large cities not listed above. The census section API has no transport variable.
- **GTFS**: the access point lacks some lines (the Madrid 72x lines for example). They are left out, not filled from other sources.
- **Sale prices**: only by municipality, and only over 25,000 people.
- **Census**: no polygons of city blocks. Tenure, year built and floor space (`clients/ine/censo2021/housing.py`) are read by district and repeated on its sections, because the API of the census does not finish those tables by section.

## Needs a human
1. Basque Country: the microdata of the mobility study are given on request only (municipalities over 10,000 people).
2. Large cities without a listed source: ask the city council for the mode split by district of its mobility survey (Excel or CSV).

## Sign-ups
- https://nap.transportes.gob.es : free account; key `NAP_API_KEY`; needed for all Spanish GTFS.
- Censo 2021, ADRH, SERPAVI, cadastre, elections: none.

## Verification
Not run for this page. The tests are `tests/test_spain*.py` and those of each topic.

Buildings, land use and protected areas: [pygeofeatures sources](https://cityscope.github.io/pyGeoFeatures/sources/).
