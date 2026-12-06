# Model evaluation and failure investigation

Audited 2026-12-06. **All models and policies remain unapproved; WAIT is retained.** Metrics below are
real calculations on the supplied histories, except where a test is explicitly described as synthetic.
No revenue, earnings, price, event label or successful deployment was fabricated.

## Frozen experiment and target definitions

Candidate `1535e9ca51904f03b58d40707c2a0c84` is a trusted local HistGradientBoosting artifact. Its hash
was verified before loading. Its archived source/lock and original immutable feature snapshot
`8de9e70d3e8e40c88c0fdcb979123e6d` identify the experiment. Later source fixes and live snapshot pointers
do not rewrite its history. [audit_models.py](../scripts/audit_models.py) computes the diagnostics in
[completion-model-diagnostics.json](reports/completion-model-diagnostics.json).

The panel is 13 survivor-selected equities plus SPY, from 2010: AAPL, AMZN, COST, CVX, IBM, JNJ, JPM,
KO, MSFT, PEP, V, WMT, XOM. There are 45,773 feature rows, 44,668 complete labeled rows, and, after
boundary purging, 28,327 training / 6,279 calibration / 9,490 test rows. Test observations cover 730
decision dates, 2021-01-04 through 2023-11-27, with 730 rows per equity. Correlated company/date rows
and overlapping labels make 9,490 an overstatement of independent sample size.

| Task | Actual definition |
|---|---|
| Excess-return regression | Stock adjusted open at decision +22 sessions / adjusted open at +1 session - 1, minus SPY return over the identical interval. |
| Relative direction | 1 when that excess return is positive; outperformance can coexist with an absolute loss. |
| Absolute-return regression | Stock adjusted-open return over the same 21-session holding horizon. |
| Absolute direction | 1 when the absolute holding return is positive. |
| Downside | 1 if the minimum adjusted low during the 21 holding sessions is more than 8% below the next-open entry proxy. This is an excursion event, not a terminal-return quantile or portfolio VaR. |
| Company earnings | Next contiguous fiscal quarter's **first reported** revenue, net income, operating income or diluted EPS, trained separately by metric. These are monetary/company targets, not stock return forecasts. No real panel/model/evaluation was supplied. |

Features are `ret_1`, `ret_5`, `ret_21`, `ret_63`, `vol_21`, `ma_ratio`, `volume_ratio`,
`market_ret_21`, `relative_21`. No financial, news, sector or event feature entered the historical
candidate. Fixed hist parameters are 80 iterations, 15 leaves, learning rate .06, L2=2, no early
stopping, seed 42. Linear classifiers standardize from training data only. New diagnostic regression
baselines use a fixed StandardScaler + Ridge(alpha=1); they were not tuned against the observed test.

Training labels end strictly before 2019-01-01; calibration labels end strictly before 2021-01-01;
test starts 2021-01-01. Entire decision dates share splits. Development folds precede calibration.
Calibrators use calibration labels; residual intervals use only calibration errors. The existing final
test was already observed before this audit: it is frozen diagnostic evidence and cannot be called
untouched for subsequent model selection. This audit fitted no replacement candidate to improve it.

## Actual observed holdout comparisons

| Classification task | Candidate AUC | Logistic AUC | Candidate PR-AUC | Logistic PR-AUC | Candidate Brier | Logistic Brier | Training-prior Brier |
|---|---:|---:|---:|---:|---:|---:|---:|
| Positive excess return | 0.509775 | 0.504392 | 0.536074 | 0.532174 | 0.252238 | 0.249698 | 0.249529 |
| Positive absolute return | 0.513892 | 0.538268 | 0.590310 | 0.614495 | 0.246649 | 0.243231 | 0.243947 |
| Downside excursion | 0.652196 | 0.667741 | 0.278526 | 0.319818 | 0.150430 | 0.147994 | 0.158321 |

The constant-prior ROC-AUC is 0.5. Positive rates (also the constant-score PR baselines) are 0.525079,
0.581665 and 0.190200 respectively. Candidate downside improves on a constant prior, but loses to the
fixed logistic baseline in ranking, PR-AUC and Brier. No approval criterion was lowered.

| Regression task | Candidate MAE | Fixed Ridge MAE | Zero MAE | Training-mean MAE | Nominal interval | Empirical coverage |
|---|---:|---:|---:|---:|---:|---:|
| Excess return | 0.04730518 | 0.04698358 | 0.04705386 | 0.04697363 | 90% | 89.884% |
| Absolute return | 0.05360692 | 0.05308259 | 0.05457971 | 0.05347756 | 90% | 95.479% |

Return MAE units are decimal returns: 0.047305 is about 4.73 percentage points. These are not dollar
price errors. Exact radii, median errors, log losses, reliability-bin sample counts and distributions
are retained in the JSON reports. Interval coverage is descriptive, not an exchangeability guarantee.

The existing 21-date moving-block bootstrap (1,000 draws, seed 42) gives candidate-minus-training-prior
Brier difference **+0.002709**, exploratory 95% interval **[0.000221, 0.006121]**, and excess MAE
difference versus zero **+0.000251**, interval **[-0.000213, 0.000662]**. Positive differences favor the
baseline. Mean daily precision@5 is **0.537260** versus a **0.525079** positive rate; daily rank
correlation is **0.009689**. These overlapping, regime-dependent observations do not establish useful
stock selection. See [historical-evaluation.json](reports/historical-evaluation.json).

## What explains the failure, and what remains a hypothesis

The evidence establishes weak generalization, baseline losses and calibration instability; it cannot
prove that simply adding another modality will fix them. Saved relative and absolute calibrators have
negative slopes: **-0.502079** and **-0.064669**, with intercepts **0.147923** and **0.612538**. They
reverse the raw classifier rankings. Calibration-period evidence therefore did not support the learned
direction of those raw scores. Raw relative training AUC is 0.672512, falling to 0.490108 on calibration and 0.490225 on test. Raw absolute training AUC is 0.681660, calibration 0.495641, test 0.486108. The downside slope is **+2.406282**, intercept **-1.873157**. These are
the original frozen fits; the audit did not flip or refit them to improve final-test performance.

The excess regressor's training MAE is **0.033996**, versus training-mean **0.035442**; on calibration
it rises to **0.051051**, versus mean **0.050206**, and on test it loses again. Absolute regression
training MAE is **0.040150**, calibration **0.065466**, test **0.053607**. Training fit does not transfer
to later periods. Classification raw/calibrated train, calibration and test metrics are all retained in
the diagnostic receipt; calibration-period metrics are in-sample for the calibrator and must not be
presented as independent validation.

| Observed test year | Rows | Relative AUC | Relative Brier | Excess-return MAE |
|---|---:|---:|---:|---:|
| 2021 | 3,276 | 0.521513 | 0.250668 | 0.047056 |
| 2022 | 3,263 | 0.500735 | 0.255986 | 0.054082 |
| 2023 through eligible label cutoff | 2,951 | 0.521980 | 0.249837 | 0.040088 |

This is observable regime/year sensitivity, not a causal claim about 2022. Trailing-SPY-positive and
nonpositive regime metrics are also stored; regimes use information available at the decision date.
Each feature has input null counts and train/calibration/test mean, standard deviation and 5th/50th/95th
percentiles, plus mean shifts in training-standard-deviation units. This exposes temporal distribution
changes without treating correlated daily rows as independent drift tests.

Calibration-set permutation MAE importance is small and unstable: ma_ratio **+0.000475**, ret_63
**+0.000467**, relative_21 **+0.000322**, market_ret_21 **+0.000243**; ret_21 **-0.000352**, vol_21
**-0.000125**, volume_ratio **-0.000107**, ret_5 **-0.000010**, ret_1 **+0.000004**. Negative importance
means shuffling helped this sampled calibration score. Correlated indicators and only three repeats
limit attribution; these are global associations, not instance explanations or causal effects.

Missing quarterly facts, valuation, macro vintages and verified event/news information constrain the
candidate to nine technical features. News stops in 2020 and is absent from the 2021–2023 test window.
Only 16 current watchlist tickers have selected news, with severe company/source imbalance. Source
ticker matching is not verified issuer identity. The effect of those missing modalities is **unknown**,
rather than an empirically established reason that this candidate failed.

Future-perturbation, release-time, quarter-gap, purged boundary and missing-session tests pass. This
does not remove survivor selection, retrospectively adjusted history, unverified historical news
observation times, or unknown weight/training vintages. The audit fixed benchmark-gap and SEC-revision
selection defects for future builds; original model metrics remain tied to their original source code.

## Controlled ablations that the available evidence supports

Four fixed technical subsets use exactly matched rows from the pre-2019 development panel. Training
ends before 2016, calibration spans 2016–2017, and the diagnostic evaluation period is 2018, with all
labels ending before 2019. Each arm has **18,525 / 6,253 / 2,977** purged rows; evaluation has **229
dates**. These were historically development dates, not a new untouched final holdout. The four arms
use the same model family, parameters, labels and split. No arm was promoted.

| Feature arm | Relative Brier | Excess-return MAE | Paired MAE difference vs all nine | Exploratory 95% date-block interval |
|---|---:|---:|---:|---|
| All nine technical features | 0.247422 | 0.038462 | reference | — |
| 1/5/21/63-session momentum | 0.247657 | 0.038141 | -0.000321 | [-0.001166, 0.000746] |
| Market and relative momentum | 0.247565 | 0.038384 | -0.000078 | [-0.000984, 0.001174] |
| Volatility, volume and moving-average ratio | 0.247723 | 0.038847 | +0.000385 | [-0.000138, 0.000944] |

The same 21-date blocks/1,000 draws/seed 42 are used for paired uncertainty; every reported MAE interval
includes zero. Brier-difference intervals also include zero and are in the receipt. This experiment
does not establish an incremental predictive advantage from the full technical feature set.

| Requested modality comparison | Actual outcome |
|---|---|
| Technical only | Executed as above; original price-only holdout diagnostics also reproduced. |
| Fundamental | BLOCKED: no reconciled point-in-time financial panel/first-release outcomes. No fitted comparison or metric invented. |
| News | BLOCKED: the actual `add_news` gate rejects the supplied scored set because historical NLP vintage is unverified; zero verified rows. News also does not reach the observed final test. |
| Combined / macro / event additions | BLOCKED: no matched point-in-time panel, verified events or suitable unobserved evaluation protocol. No zero-sentiment or latest-revision imputation. |

## Historical strategy evidence and costs

The original saved daily simulation uses next adjusted opens, fractional units, 21-session rebalancing
and an illustrative 20 bps round-trip cost. Vendor-adjusted prices already incorporate adjustments;
separate dividends are not credited. It is a research proxy, not an execution engine. Costs, liquidity,
delistings, settlement, point-in-time actions and price adjustment conventions are not fully modeled.

| Saved daily strategy | Total simulated return | Daily maximum drawdown |
|---|---:|---:|
| Candidate top 5 | 41.963% | -15.970% |
| Equal-weight observed universe | 46.816% | -14.995% |
| Momentum top 5 | 19.014% | -29.797% |
| SPY buy-and-hold proxy | 35.247% | -24.496% |
| Cash, zero interest | 0% | 0% |

Candidate return is 52.104% at zero costs, 46.946% at 10 bps, 41.963% at 20 bps and 28.005% at 50 bps.
At 20 bps it loses to equal weight. End holdings are marked without a final liquidation cost. The
separate 32-cohort report uses different invested intervals and cohort-boundary drawdown; it is not
interchangeable with daily NAV. These saved backtest values were inspected in this phase, not rerun as
new execution evidence. See [historical-backtest.json](reports/historical-backtest.json).

## Financial forecasts and promotion decision

Revenue, net-income and EPS pipelines can train **distinct metric-specific** pooled regressors from
independently reconciled first-reported fiscal rows. They compare last-quarter and previous-year
same-quarter baselines, purge by the next release and calibrate residual intervals. Tests exercise
synthetic EPS plumbing and availability/order/staleness failures. No real metric-specific model,
out-of-sample MAE, scale-normalized error, interval coverage or forecast currently exists for any of the
three financial targets. Their empirical status is BLOCKED. Code capability is not earnings accuracy.

No model or policy passed mandatory promotion. Retain WAIT, acquire missing point-in-time inputs,
predeclare development/calibration/new final evaluation periods, and evaluate modality increments,
calibration, uncertainty and economic costs before independent review. Do not retune against the
already observed 2021–2023 test or infer an approved model from downside AUC alone.
