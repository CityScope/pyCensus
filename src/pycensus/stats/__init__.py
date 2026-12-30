"""Census statistics: which census variables go with an outcome (a transit score, a share, ...) once the variables that are correlated with each other are taken into account.

Needs the optional extra:  pip install "pycensus[stats]"   (scipy, scikit-learn, pyproj).

Functions (all take a DataFrame with one row per unit -- block group, tract, H3 cell -- a weight column such as the population, and a group column such as the metro area):
  prepare.ratio_columns       counts -> shares of their own denominator (from the global schema), logs of money / density columns
  screening.univariate        weighted R2 and Spearman of every variable against the outcome (the plain method)
  models.heldout_r2           ridge / gradient boosting / within-between ridge, predicted on groups the model has not seen
  blocks.collinearity_blocks  groups of variables with |Spearman| above a threshold (hierarchical clustering)
  blocks.block_importance     held-out R2 lost when a whole block is dropped (leave-one-block-out)
  outcomewide.effects         every variable as an outcome of the exposure, with chosen controls and a group-clustered bootstrap
  density.buffer_densities    people / workplaces / people + workplaces per km2 within a radius of every unit, from point data; density.scan_radii picks the radius
  spatial.residual_moran      spatial autocorrelation of the residuals of a model (is a geographic term needed)
  design                      spline_basis, standardise, group_demean
  metrics                     weighted_r2_score, deviance_skill, calibration (shares)
  partial                     partial_slopes (Frisch-Waugh), heldout_ridge_r2
  chain                       evaluate_control_sets: every subset of control blocks once; orders, relative influence (to density), Shapley share of the fit
  factors                     weighted_pca: correlated controls as factors
  decomposition               gelbach: raw effect = explained by each control group + left (order-free)
  explained                   weighted R2 of a rate explained by blocks of variables, in and out of sample (spatial folds)
  attribution                 shap_blocks, double_ml_slopes (extra ``stats-boosting``: lightgbm, shap)
  varying                     gwr_fit / gwr_heldout_r2 (multiscale geographically weighted regression, scored by spatial block) and partial_pooling_fit (random slopes by shrinkage towards a region)
  synthetic                   make_census: small table for examples and tests
"""
from . import prepare, screening, models, blocks, outcomewide, density, spatial  # noqa: F401
from . import design, metrics, partial, chain, factors, decomposition, attribution, synthetic, varying, explained  # noqa: F401
