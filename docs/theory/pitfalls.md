# Pitfalls

**Spatial autocorrelation**: near places are alike, so rows are not independent. `stats.spatial.residual_moran` computes Moran's I ([Moran 1950](references.md#moran)) with $k$ neighbours, plus 30 permutations:

$$I=\frac{\sum_i\sum_{j\in N_k(i)}r_ir_j}{k\sum_ir_i^2}$$

$r$: centred residuals; 0 = no structure. Local forms ([Anselin 1995](references.md#anselin)) are not included.

**Ecological fallacy**: area relations need not hold for people ([Robinson 1950](references.md#robinson)).

**Modifiable areal unit problem**: results depend on the units ([Fotheringham & Wong 1991](references.md#maup)). Coarse units overstate influence: [resolution classes](resolution.md).

**Multiple tests**: many variables give chance hits. False discovery rate ([Benjamini & Hochberg 1995](references.md#bh)): accept the smallest $p$ up to the largest $i$ with $p_{(i)}\le qi/m$. Not implemented.

**Collinearity**: correlated variables share effects ([Dormann et al. 2013](references.md#dormann)). `blocks.collinearity_blocks` clusters them; `block_importance` drops whole blocks; `prepare.drop_near_duplicates` removes $|r|\ge0.98$.

**Example.** Residuals 1, 1, -1, -1 at four Cambridge points where the two equal signs are neighbours, $k=1$: $I=1$.
