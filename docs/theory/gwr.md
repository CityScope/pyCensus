# Local relations

**Geographically weighted regression** lets coefficients vary in space ([Brunsdon et al. 1996](references.md#gwr)); the multiscale form gives each variable its own neighbourhood ([Fotheringham et al. 2017](references.md#mgwr)):

$$y_i=\sum_j\beta_j(u_i)x_{ij}+\varepsilon_i$$

`stats.varying.gwr_fit` is a fast variant: ~60 k-means anchors; bisquare weights $(1-(d/h)^2)^2$ over 2-100 % of rows (≥80); back-fitting; size chosen on held-out blocks (largest within 1.5 standard errors of best); slight pull to the global value. No AICc, no standard errors. `gwr_heldout_r2` compares with one global fit.

**Partial pooling** (`partial_pooling_fit`): group $g$ is pulled to prior $\beta_0$:

$$\hat\beta_g=\arg\min_\beta\sum_{i\in g}w_i(y_i-x_i\beta)^2+\lambda_g\|\beta-\beta_0\|^2,\quad\lambda_g=\text{shrink}\cdot\bar w_g$$

!!! note
    The penalty counts as `shrink` rows of mean weight (intercept free), so groups with few rows are pulled more.

**Example.** Cambridge as a group: $\sum wx^2=100$, own slope 3, $\beta_0=1$, $\lambda=100$: estimate 2.
