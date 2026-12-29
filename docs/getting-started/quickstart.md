# Quickstart

Population of the census tracts around Cambridge, Massachusetts (US ACS 5-year).

```python
import geopandas as gpd
from shapely.geometry import box
from pycensus.demography.population.regions.usa import acs5

area = gpd.GeoDataFrame(geometry=[box(-71.12, 42.36, -71.09, 42.38)], crs=4326)   # Cambridge, MA
tracts = acs5.load(aoi=area, level="tract")
print(tracts[["GEOID"]].head())
print(tracts.acs5["population"].head())
```

A US Census API key may be needed: see [API keys](../AGENT_GUIDE_NEW_CITY_OR_COUNTRY.md#api-keys-the-one-standard-place).
