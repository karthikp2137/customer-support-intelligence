# Calibration & uncertainty thresholds (model_version 20261213-162833)

Models were **not retrained**. Data = existing held-out test split, divided by near-duplicate group into a validation half (threshold selection) and a check half (confirmation only).

## category

- domain: synthetic IT/software support tickets
- mean top-class probability 0.423 vs accuracy 0.484 -> **under-confident** (ECE 0.064 validation / 0.023 check, Brier 0.667)
- confidence separates correct from wrong predictions with AUROC **0.715** (0.5 = no signal)
- **selected threshold 0.3936** (Youden J 0.324: TPR 0.623, FPR 0.299)

| split | rows | share flagged confident | accuracy (confident) | accuracy (uncertain) | accuracy (all) |
|---|---|---|---|---|---|
| validation | 1634 | 0.456 | 0.6617 | 0.3352 | 0.4841 |
| check | 1634 | 0.426 | 0.5876 | 0.3102 | 0.4284 |

Reliability (validation half):

| top-prob bin | rows | mean confidence | accuracy |
|---|---|---|---|
| [0.1, 0.2) | 37 | 0.185 | 0.135 |
| [0.2, 0.3) | 404 | 0.257 | 0.277 |
| [0.3, 0.4) | 473 | 0.349 | 0.412 |
| [0.4, 0.5) | 327 | 0.444 | 0.575 |
| [0.5, 0.6) | 172 | 0.546 | 0.628 |
| [0.6, 0.7) | 72 | 0.646 | 0.694 |
| [0.7, 0.8) | 44 | 0.747 | 0.818 |
| [0.8, 0.9) | 32 | 0.848 | 0.844 |
| [0.9, 1.0) | 73 | 0.963 | 0.959 |

## priority

- domain: synthetic IT/software support tickets
- mean top-class probability 0.592 vs accuracy 0.527 -> **over-confident** (ECE 0.071 validation / 0.098 check, Brier 0.598)
- confidence separates correct from wrong predictions with AUROC **0.590** (0.5 = no signal)
- **selected threshold 0.5820** (Youden J 0.140: TPR 0.544, FPR 0.404)

| split | rows | share flagged confident | accuracy (confident) | accuracy (uncertain) | accuracy (all) |
|---|---|---|---|---|---|
| validation | 1634 | 0.477 | 0.5995 | 0.4608 | 0.5269 |
| check | 1634 | 0.501 | 0.6161 | 0.3922 | 0.5043 |

Reliability (validation half):

| top-prob bin | rows | mean confidence | accuracy |
|---|---|---|---|
| [0.3, 0.4) | 103 | 0.378 | 0.35 |
| [0.4, 0.5) | 375 | 0.456 | 0.469 |
| [0.5, 0.6) | 450 | 0.547 | 0.509 |
| [0.6, 0.7) | 342 | 0.65 | 0.541 |
| [0.7, 0.8) | 218 | 0.747 | 0.587 |
| [0.8, 0.9) | 115 | 0.843 | 0.678 |
| [0.9, 1.0) | 31 | 0.927 | 0.935 |

## sentiment

- domain: airline tweets (NOT validated on support tickets)
- mean top-class probability 0.744 vs accuracy 0.810 -> **under-confident** (ECE 0.066 validation / 0.058 check, Brier 0.280)
- confidence separates correct from wrong predictions with AUROC **0.792** (0.5 = no signal)
- **selected threshold 0.7592** (Youden J 0.457: TPR 0.608, FPR 0.151)

| split | rows | share flagged confident | accuracy (confident) | accuracy (uncertain) | accuracy (all) |
|---|---|---|---|---|---|
| validation | 1392 | 0.522 | 0.9449 | 0.6637 | 0.8103 |
| check | 1393 | 0.533 | 0.9218 | 0.6774 | 0.8076 |

Reliability (validation half):

| top-prob bin | rows | mean confidence | accuracy |
|---|---|---|---|
| [0.3, 0.4) | 22 | 0.377 | 0.455 |
| [0.4, 0.5) | 144 | 0.46 | 0.549 |
| [0.5, 0.6) | 168 | 0.545 | 0.613 |
| [0.6, 0.7) | 207 | 0.649 | 0.729 |
| [0.7, 0.8) | 237 | 0.752 | 0.827 |
| [0.8, 0.9) | 280 | 0.853 | 0.943 |
| [0.9, 1.0) | 334 | 0.952 | 0.973 |
