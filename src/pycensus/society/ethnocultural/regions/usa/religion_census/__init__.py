"""U.S. Religion Census 2020 (ASARB): congregations and adherents per county, in total and by tradition."""
from pycensus.society.ethnocultural.regions.usa.religion_census.loader import load_county_religion

__all__ = ["load_county_religion"]
