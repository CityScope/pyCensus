# Resolution classes

*High*, *medium*, *low* and *very low* say how fine the native units of a value are. The class is computed from the units' polygons, the same way in every country, so it can be used to choose data.

## Definition

Each native polygon gets a class. The 1 km cells of the degree of urbanisation (GHSL SMOD) whose centre lies in the polygon are added up with these weights:

| Cell | Code | Weight |
|---|---|---|
| Water; very low density rural | 10; 11 | 0 |
| Low density rural | 12 | 0.75 |
| Rural cluster | 13 | 1 |
| Suburban | 21 | 2 |
| Semi-dense urban cluster | 22 | 2.5 |
| Dense urban cluster | 23 | 3 |
| Urban centre | 30 | 4 |

The sum $E$ and the area $A$ each give a class; the worse one counts.

| Class | $E$ | $A$ | Typical units |
|---|---|---|---|
| **High** | ≤ 4 | ≤ 5 km² | block, block group, census section, 1 km grid, village |
| **Medium** | ≤ 16 | ≤ 20 km² | tract, district, small town |
| **Low** | ≤ 64 | ≤ 100 km² | town, large district |
| **Very low** | > 64 | > 100 km² | city, county, province |

Two special cases:

- A polygon under 1.5 km² with at most 2 cells is high, whatever the weights.
- A polygon whose cells all weigh 0 is at best medium.

The same kind of unit can have different classes: a municipality is high for a village and very low for a city.

**Examples.** A 0.4 km² section in a city centre holds no cell centre or one: high. A 3 km² tract with three urban-centre cells has $E=12$: medium. A 12 km² village with four rural-cluster cells has $E=4$, but its area makes it medium. A city of 100 km² with 80 urban-centre cells has $E=320$: very low.

## Class of a column

A column has the class that at least half of its people live in, or a better one:

$$\text{class}=\max\Big\{k:\ \sum_{i:\,c_i\ge k}p_i\ \ge\ \tfrac12\sum_ip_i\Big\}$$

$c_i$: class of unit $i$; $p_i$: its residents. A column with several sources or units takes the worst. A polling place stands for the area nearest to it inside its municipality. A unit nobody has polygons of counts as very low.

A value resampled to cells keeps the class of the polygon it came from (`<column>_resolution`). Resampling never improves a class.

## What each class is for

| Use | Classes |
|---|---|
| Fitting a model on cells | high |
| Density of people and workplaces together | high, for both |
| Correlation, influence, ranking of variables | high and medium; the others corrected (below) |
| Showing a value on a map, totals of an area | all, with the class stated |

**Why coarse columns need a correction.** 42 fine columns of Spain (202,103 cells) were averaged on purpose over larger units and correlated again with the level of transit service, at equal density:

| Units | Influence, against the fine column (median) | 80 % of the columns |
|---|---|---|
| municipality | × 1.32 | 1.04–2.19 |
| 250 km² | × 1.48 | 1.14–2.47 |
| 1,800 km² | × 1.70 | 1.30–2.90 |

Averaging removes the differences inside a unit and leaves those between units, which are smoother and go together more: the [modifiable areal unit problem](pitfalls.md). The sign is kept (42 of 42), the size is not, so a county column next to a block column looks stronger than it is.

**The correction.** `controlled.correlation(..., coarse=[...])` averages the fine columns over the units of the coarse one and divides its influence by their median rise $f$:

$$\hat\beta=\frac{\beta_{\text{coarse}}}{f},\qquad f=\operatorname{median}_j\frac{\beta_j(\text{averaged})}{\beta_j(\text{fine})}$$

It halves the median error (municipality 0.024 → 0.017, 1,800 km² 0.053 → 0.022) and brings the ranking of a mixed list closer to the true one (rank correlation 0.73 → 0.85 at 1,800 km²). The gain is divided by the rise of the summed gains. A single column can still be off by a factor of 1.5. It needs 30 units and 8 fine columns; with fewer (the counties of one city) the column is left out.

Two methods do not repair it: multiscale [local relations](gwr.md) and controlling for the unit's own density.

**Several places together.** Places differ for reasons of their own. Over ten cities, 8 of 21 columns changed sign when each city was compared only with itself. `controlled.correlation(..., places=...)` compares each place only with itself. Within the provinces of Spain 7 of 42 columns change sign against the whole country.

## In code

```python
from geohierarchy.resolution import HIGH, MEDIUM, NAMES, at_least
from pycensus.land.urbanization import polygon_resolution

label = polygon_resolution(tracts)                 # 0 very low, 1 low, 2 medium, 3 high; -1 unknown
tracts[at_least(label, MEDIUM)]                    # high and medium only
```

Weights and limits: `geohierarchy.resolution.ResolutionRules`. Native units of each source column: `native_levels` in the [schemas](../SCHEMAS.md).
