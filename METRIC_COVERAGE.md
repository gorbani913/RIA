# Investment analytics and research coverage

The research milestone implements calculator, versioned publication and authenticated
API contracts for application development. This matrix describes coverage and semantics;
PROGRESS.md records the actual published dataset, counts, deployment and executed tests.
All current inputs/results are SYNTHETIC_DEVELOPMENT_ONLY. A completed contract contains
every declared key with a validated value or an explicit unavailable reason, never invented
fundamentals or substituted zero values.

## Source evidence

The immutable package contains 100 securities: 40 ETFs, 30 mutual funds, 20 equities and 10
benchmark proxies. There are 261,000 price and 261,000 total-return observations, 4,200
cash distributions, 8,400 monthly fundamental rows, 700 placeholder fund holdings, 6 model
allocation rows, 2,610 synthetic risk-free observations and 100 provider identifiers.
Exact schemas, hashes, missing values and quality findings are in DATA_INVENTORY.md,
DATA_DICTIONARY.md and RIA-DataPipeline/docs/data-quality.json.

Daily coverage is 2016-11-21 through 2026-11-20 on a synthetic weekday calendar including
exchange holidays. Each security has 2,610 prices and 2,609 calculable daily total returns;
the initial blank return is intentional. Calendar identity and actual periods are exposed.
The date range lacks a strict trailing ten-year boundary. Source prices, returns, rates,
fund AUM, expense attributes and holdings are fabricated, not historical market evidence.

## Performance outputs

| Requirement | Contract output | Coverage |
| --- | --- | --- |
| Daily simple price return | `daily_price_return` | Calculated from consecutive unadjusted closes; first observation unavailable |
| Daily total return | `daily_total_return` | Validated source return including cash distributions; first unavailable |
| Cumulative total-return index | `total_return_index` | Validated source index, initial 100 |
| Weekly/monthly returns | `series.weekly`, `series.monthly` | Dated endpoint-index returns with partial-period indicators |
| MTD/QTD/YTD | `mtd`, `qtd`, `ytd` | Available when prior period-boundary valuation and complete interval exist |
| Trailing 1/3/6 months | `trailing_1m`, `trailing_3m`, `trailing_6m` | Calendar-month boundaries and actual measurement dates |
| Trailing 1 year | `trailing_1y` | Full anniversary boundary required |
| Trailing 3/5 year annualized | `trailing_3y_annualized`, `trailing_5y_annualized` | Full history; ACT/365.25 annualization |
| Trailing 10 year annualized | `trailing_10y_annualized` | Unavailable at source end: insufficient strict ten-year history |
| Since-inception | `since_inception_return`, `since_inception_annualized` | Available from stated synthetic inception with complete history |
| Calendar-year returns | `series.calendar_year` | Full interior years; 2016 and 2026 are partial |
| Rolling return | `series.rolling[].total_return` | Full 63/126/252-observation windows |

These are security-level synthetic returns, without client cash flows or advisory fees.
Total returns and price returns retain separate labels. Historical observations beyond a
published dataset as-of are excluded even if later data exist in its source batch.

## Risk outputs

| Requirement | Contract output | Coverage |
| --- | --- | --- |
| Annualized standard deviation | `volatility` | Complete summary window with minimum 252 returns; sample ddof=1, annualization 252 |
| Sharpe ratio | `sharpe_ratio` | Aligned synthetic risk-free rates required; zero excess variance unavailable |
| Sortino ratio | `sortino_ratio` | Daily risk-free downside target; zero downside deviation unavailable |
| Downside deviation | `downside_deviation` | All-observation denominator, aligned risk-free target |
| Maximum drawdown | `max_drawdown` | Complete wealth path including starting valuation |
| Historical VaR | `value_at_risk_95` | One-day 95% linear empirical loss quantile |
| Conditional VaR/ES | `expected_shortfall_95` | Mean empirical losses>=VaR, ties included |
| Rolling volatility | `series.rolling[].volatility` | Full 63/126/252-return windows; separate full-window minima |
| Rolling beta/R-squared | `series.rolling[].beta`, `series.rolling[].r_squared` | Complete aligned benchmark windows required |

No risk-free zero-fill, missing-session compression or non-finite publication is allowed.
Zero volatility/tracking error is a valid measured value; a ratio with a zero denominator
is unavailable with its reason. See RESEARCH_METHODOLOGY.md for exact formulas and oracles.

## Benchmark and relative outputs

The development policy `synthetic_asset_class_v1` selects an existing same-asset-class
proxy, persists rationale/effective dates, and labels self-comparisons. It is not an
approved advisory benchmark or suitability decision. Matching coverage is 88/100 securities,
including 10 proxy self-comparisons. Emerging Markets and US Aggregate Bonds each lack a
same-class proxy for 6 securities; their relative outputs remain unavailable under this policy.

| Requirement | Contract output | Coverage |
| --- | --- | --- |
| Beta | `beta` | Raw-return covariance/benchmark variance; nonzero benchmark variance |
| R-squared | `r_squared` | Raw-return Pearson correlation squared |
| Benchmark correlation | `correlation` | Complete aligned dates and nonconstant series |
| Jensen's alpha | `jensens_alpha` | Daily excess-return regression intercept*252; aligned risk-free required |
| Tracking error | `tracking_error` | Annualized sample standard deviation of active returns |
| Information ratio | `information_ratio` | Annualized active mean/standard deviation; proxy self-comparison denominator is zero and unavailable |
| Excess return | `excess_return` | Difference of cumulative security/benchmark total returns |
| Relative cumulative wealth | `relative_wealth` | Ratio of normalized cumulative wealth |
| Relative maximum drawdown | `relative_max_drawdown` | Drawdown of relative wealth, including initial 1 |
| Upside/downside capture | `upside_capture`, `downside_capture` | Daily benchmark-positive/negative subsets; annualized geometric ratio; no eligible subset/zero denominator unavailable |

Version, benchmark ID, rationale, period, method and observation count accompany outputs.
Missing benchmark coverage is distinct from a failed calculation and has no arbitrary fallback.

## Fund fundamentals and exposures

Seventy funds have generic synthetic monthly expense/AUM/yield/duration attributes through
2026-10-31. Select only the latest observation on/before as-of; retain its date/source,
classification and stale flag (90-day development threshold). Never relabel semantics.

| Requested field | Current output availability |
| --- | --- |
| Generic expense ratio | `expense_ratio_decimal`: synthetic fraction available for 70 funds; 0.002 means 0.2% |
| Gross expense ratio | `gross_expense_ratio`: unavailable; provider/disclosure required |
| Net expense ratio | `net_expense_ratio`: unavailable; provider/disclosure required |
| Expense waiver expiration | Unavailable; provider/disclosure required |
| Fund AUM | `aum_usd`: synthetic fund attribute; never client advisory AUM |
| Fund inception | Synthetic date available; not independently sourced real fund inception |
| Issuer/category/investment objective | Unavailable; external provider/taxonomy/disclosure required |
| Declared fund benchmark | Unavailable; development comparison is not a provider declaration |
| Distribution/SEC yield | Unavailable as defined fields; generic synthetic yield is not equivalent |
| Portfolio turnover | Unavailable; provider/disclosure required |
| Fund holdings | Placeholder source constituents; unavailable as real investment exposures |
| Sector/geographic exposure | Unavailable; real dated classifications/look-through required |
| Asset-class look-through exposure | Unavailable; security asset class is not constituent exposure |
| Credit quality | Unavailable; real dated rating/exposure source required |
| Duration | Generic synthetic `duration_years` available; actual methodology/type unspecified |
| Yield to maturity / average maturity | Unavailable; provider/disclosure required |
| Generic source yield | `synthetic_yield_percent`: available in percentage points; not SEC/distribution/YTM |

Non-fund applicability has a distinct reason from missing fund-provider coverage. Absent
fields are represented as unavailable records rather than omitted or filled. Source
placeholder holdings/model weights are not client positions. Optional fabricated fixtures
must remain separate from future sourced fundamentals.

## Application-facing delivery

| Capability | Research milestone contract |
| --- | --- |
| Canonical security/provider identity | Source batch-qualified canonical IDs and effective-dated identifiers |
| Reproducible snapshots | Dataset/source/as-of/method/policy/calendar identity; immutable publication |
| Historical analytics | Daily/weekly/monthly/year/rolling series via bounded history API |
| Search/profile/metrics/fundamentals | Authenticated versioned read-only API; explicit missing fields/provenance |
| Screening | Numeric filters/sorts for available expense, return, volatility, Sharpe, beta, R-squared, drawdown and AUM |
| Category screening | Accepted contract field; absent category never satisfies a requested category |
| Data quality/freshness | Snapshot warnings, coverage, measurement dates and stale fundamentals |
| Batch/refresh | Controlled operator utility, dry-run validation, append-only versions, idempotency and nonregressing latest |
| RIA-App integration | Independent HTTP client with version pinning, decimal/provenance validation and bounded transport |
| Real-data replacement | Stable HTTP/input-provider boundaries; actual provider/licensing/schema work remains required |

No third solution is introduced. The API is read-only; application service credentials cannot
publish or update data. The operator utility preserves original files and earlier versions.
Exact routes, query parameters, response metadata and consumer behavior are in API_CONTRACTS.md.
Actual migration/publication/HTTP retrieval evidence belongs in PROGRESS.md and test receipts.

## Application development still requiring client data

The research dataset supplies security analytics, not actual client portfolios. Account market
value/allocation/concentration/drift need actual or separately labeled synthetic account
positions and cash. Portfolio return needs valuations/flows/fees; covariance-based portfolio
risk needs aligned return series and portfolio weights. Missing expense/exposure coverage
must remain explicit in weighted statistics, never zero. Proposed trades require account
holdings/cash, constraints, validated fresh prices and adviser approval; recommendation-only.

The adviser research frontend and model-edit workflows require the subsequent authenticated
application foundation. No tenant/client authorization, live custody synchronization, trading,
actual investment performance or regulatory certification is implied by research readiness.
