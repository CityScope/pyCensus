# Rates and densities

| Suffix | Value |
|---|---|
| `_share` | part / universe |
| `_per_km2` | count / km² |
| `_per_builtm2` | count / built floor m² |
| `_per_capita` | amount / population |
| `_per_km2_buffer_<r>` | count within radius / area of those cells |

Gross density counts empty land; buffer and floor-area densities are closer to what people experience. Floor area = footprint × floors, floors $=\max(\text{round}(h/3),1)$ when only height $h$ is known.

`stats.density.buffer_densities` grids point data (500 m) and returns $\log(1+\text{count}/\text{area})$ per radius; logs damp extremes. `scan_radii` picks the radius on held-out groups.

**Example.** 4,000 residents in 0.5 km² of Cambridge: 8,000 per km².
