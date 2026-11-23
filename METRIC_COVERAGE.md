# Investment analytics and research coverage

Snapshot: 2026-11-23. This is the initial coverage matrix requested after inspecting
`RIA-Data`, not a claim of implemented research calculations or APIs. Read exact source
counts, hashes and validation results in `DATA_INVENTORY.md` and the generated quality report.
Source inputs are entirely synthetic and cannot establish actual investment performance.

## Observed inputs and limits

The source contains 100 fictional securities (40 ETFs, 30 mutual funds, 20 equities and
10 benchmark proxies), daily prices/total-return series, cash distributions, identifiers,
monthly generic fundamentals, sample fund holdings, model weights and daily synthetic
risk-free rates. Price/return coverage is 2016-11-21 through 2026-11-20 on a synthetic
weekday calendar; the risk-free file contains 2,610 observations. This is ten calendar
years minus one day: a strict trailing ten-year anniversary window is unavailable.
Security inception dates and the initial total-return index of 100 are synthetic.
Benchmark proxies exist, but no governed security/asset-class/strategy assignments exist.

Status legend: **inputs available** means a future independently verified calculation can
use current source data; **additional data/governance** means required inputs are absent;
**external provider** means sourced fundamentals/disclosures are required. All research
metrics, snapshots, screening APIs and frontend workflows below remain implementation work.
Unavailable data is a coverage limitation; an incorrect implemented result is a defect.

## Performance coverage

Let `I(t)` be the validated total-return index and `r(t)` the daily total return.
Period return is `I(end)/I(start)-1`; daily price return excludes distributions and must
be labeled separately. Resolve start valuations on or before the boundary using the selected
calendar, disclose actual dates, and require complete coverage for the declared window.

| Requested metric | Current coverage | Planned convention |
| --- | --- | --- |
| Daily return | Inputs available; first daily return blank by design | `(close+cash_distribution)/previous_close-1`; splits require a specified adjustment convention |
| Weekly return | Inputs available | Compound daily total returns within calendar week; identify partial weeks |
| Monthly return | Inputs available | Compound daily total returns within calendar month; identify partial months |
| Month-to-date | Inputs available for a valid as-of | Prior month-end valuation to as-of; disclose first partial period |
| Quarter-to-date | Inputs available for a valid as-of | Prior quarter-end valuation to as-of |
| Year-to-date | Inputs available for a valid as-of | Prior year-end valuation to as-of |
| Trailing 1 month | Inputs available after sufficient history | Calendar-month boundary, actual start/end shown |
| Trailing 3 months | Inputs available after sufficient history | Calendar-month boundary, actual start/end shown |
| Trailing 6 months | Inputs available after sufficient history | Calendar-month boundary, actual start/end shown |
| Trailing 1 year | Inputs available after sufficient history | Calendar-anniversary boundary, actual start/end shown |
| Trailing 3-year annualized | Inputs available after sufficient history | `(I(end)/I(start))^(1/Y)-1`; disclose year-fraction method |
| Trailing 5-year annualized | Inputs available after sufficient history | Same; full window required |
| Trailing 10-year annualized | Insufficient strict trailing history at source end | Unavailable until full anniversary coverage; no relabeling shorter history as ten years |
| Since inception | Synthetic inception inputs available | Synthetic inception index to as-of; disclose cumulative versus annualized and history limits |
| Calendar-year returns | Inputs available for full interior years | Full-year returns; 2016 and 2026 are partial coverage |
| Rolling returns | Inputs available after each window fills | Explicit window, cadence, boundary policy and minimum observations |
| Cumulative total-return index | Source provided; independently reconcile | `I(t)=I(t-1)*(1+r(t))`, index starts at synthetic 100 |

Simple/total-return classification, fees and distribution reinvestment must be explicit.
Current source series are synthetic security returns; they do not supply client cash flows
or establish net-of-advisory-fee account performance.

## Risk coverage

Use aligned daily observations, sample statistics (`ddof=1`) and 252-session annualization
as an initial methodology, while retaining the synthetic calendar identity. Methodology
versions define window, minimum sample size, frequency and allowed missing-data policy.
Suggested initial production gate is at least 252 aligned observations for annualized
risk statistics; shorter research windows need explicit separate definitions. Hand-calculated
unit fixtures may use fewer points. Undefined denominators return unavailable with a reason.

| Requested metric | Current coverage | Planned formula/convention |
| --- | --- | --- |
| Annualized standard deviation | Inputs available | `sample_std(r)*sqrt(252)` |
| Beta | Additional benchmark assignment | `cov(r,b)/var(b)` on aligned observations; nonzero benchmark variance |
| R-squared | Additional benchmark assignment | `corr(r,b)^2` for the declared single-factor regression with intercept |
| Correlation | Inputs available for an explicitly selected pair | Pearson correlation, same dates; reject constant series |
| Sharpe ratio | Returns and synthetic risk-free inputs available | Mean daily excess return / sample std of daily excess, times `sqrt(252)` |
| Sortino ratio | Inputs available; target policy needed | Annualized mean excess/target return divided by annualized downside deviation |
| Downside deviation | Inputs available; target policy needed | `sqrt(mean(min(r-target,0)^2))*sqrt(252)` over all aligned observations |
| Maximum drawdown | Inputs available | Minimum of `I(t)/running_max(I)-1`, including starting valuation |
| Historical Value at Risk | Inputs available; confidence/window needed | Fixed empirical loss quantile; explicit confidence, interpolation, horizon and sign |
| Conditional VaR / Expected Shortfall | Inputs available; tail rule needed | Mean tail loss at selected quantile; specify boundary/tie weighting |
| Rolling volatility | Inputs available once window fills | Windowed standard deviation with same frequency/minimum rules |
| Rolling beta | Additional benchmark assignment | Windowed aligned beta; no arbitrary proxy selection |
| Rolling R-squared | Additional benchmark assignment | Windowed aligned correlation squared; denominator checks |

Convert the annual effective decimal risk-free observation with `(1+rf_annual)^(1/252)-1`
only under that documented convention; align by observation date. Never zero-fill missing
rates. Synthetic rates remain labeled synthetic. Define downside target independently;
no hidden choice between zero, risk-free and investor target.

## Benchmark-relative coverage

All requested benchmark-relative outputs need approved effective-dated assignments and
immutable benchmark/data versions. Existing proxies alone do not authorize comparisons.
An explicitly labeled analyst-selected comparison may be supported later with its selection
rationale; it must not become the default governed benchmark silently.

| Requested metric | Current coverage | Planned formula/convention |
| --- | --- | --- |
| Jensen's alpha | Benchmark assignment required; risk-free exists synthetic | Regression intercept of `r-rf` on `b-rf`; state annualization convention |
| Tracking error | Benchmark assignment required | `sample_std(r-b)*sqrt(252)` |
| Information ratio | Benchmark assignment required | `mean(r-b)/sample_std(r-b)*sqrt(252)` |
| Excess return | Benchmark assignment required | Explicitly distinguish per-period `r-b` from cumulative return difference |
| Relative cumulative wealth | Benchmark assignment required | `(I_security/I_security_start)/(I_benchmark/I_benchmark_start)` |
| Relative maximum drawdown | Benchmark assignment required | Drawdown of relative wealth series, not difference of two maximum drawdowns |
| Upside capture ratio | Assignment, frequency and aggregation policy required | Ratio of geometric returns for periods where benchmark return >0; disclose annualization |
| Downside capture ratio | Assignment, frequency and aggregation policy required | Same where benchmark return <0; undefined if no eligible periods/zero denominator |
| Benchmark correlation | Benchmark assignment required | Pearson on time-aligned observations |
| Benchmark R-squared | Benchmark assignment required | Squared correlation under declared single-factor definition |

Assignments must support security, asset class and investment strategy with explicit
precedence/effective dates. Changes cannot rewrite historical benchmark assignments.

## Fundamentals and expenses coverage

All current attributes are fabricated. Source `expense_ratio_decimal` is generic and
cannot be relabeled gross or net. Source `yield_percent` does not establish distribution,
SEC or yield-to-maturity semantics. Observation dates may be stale relative to requested
as-of; freshness is a separate status, not a reason to fabricate updated attributes.

| Requested field | Current coverage / required source |
| --- | --- |
| Gross expense ratio | Unavailable; external provider/disclosure required |
| Net expense ratio | Unavailable; external provider/disclosure required |
| Expense waiver expiration | Unavailable; external provider/disclosure required |
| Fund assets under management | Synthetic monthly `aum_usd` available; real provider required for sourced research |
| Fund inception date | Synthetic security inception available; real fund-specific source required |
| Fund issuer | Unavailable; external provider/disclosure required |
| Fund category | Unavailable; external taxonomy/provider required; asset class is not fund category |
| Fund investment objective | Unavailable; external provider/disclosure required |
| Fund benchmark | Unavailable; provider declaration and governed assignment required |
| Distribution yield | Unavailable as a defined field; generic synthetic yield is not equivalent |
| SEC yield | Unavailable; external provider/disclosure and applicable methodology required |
| Portfolio turnover ratio | Unavailable; external provider/disclosure required |
| Fund holdings | Synthetic placeholder snapshot available; real dated holdings required for actual look-through |
| Sector exposure | Unavailable; holdings classifications/provider exposures required |
| Geographic exposure | Unavailable; holdings classifications/provider exposures required |
| Asset-class exposure | Security-level synthetic asset class available; portfolio look-through exposures absent |
| Credit quality | Unavailable; dated ratings/exposure source and taxonomy required |
| Duration | Generic synthetic monthly `duration_years` available; real type/methodology/source required |
| Yield to maturity | Unavailable; external provider/disclosure required |
| Average maturity | Unavailable; external provider/disclosure required |

Do not infer these fields from price histories or insert synthetic fixtures into sourced
fundamentals. Additional fundamental-data adapters may be necessary. Alpha Vantage coverage,
API capabilities, licensing and commercial redistribution rights remain unverified; no
production dependency is assumed until verified against current official terms and APIs.

## Portfolio-level coverage in RIA-App

No actual client positions, cash flows or custody records are supplied by this market-data
source. Example model weights and placeholder fund holdings are not client account records.

| Requested metric | Additional requirements and planned convention |
| --- | --- |
| Portfolio market value | Actual positions/cash, currency and validated as-of prices; Decimal sum of quantity*price plus cash |
| Asset allocation | Actual position values and classification; explicit cash and unknown buckets |
| Security concentration | Actual values/ownership; security value divided by scoped portfolio value |
| Sector exposure | Actual positions plus dated look-through sector data; report coverage/unknown share |
| Geographic exposure | Actual positions plus dated geographic exposures; report coverage/unknown share |
| Weighted expense ratio | Applicable dated gross/net ratios and portfolio weight policy; missing expense data never zero |
| Portfolio return | Account valuation and cash-flow history; explicit time-weighted/money-weighted and fee conventions |
| Portfolio volatility | Aligned returns/weights or account returns; covariance `sqrt(w' Sigma w)` for declared fixed-weight model |
| Portfolio beta | Portfolio return history and approved aligned benchmark, or equivalent covariance formulation |
| Portfolio drawdown | Reproducible portfolio wealth history with flow treatment |
| Benchmark-relative performance | Approved effective-dated benchmark and aligned portfolio returns |
| Allocation drift | Actual value weights versus immutable assigned target model |
| Proposed rebalance trades | Actual positions/cash, valid fresh prices, constraints/costs and adviser approval; recommendation-only |

## Research model, snapshots, APIs and frontend

Normalize effective-dated security master/classifications, fund profiles/fundamentals,
expenses, holdings/exposures, prices/returns/actions, benchmark assignments, security and
rolling analytics, calculation methodologies and dataset versions. Each metric needs value
or unavailable reason, source/provenance, observation date, calculation date, period,
methodology version, quality, classification and input dataset version.

Investment-ready snapshots must combine identifiers/classifications, latest validated price
and observation date, available fundamentals, performance/risk/benchmark outputs, coverage,
freshness and warnings. Pin all input versions and as-of/methodology in an idempotency key;
batch and incremental refresh create reproducible versions rather than mutating prior reports.
This snapshot process is pending implementation.

| Requested research API | Status and acceptance dependency |
| --- | --- |
| Security search | Pending versioned API; filters and bounded pagination |
| Security profiles | Pending effective-dated profile and provenance |
| Security performance | Pending validated performance engine and periods |
| Risk metrics | Pending independently tested risk engine and availability reasons |
| Benchmark comparisons | Pending governed assignments and versioned aligned comparisons |
| Fund fundamentals | Pending normalized source fields, dates and missing/stale coverage |
| Investment screening | Pending snapshot-backed allowlisted filtering/sorting; unavailable handling explicit |
| Historical analytics | Pending immutable snapshots and methodology history |
| Data-quality indicators | Pending API exposure of validation, freshness and coverage |

Screening must support available asset class, fund category, expense ratio, historical return,
volatility, Sharpe, beta, R-squared, drawdown and AUM. Fund category and defined gross/net
expense fields currently lack coverage; unavailable metrics cannot satisfy numeric filters.
Sorting must use decimal/statistical types and explicit null ordering, not string ordering.

The RIA-App research interface remains pending: search, profiles, side-by-side comparisons,
historical performance, risk, benchmarks, screening, expenses/fundamentals and adding securities
to models. Every displayed metric must show period/effective date/freshness, and all screens
must connect to working APIs with tenant authorization for model changes.

## Completion and verification gates

Implement in order: ingestion/validation; canonical master; price/total-return preparation;
performance; risk; benchmark comparisons; fundamentals/provider interfaces; snapshots;
research/screening APIs; application research interface. The DataPipeline foundation is
not complete until RIA-App can retrieve validated reproducible investment-ready analytics.

Require hand-calculated fixtures and independent verification for every core metric. Test
missing observations, short histories, zero volatility, negative returns, misaligned
benchmarks, corporate actions, non-trading days, corrections, stale fundamentals and
unsupported metrics. Invalid/undefined/insufficient metrics return explicit reasons, never
zero. Distinguish absent source coverage from calculation defects in reports and API status.
