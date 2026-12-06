# Enhanced model evaluation

Executed 2026-12-06. These results describe unapproved research, not live performance. The prior 2021–2023 evaluation is development. The v2 protocol froze choices using only pre-2024 development, calibrated on 2024 and evaluated 2025 onward once. The run failed while serializing a development-only undefined rank correlation, before any final fit. `resume_research_v2.py` recovered existing development artifacts and retained the frozen selection; no final-based tuning occurred. The original script, protocol and dependency lock are archived with hashes.

## Stock targets and final evidence

Features combine technical indicators, five financial indicators and six vintage macro indicators. Decisions occur after the source session; targets enter at the next adjusted open and hold 7/30/90 XNYS sessions. Direction means outperforming SPY; positive absolute return and an end-horizon loss below -8% are separate classifications. Expected absolute and excess return are separate regressions. This is not an intrahorizon drawdown probability or a volatility forecast.

| Sessions | Selected engine | Test rows | Relative Brier | Logistic Brier | Prior Brier | Excess MAE | Train-mean MAE | Absolute-return interval coverage |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 7 | randomforest | 5983 | 0.249931 | 0.250919 | 0.250176 | 0.035264 | 0.035018 | 0.850 |
| 30 | lightgbm | 5777 | 0.250423 | 0.261898 | 0.251782 | 0.075493 | 0.074012 | 0.801 |
| 90 | randomforest | 4886 | 0.250120 | 0.296191 | 0.257879 | 0.134318 | 0.127215 | 0.944 |

The full machine-readable report includes accuracy, precision, recall, F1, ROC/PR AUC, log loss, calibration bins, regression MAE/RMSE/median error/bias, conformal radii/coverage, training folds, ranking coverage and paired date-block uncertainty. A constant predicted cross-section has undefined Spearman correlation; it is now null rather than an invalid JSON NaN. Thresholds were not selected on final results.

## Financial objectives

The financial objective is the next directly reconciled **first SEC-filed** quarter. It is not independently verified first issuer IR release. Absolute USD and USD/share targets are modeled separately; no MAPE is used for zero/negative profits. Historical fiscal indices use exact issuer-quarter keys.

| Objective | Engine | Train/calibration/test | MAE / seasonal MAE | Nominal 90% coverage | MAE delta confidence interval |
|---|---|---|---:|---:|---|
| revenue | linear | 529/32/67 | 0.5615 | 0.881 | [-5.2781e+09, -1.4115e+09] |
| net_income | linear | 621/34/71 | 1.0246 | 0.789 | [-1.7253e+09, 2.5583e+09] |
| eps | linear | 585/32/67 | 0.9533 | 0.940 | [-0.26443, 0.19709] |

Revenue improved on seasonal MAE in this sample; net income did not, and the EPS improvement is modest. Few release-quarter clusters, issuer scales and regime changes limit inference. Per-company MAE/RMSE/bias and training-scale-normalized MAE are retained in JSON. Intervals are pooled residual estimates fitted on calibration only, not calibrated company-specific guarantees. Visa EPS is absent; XOM successor history is short. Precise company forecasts are withheld if complete recent fiscal inputs are absent.

## Backtests

Daily marked research NAV includes fixed 20 bps turnover costs, plus 0/50 bps sensitivity. Weights are simulated, never executed. Adjusted retrospective prices, fixed current survivor-selected watchlist and incomplete membership/delisting history limit validity.

| Sessions | Candidate total return | Equal-weight | Momentum | Candidate max drawdown | Candidate Sharpe (zero RF) |
|---|---:|---:|---:|---:|---:|
| 7 | 1.50% | 18.91% | 25.44% | -19.24% | 0.137 |
| 30 | 26.10% | 38.31% | 80.76% | -24.81% | 0.656 |
| 90 | 46.04% | 35.20% | 31.98% | -18.35% | 1.269 |

A favorable 90-session allocation result does not establish a validated policy or predictive superiority. Counterfactual trading frictions, live price vintages, universe membership, rights and independent review remain unresolved. No LLM or source headline can override the deterministic approval gate. All 20 current policy signals remain WAIT.

## Coverage and remaining research

Actual panels contain 85,140 symbol/session rows per horizon before eligibility filters. Complete financial/macro features reduce modeling populations materially. The matched retrospective news ablation has 8,418 rows; modern FinBERT provenance cannot support historical deployment. No calibrated event severity predictor, anomaly model, expected-volatility target or longer-than-90-session objective is approved. Twenty-one quarterly growth/margin-change development fits completed (reports/growth-development-v2.json); their final evaluation requires future data because they were added after the final period became exposed.

Current inference: 52 next-quarter financial estimates were written as unapproved candidates. All 60 requested current stock/horizon combinations abstained because the complete required input set was unavailable (including CPI YoY); no missing value was fabricated. API returns unavailable data explicitly.
