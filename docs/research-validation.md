# Historical research validation

Candidate `1535e9ca51904f03b58d40707c2a0c84`, trained 2026-12-06. It remains **unapproved**.
This is a recorded experiment, not an investment recommendation. No tuning was performed after viewing
this holdout; future model selection must use new development protocols and a newly reserved holdout.

## Protocol and scope

13 fixed, survivor-selected US equity histories and SPY. Raw observations start in 2010. Features use
completed-session price/volume only, aligned to XNYS. Entry is next adjusted open; exit is the adjusted
open 21 sessions later. Downside target is an intrahorizon adjusted-low decline below -8% from entry.
All tickers from a date share a split. Train labels end before 2019-01-01; calibration labels end before
2021-01-01; final test begins 2021-01-01. No imputer/scaler sees holdout rows. Development walk-forward
folds precede calibration. Models use fixed parameters, seed 42 and two numerical-library threads.

Feature panel 45,773 rows; 44,668 complete eligible labeled rows. After purging: 28,327 train, 6,279
calibration and 9,490 test rows over 730 test dates. All 13 research symbols have matched holdout coverage.
Training took 2.67 seconds, peak RSS 338,821,120 bytes in the recorded run.

## Observed holdout metrics

| Task | Candidate | Comparison / interpretation |
|---|---:|---|
| Relative-return ROC-AUC | 0.509775 | Linear baseline 0.504392; weak discrimination |
| Relative-return Brier | 0.252238 | Linear baseline 0.249698; candidate worse |
| Absolute-positive ROC-AUC | 0.513892 | Weak discrimination; no actionable probability claim |
| Downside-event ROC-AUC | 0.652196 | Descriptive only; promotion requires separate stability/calibration review |
| Excess-return MAE | 0.047305 | Zero 0.047054; train mean 0.046974; candidate worse |
| Absolute-return MAE | 0.053607 | Train mean 0.053478; candidate worse |
| Excess interval coverage | 89.884% | Nominal 90%; overlapping rows are dependent |
| Absolute interval coverage | 95.479% | Nominal 90%; conservative in this observed sample |
| Mean daily precision@5 | 0.537260 | Compared with positive outcome rate 0.525079 |
| Mean daily rank correlation | 0.009689 | Near-zero cross-sectional ranking relationship |

The date-block paired mean Brier difference versus train-prior probabilities is +0.002709,
with exploratory 95% interval [0.000221, 0.006121]. Positive means worse. The corresponding excess MAE
change versus zero is +0.000251, interval [-0.000213, 0.000662]. Blocks span 21 chronological dates,
1,000 resamples, seed 42. These are regime-dependent diagnostics, not proof of future reliability.

## Backtests

All strategies use the same heldout decision dates and observed price snapshots, fractional units,
next-open adjusted-price fills and 20 bps illustrative round-trip costs. Daily adjusted prices already
incorporate vendor adjustment; no dividends are added again. Missing executable prices abort the
simulation; no forward-filled marks. These are research proxies, not a raw-price/corporate-action
execution engine. Final holdings are marked, with no final liquidation charge.

| Daily research strategy | Total simulated return | Daily max drawdown |
|---|---:|---:|
| Candidate top 5 | 41.963% | -15.970% |
| Equal-weight observed universe | 46.816% | -14.995% |
| 21-session momentum top 5 | 19.014% | -29.797% |
| Cash (zero interest assumption) | 0% | 0% |
| SPY buy-and-hold proxy | 35.247% | -24.496% |

The candidate underperforms the equal-weight research universe. Its daily simulated return changes
from 52.104% at zero costs to 41.963% at 20 bps and 28.005% at 50 bps. These observations do not
establish a profitable implementable strategy. Cohort simulation has 32 non-overlapping cohorts and
reports cohort-boundary drawdown separately. Cohort schedules include different invested intervals;
their aggregate return is not interchangeable with continuous daily NAV results or daily drawdown.

## Limits and next research requirements

No historical membership/delisting coverage, point-in-time adjusted-price vintages, independently
verified corporate action stream, liquidity/spread/market-impact/settlement execution model or sector
coverage was supplied. No earnings, macro or event impact performance is claimed on real financial
outcomes; their code is contract-tested with labeled synthetic fixtures. Historical news ends in 2020,
so enhanced ablations cannot share the 2021–2023 market holdout without new evidence and a new protocol.
FinBERT inference is a functionality check, not sentiment-accuracy or financial-return validation.
No live signal is generated from stale data; the normal action remains WAIT.

Inspect reports/historical-model.json, historical-evaluation.json and historical-backtest.json for exact
values, calibration curves, row counts, model parameters, feature importance, hashes and assumptions.
Executable artifacts and Parquet curves remain ignored under Data/models/<model_id>/.
