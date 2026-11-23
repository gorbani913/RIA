# Investment research methodology

This document defines the research calculation contract for synthetic application
development. Execution evidence, published dataset IDs and test results belong in
`PROGRESS.md`; definitions here do not by themselves prove that a dataset was published.
Every current observation, fundamental and benchmark is fabricated. Results are synthetic
security research, not actual client performance or investment advice.

## Reproducibility and availability

A research version pins its immutable source batch, requested as-of date, calculation
methodology version, synthetic benchmark-policy version and calendar identity. Financial
calculations use observations at or before the as-of date. A correction, changed method,
benchmark policy or source manifest creates a new version rather than editing history.
Calculation time and publication time are UTC timestamps separate from observation dates.

Every metric contains a decimal-string value or `null`, availability status/reason, actual
start/end dates, observation count and unit. The enclosing snapshot provides source,
classification, dataset version, as-of, calculation time, methodology, calendar, benchmark
policy and quality metadata. Missing or undefined values never become zero. Statistical
outputs must be finite before serialization and publication.

Missing provider fields, unsupported semantics, absent benchmarks and insufficient history
are coverage limitations. Invalid input, non-finite output, failed financial reconciliation
or an unexpected calculation exception is a defect and must block publication. All 100
securities must have complete contract-shaped snapshots; completeness permits explicitly
unavailable fields and does not permit invented values.

The synthetic calendar is Monday-Friday and includes exchange holidays. It is not an
exchange calendar. There are 2,610 prices and 2,609 nonblank daily total returns per security,
2016-11-21 through 2026-11-20. The first blank return is expected because no prior price exists.
Missing sessions within a declared calculation window invalidate that window. No forward
fill, interpolation, zero-fill or silent exclusion repairs a gap.

## Prices, returns and periods

Source prices are unadjusted. Cash distributions occur on ex-date and satisfy
`r(t) = (close(t) + distribution(t)) / close(t-1) - 1` within the recorded serialization
tolerance. Price return is `close(t)/close(t-1)-1` and excludes distributions. Source
total-return indices start at 100 and are reconciled with daily total returns. Split
examples are absent; split handling must not be inferred from this dataset.

Money, prices, quantities and weights use Decimal. Inputs must fit their database NUMERIC
precision/scale exactly; importing must not round source observations. Statistical arrays
may use finite floating-point arithmetic under this versioned methodology, while wire
values remain canonical decimal strings. Statistical approximation never changes ledger
amounts, source prices or exact allocation-weight requirements.

Period total return is `I(end)/I(start)-1` using the validated total-return index. Date
boundaries select the latest valuation on or before the calendar boundary and expose its
actual date. A full trailing window requires its boundary valuation; shorter history is
unavailable rather than relabeled as the requested period. Calendar month arithmetic
must handle month-end and leap-day boundaries deterministically.

| Output | Definition |
| --- | --- |
| Daily price / total return | Price-only formula and reconciled source total return, labeled separately |
| MTD / QTD / YTD | Prior month/quarter/year-end valuation to selected as-of |
| Trailing 1m / 3m / 6m / 1y | Calendar-month/year anniversary boundary to as-of |
| Trailing 3y / 5y / 10y annualized | Endpoint growth raised to `1/Y`, minus one; `Y = actual days / 365.25` |
| Since-inception cumulative / annualized | Synthetic inception valuation to as-of; annualized with the same year fraction |
| Weekly / monthly / calendar-year series | Dated period groups, with explicit partial-period coverage |
| Cumulative total-return index | Source validated wealth index, never a fabricated account value |

The source-end date lacks a strict trailing ten-year boundary. `trailing_10y_annualized`
must therefore be unavailable at 2026-11-20. The 2016 and 2026 calendar-year groups are
partial; they cannot be presented as full-year returns. Source security returns do not
include client cash flows or advisory fees and cannot establish net-of-advisory-fee results.

## Risk statistics

Summary risk statistics use aligned daily observations, sample variance/standard deviation
(`ddof=1`) and 252-session annualization. The summary minimum is 252 aligned returns;
small deterministic unit fixtures may explicitly override the minimum. Rolling research
windows have separate documented full-window requirements. Actual observation counts and
measurement dates remain visible even though the synthetic weekday calendar is retained.

The synthetic risk-free source is `risk_free_daily.annualized_risk_free_rate_decimal`.
Its effective annual rate becomes daily rate `(1+rf_annual)^(1/252)-1`, aligned by date.
Missing risk-free observations make dependent metrics unavailable, never zero. Let `e=r-rf`.

| Metric | Formula and unavailable cases |
| --- | --- |
| Annualized volatility | `sample_std(r)*sqrt(252)` |
| Sharpe ratio | `mean(e)/sample_std(e)*sqrt(252)`; unavailable for zero excess-return variance |
| Downside deviation | `sqrt(mean(min(e,0)^2))*sqrt(252)` over all aligned observations |
| Sortino ratio | `mean(e)*252 / annualized_downside_deviation`; target is daily risk-free; zero downside denominator is unavailable |
| Maximum drawdown | Minimum `wealth/running_peak-1`, including starting wealth 1 |
| Historical VaR 95% | Linear-interpolated empirical 95th percentile of daily losses `-r`; unit is one-day loss fraction |
| Expected shortfall 95% | Mean observed loss at or above that VaR threshold, including ties |

VaR/ES retain their sign: a loss distribution may have a negative quantile when returns
are consistently positive. They are historical descriptive statistics, not guarantees of
future losses. This methodology's ES is the inclusive empirical tail mean, not a fractional
probability-mass estimator; changing that definition requires a new methodology version.

Rolling series provide 63-, 126- and 252-observation research windows on each eligible
session. Every point retains its start/end, count, status and method. Rolling volatility,
beta and R-squared require complete aligned windows; no endpoint-only approximation may
be represented as a historical rolling series.

## Benchmark-relative statistics

For development, `synthetic_asset_class_v1` matches each security's exact asset class to
the existing synthetic benchmark proxy with that class. Store assignment, effective date,
source batch, policy version and rationale. This is a disclosed development comparison,
not an approved adviser benchmark or suitability decision. Proxy self-comparisons must
be identified as such.

| Asset class | Existing proxy |
| --- | --- |
| Long Treasury | SEC00091 |
| Inflation Protected Bonds | SEC00092 |
| High Yield Bonds | SEC00093 |
| Real Estate | SEC00094 |
| Gold | SEC00095 |
| Balanced | SEC00096 |
| US Large Equity | SEC00097 |
| US Mid Equity | SEC00098 |
| US Small Equity | SEC00099 |
| International Developed | SEC00100 |

Emerging Markets and US Aggregate Bonds each contain six securities without an existing
same-class proxy. Their benchmark-dependent fields are unavailable under this policy;
no arbitrary fallback is allowed. The expected matching coverage is 88/100 securities,
including ten explicitly disclosed proxy self-comparisons.

Let `b` be aligned benchmark returns and `a=r-b` active daily returns. Beta, correlation
and R-squared use raw security/benchmark returns. Jensen's alpha separately regresses
daily excess returns against benchmark daily excess returns.

| Metric | Formula and unavailable cases |
| --- | --- |
| Beta | `sample_cov(r,b)/sample_var(b)`; zero benchmark variance is unavailable |
| Correlation | Pearson correlation on identical dates; constant series is unavailable |
| R-squared | Squared Pearson correlation for the declared single-factor model with intercept |
| Jensen's alpha | Daily excess-return regression intercept multiplied by 252, arithmetic annualization |
| Tracking error | `sample_std(a)*sqrt(252)` |
| Information ratio | `mean(a)/sample_std(a)*sqrt(252)`; zero tracking error is unavailable |
| Excess return | Security cumulative total return minus benchmark cumulative total return, not relative wealth |
| Relative wealth | Normalized security wealth divided by normalized benchmark wealth |
| Relative maximum drawdown | Drawdown of the relative-wealth path including initial ratio 1; never subtraction of two drawdowns |
| Upside / downside capture | Select daily periods with benchmark return >0 / <0; ratio of annualized geometric security and benchmark returns within the same selected periods |

Capture uses geometric mean daily growth annualized by 252, unit ratio without multiplying
by 100. No eligible observations or a zero benchmark capture denominator is unavailable.
Each comparison pins benchmark ID, source version and policy; changed assignments do not
rewrite historical comparisons. Different return frequencies or annualization definitions
require new method versions, not reuse of the same metric label.

## Independent hand-calculated checks

Small fixtures explicitly lower only the minimum-observation requirement. For security
returns `[0.01, 0.02, -0.01, 0]`, benchmark returns equal to half those values and daily
risk-free zero, the following expectations follow independently from the definitions:

| Check | Expected value |
| --- | --- |
| Cumulative return | `1.01*1.02*0.99-1 = 0.019898` |
| Beta / correlation / R-squared | `2` / `1` / `1` |
| Jensen's alpha | `0` |
| Sample return variance | `1/6000` |
| Annual volatility | `sqrt(0.042) = 0.204939015319192...` |
| Sharpe ratio | `0.005*sqrt(1512000) = 6.148170459575759...` |
| Maximum drawdown | `-0.01` |
| Annual downside deviation | `sqrt(0.0001/4*252) = 0.079372539331938...` |

For security returns `[0.10,-0.10]` and benchmark `[0.20,-0.05]`, final relative
wealth is `0.99/1.14`; relative maximum drawdown is `-0.131578947368421...`,
including the initial relative wealth of 1. Subtracting their separate drawdowns
would produce a different and incorrect result. Zero tracking error is valid, while
information ratio with that zero denominator is unavailable rather than zero.

## Fundamentals and exposures

Fundamental values are dated source observations, never inferred from price returns. Select
the latest observation on or before the snapshot as-of and retain its effective date,
source, age/freshness status and semantics. No later disclosure may leak into an earlier
snapshot. Staleness is explicit and never causes a fabricated updated value.

Seventy funds have synthetic generic expense ratios, fund AUM, generic yield and duration
through 2026-10-31. The expense field is a decimal fraction (`0.002` means `0.2%`) and
cannot be labeled gross or net. Generic yield is not SEC yield, distribution yield or
yield to maturity. Fund AUM is not client advisory AUM.

Gross/net expenses, waiver expiration, issuer/category/objective, declared fund benchmark,
turnover, SEC/distribution/yield-to-maturity semantics, sector/geographic look-through,
credit quality and average maturity remain explicitly unavailable where absent. Placeholder
fund constituents are not real holdings/exposures. Non-fund applicability differs from
missing fund-provider coverage and must have a distinct reason.

## Publication and real-data transition

Build all snapshots in a single versioned publication transaction, reject defects, retain
availability warnings, and promote the latest pointer only after the complete dataset
passes validation. Published source references, methods, assignments, metrics, fundamentals
and payloads are protected from mutation by database controls. A read-only API role cannot
perform schema changes, publication or refresh operations.

Latest ordering uses `(as_of, published_at, version)` with publication time recorded when
the complete dataset is published. An old same-as-of version cannot displace a later
correction or methodology publication merely because an operator retries it. Historical
publication and explicit no-promotion runs retain the prior latest pointer.

The operator refresh utility accepts a new source folder, validates/hashes before accepting
data, creates a new version for changes and preserves prior versions. Dry-run must not
write database records, including quarantine/audit rows, or change the latest pointer.
Updates use a complete source snapshot containing all nine required CSVs; arbitrary partial
files are not merged into accepted history. Repeating an identical refresh is idempotent.
Exact commands and execution evidence are maintained in SETUP.md and PROGRESS.md.

Provider adapters normalize into the same application-facing contracts. Real providers
must supply provenance, dates, classifications and missing coverage; they do not change
the app's research DTOs. Existing raw tables are intentionally constrained to synthetic
data, so real ingestion will require deliberate pipeline schema/provider work and licensing
verification. Current synthetic ingestion is not already a live market-data integration.

RIA-App retrieves pinned versions over HTTP and never reads pipeline tables. Application
readiness requires tested authentication, decimal/provenance/unavailable round trips,
screening, version selection and reproducible results from the published universe.
