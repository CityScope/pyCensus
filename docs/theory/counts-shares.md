# Counts, shares, universes

A **share** is a count over its **universe**, the count it is part of. Schemas name it in `relative_to`; pure denominators are `<subject>_universe` (`universe.name`), hidden from menus.

Shares are never resampled: counts are, then shares are recomputed (`resample.recompute_derived`):

$$s=\sum_in_i\Big/\sum_iu_i\quad\ne\quad\frac1N\sum_in_i/u_i$$

`resample.is_count` and `weight_of` say how each column splits. `stats.prepare.ratio_columns` makes shares and logs for statistics.

**Example.** Two Cambridge tracts: 10/100 and 90/200 households without a car. Together 33.3 %, not the mean 27.5 %.
