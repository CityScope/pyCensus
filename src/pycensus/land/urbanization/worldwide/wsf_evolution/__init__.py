"""World Settlement Footprint Evolution (DLR): first year each 30 m pixel is settlement, 1985 to 2015.

Marconcini, M. et al. (2021). Understanding current trends in global urbanisation, the World Settlement Footprint
suite. GI_Forum 9 (1), 33-38.
"""

from .loader import NODATA, URL, YEARS, download

__all__ = ["NODATA", "URL", "YEARS", "download"]
