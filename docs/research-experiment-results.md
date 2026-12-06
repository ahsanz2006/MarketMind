# Research experiment results

Source: `reports/research-v2-results.json`; locked protocol: `reports/research-protocol-v2.json`; selection: `reports/research-v2-frozen-selection.json`. Full artifact IDs, SHA256 hashes, source snapshots, package versions, parameters and row counts are inspectable. Original 2021–2023 negative results are retained; they are development evidence.

## Development engine comparison

| Horizon | Engine | Direction Brier | Excess MAE | Eligible rows |
|---|---|---:|---:|---:|
| 7 | linear | 0.249898 | 0.029835 | 30911 |
| 7 | ridge | 0.249898 | 0.029563 | 30911 |
| 7 | elasticnet | 0.249898 | 0.028505 | 30911 |
| 7 | randomforest | 0.249784 | 0.028393 | 30911 |
| 7 | hist | 0.250929 | 0.028700 | 30911 |
| 7 | lightgbm | 0.251038 | 0.029303 | 30911 |
| 30 | linear | 0.254949 | 0.072399 | 29984 |
| 30 | ridge | 0.254949 | 0.069491 | 29984 |
| 30 | elasticnet | 0.254949 | 0.064637 | 29984 |
| 30 | randomforest | 0.247093 | 0.066928 | 29984 |
| 30 | hist | 0.246534 | 0.063115 | 29984 |
| 30 | lightgbm | 0.244946 | 0.062728 | 29984 |
| 90 | linear | 0.283289 | 0.237624 | 27523 |
| 90 | ridge | 0.283289 | 0.226822 | 27523 |
| 90 | elasticnet | 0.283289 | 0.155771 | 27523 |
| 90 | randomforest | 0.248606 | 0.126374 | 27523 |
| 90 | hist | 0.257506 | 0.126670 | 27523 |
| 90 | lightgbm | 0.253815 | 0.128155 | 27523 |

## Exact matched retrospective feature ablations

All arms share the same symbol/session input population. Training is before 2018, calibration 2018, evaluation 2019–2020; purged overlapping outcomes and five-session boundary embargo apply. Modern NLP was unavailable in the article period, so comparisons are retrospective only. No random time-series split or final-based feature selection occurred.

| Arm | Train/calibration/test | Relative Brier | Excess MAE |
|---|---|---:|---:|
| combined | 3120/1380/3379 | 0.249252 | 0.070438 |
| technical | 3120/1380/3379 | 0.253094 | 0.058218 |
| technical_fundamental_macro | 3120/1380/3379 | 0.251711 | 0.089792 |
| news_events | 3120/1380/3379 | 0.250000 | 0.064278 |
| macro | 3120/1380/3379 | 0.254650 | 0.055391 |
| technical_news | 3120/1380/3379 | 0.253790 | 0.060413 |
| fundamental | 3120/1380/3379 | 0.277755 | 0.054681 |
| technical_fundamental | 3120/1380/3379 | 0.254679 | 0.095712 |

Fixed parameters were compared on development; no broad tuning sweep was justified. Final direction and return model choices were frozen separately, even where they chose the same engine. Financial regression compared seven engines per metric; linear won development for all three absolute objectives.

Training durations for stock fits are retained. The interrupted pre-final serialization lost in-memory financial durations and paired ablation summaries; durations are not reconstructed or fabricated. Financial models were recovered from immutable artifacts in locked loop order with checksum verification. Paired ablation uncertainty is reported separately after recomputation from saved development predictions, without changing selection.

Final metrics, financial uncertainty and daily simulation results: [enhanced-model-evaluation.md](enhanced-model-evaluation.md). No candidates are policy approved.

## Paired development uncertainty

Recomputed from saved predictions without refitting or changing frozen selection. Thirty-date blocks, 1,000 draws, seed 42. Negative favors the comparison arm; retrospective NLP is not historically deployable.

| Arm | Mean Brier difference | 95% date-block interval | Mean excess MAE difference |
|---|---:|---|---:|
| combined | -0.003806 | [-0.012940, 0.004926] | 0.012461 |
| technical_fundamental_macro | -0.001322 | [-0.003520, 0.000842] | 0.031606 |
| news_events | -0.003076 | [-0.006357, 0.000318] | 0.005873 |
| macro | 0.001691 | [-0.000888, 0.004732] | -0.002844 |
| technical_news | 0.000865 | [-0.003135, 0.005236] | 0.002179 |
| fundamental | 0.024437 | [0.012808, 0.039090] | -0.003438 |
| technical_fundamental | 0.001637 | [0.000250, 0.003951] | 0.037559 |

## Additional financial objectives

Revenue growth, net-income growth (absolute prior-year denominator for negative profits) and profit-margin change use exact fiscal keys, no quarter interpolation and no zero-denominator division. All seven engines completed development-only comparisons: 21 fits in reports/growth-development-v2.json. These objectives were added after final outcomes became exposed, so no final-period tuning/evaluation was performed. Future holdout evidence is required before any promotion.
