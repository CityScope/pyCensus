"""GHSL settlement model (GHS-SMOD R2023A) at 1 km: the degree-of-urbanisation class of every cell of the world, in Mollweide (ESRI:54009).

The global grid for an epoch (1975-2030 every 5 years; default 2020) is one 30-40 MB zip downloaded once into the cache; the area of interest is then
read as a window of the raster, never the whole world. SMOD codes: 30 urban centre, 23 dense urban cluster, 22 semi-dense urban cluster, 21 suburban or
peri-urban, 13 rural cluster, 12 low density rural, 11 very low density rural, 10 water. ``cls`` merges them into the four classes of the
resolution rule: 1 rural, 2 suburban, 3 urban cluster, 4 urban centre.

Source: European Commission, Joint Research Centre (JRC), Global Human Settlement Layer GHS-SMOD R2023A, https://ghsl.jrc.ec.europa.eu (open data).
"""
from .loader import (ATTRIBUTION, CLASS_NAMES, EPOCHS, MOLLWEIDE, SMOD_TO_CLASS, URL, download, load, polygon_resolution, sample, sample_smod,
                     simple_class)

__all__ = ["ATTRIBUTION", "CLASS_NAMES", "EPOCHS", "MOLLWEIDE", "SMOD_TO_CLASS", "URL", "download", "load", "polygon_resolution", "sample",
           "sample_smod", "simple_class"]
