# Gridded population

Census totals disaggregated to grid cells: a model, not a count ([Leyk et al. 2019](references.md#leyk); [Stevens et al. 2015](references.md#stevens)).

**WorldPop** (`population.worldwide.worldpop`, ~100 m, [Lloyd et al. 2017](references.md#worldpop)) may leave settled places empty.

**Building-based** (`gba.population.built_surface_population`, [Zhu et al. 2025](references.md#gba)). Pixel $p$ with floor area $B_p$, WorldPop $W_p$:

- in census polygon $k$ with total $C_k$: $\hat n_p=C_kB_p/\sum_{q\in k}B_q$ (no buildings: WorldPop pattern scaled to $C_k$);
- outside: $W_p$ if $W_p\ge0.25\,rB_p$, else $rB_p$; $r$ = local people per built m²;
- no building: $W_p$.

Assumes people follow floor area; offices break this.

`raster_to_h3.resample_grid_to_h3` gives each source cell to the H3 cell of its centre; a 100 m grid maps to resolution 10.

**Example.** A Cambridge polygon with 300 residents and pixels of 100 and 200 m² floor area: 100 and 200.
