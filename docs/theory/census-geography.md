# Census geography

Results are published by **census unit**; units form **levels** (US: state, county, tract, block group, block). Common names: `levels.GLOBAL_LEVELS`. Nesting is measured on the polygons ([Geometry levels](../GEOMETRY_LEVELS.md)). Boundaries change between vintages: resample to one geometry before comparing.

Where fine units cover only part of a coarse one, `remainder.add_remainders` adds the rest:

$$y_{rest}=\max\Big(y_{coarse}-\sum_{i}y_i,\;0\Big)$$

**Example.** Cambridge, MA lies in Middlesex County; its tracts are loaded with `level="tract"`. If a town has 12,000 people and its fine units 9,000, the remainder holds 3,000.
