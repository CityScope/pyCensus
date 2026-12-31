# Correlation and controls

`pycensus.stats` (extra `stats`). Weights $w$ are usually population.

$$r=\frac{\sum w(x-\bar x)(y-\bar y)}{\sqrt{\sum w(x-\bar x)^2\sum w(y-\bar y)^2}},\qquad R^2=1-\frac{\sum w(y-\hat y)^2}{\sum w(y-\bar y)^2}$$

- `screening.univariate`: $r^2$ and rank correlation per variable.
- `models.heldout_r2`: ridge ([Hoerl & Kennard 1970](references.md#ridge)) or boosting ([Friedman 2001](references.md#gbm)) on unseen groups, avoiding near-copies of training rows ([Roberts et al. 2017](references.md#roberts)). $R^2$ can be negative.
- `metrics.deviance_skill`: binomial deviance for shares.
- `partial.partial_slopes`: slope after removing controls from $x$ and $y$ ([Frisch & Waugh 1933](references.md#fw)). `design.group_demean`: within-group differences only.
- `decomposition.gelbach` ([Gelbach 2016](references.md#gelbach)), `attribution.double_ml_slopes` ([Chernozhukov et al. 2018](references.md#dml)), `shap_blocks` ([Lundberg et al. 2020](references.md#shap)), `factors.weighted_pca` ([Jolliffe & Cadima 2016](references.md#pca)).
- `chain.evaluate_control_sets`: all control subsets, Shapley share. `outcomewide.effects`: one exposure, many outcomes, group bootstrap.

- `controlled.correlation`: gain and influence of many variables beyond a control. Name the columns of [low resolution](resolution.md) in `coarse`: they are corrected; with several cities or countries give `places`.

Association, not causation.

**Example.** Across Cambridge tracts, if $y=2z+5c$ and $z=c+\varepsilon$ (equal variances), the raw slope on $z$ is 4.5; controlling $c$ gives 2.
