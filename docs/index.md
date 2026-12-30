---
title: pyCensus
headline: "Census data in one schema"
lead: "Census data of many countries, by topic, with shared column names."
start: getting-started/installation/
examples: examples/cambridge_map/
map: examples/cambridge_result.html
art: "Population density of Cambridge census block groups"
steps:
  - title: Pick a source
    text: "One folder per topic, country and source."
    code: "pycensus.&lt;domain&gt;"
  - title: Load an area
    text: "Downloaded once, cached, returned as a GeoDataFrame."
    code: "load(aoi, level)"
  - title: Compare
    text: "Shared concepts get the same column name in every country."
    code: "population"
install: |
  pip install "pycensus @ git+https://github.com/CityScope/pyCensus.git"
usage: |
  from pycensus.demography.population.regions.usa import acs5
  
  tracts = acs5.load(aoi=area, level="tract")
  tracts.acs5["population"]
---
