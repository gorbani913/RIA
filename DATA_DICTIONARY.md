# Source data dictionary

Observed CSV schemas, generated from the immutable synthetic package. All financial content is fabricated. Decimal fractions and percentage points are distinguished below.

## corporate_actions.csv

Discovery key: `security_id, ex_date, action_type`. This does not authorize production publication.

| Column | Type | Meaning |
|---|---|---|
| `security_id` | string | Canonical fictional security key; references securities.csv. |
| `ex_date` | ISO date | Synthetic cash distribution ex-date. |
| `action_type` | string | CASH_DISTRIBUTION in this package; splits are not represented. |
| `cash_amount_per_share` | Decimal | Nonnegative synthetic cash distribution, USD per share, 8 decimals. |
| `currency` | string | ISO currency code; this package supports USD only. |
| `split_ratio` | Decimal | New shares / old shares; 1.0 means no split; other values require a new contract. |

## daily_prices.csv

Discovery key: `security_id, date`. This does not authorize production publication.

| Column | Type | Meaning |
|---|---|---|
| `security_id` | string | Canonical fictional security key; references securities.csv. |
| `date` | ISO date | Observation date on the synthetic Monday-Friday calendar. |
| `open` | Decimal | Unadjusted synthetic opening price, USD per share, serialized to 6 decimals. |
| `high` | Decimal | Unadjusted synthetic session high, USD per share. |
| `low` | Decimal | Unadjusted synthetic session low, USD per share. |
| `close` | Decimal | Unadjusted synthetic closing price, USD per share; distributions reduce price. |
| `volume` | integer | Nonnegative integer synthetic trading volume in shares. |
| `currency` | string | ISO currency code; this package supports USD only. |
| `source` | string | Source provenance, SYNTHETIC in this package. |

## daily_total_returns.csv

Discovery key: `security_id, date`. This does not authorize production publication.

| Column | Type | Meaning |
|---|---|---|
| `security_id` | string | Canonical fictional security key; references securities.csv. |
| `date` | ISO date | Observation date on the synthetic Monday-Friday calendar. |
| `daily_total_return` | Decimal | Decimal simple total return; blank on each security's first observation. |
| `total_return_index` | Decimal | Synthetic cumulative wealth index, initial level 100; serialized to 8 decimals. |
| `methodology` | string | Return calculation version, synthetic_total_return_v1. |

## fund_holdings_sample.csv

Discovery key: `security_id, as_of_date, constituent_id`. This does not authorize production publication.

| Column | Type | Meaning |
|---|---|---|
| `security_id` | string | Canonical fictional security key; references securities.csv. |
| `as_of_date` | ISO date | Snapshot date, YYYY-MM-DD; monthly fundamentals use calendar month ends. |
| `constituent_id` | string | Fictional SYNHOLD constituent, outside the security master. |
| `weight` | Decimal | Placeholder constituent weight as a fraction; source rounding tolerance 1e-9. |

## fundamentals_monthly.csv

Discovery key: `security_id, as_of_date`. This does not authorize production publication.

| Column | Type | Meaning |
|---|---|---|
| `security_id` | string | Canonical fictional security key; references securities.csv. |
| `as_of_date` | ISO date | Snapshot date, YYYY-MM-DD; monthly fundamentals use calendar month ends. |
| `expense_ratio_decimal` | Decimal | Annual fund expense fraction; 0.002 means 0.2%. |
| `aum_usd` | Decimal | Fabricated fund attribute in USD; never client AUM. |
| `asset_class` | string | Synthetic asset classification; not an independently verified exposure. |
| `yield_percent` | Decimal | Artificial yield in percentage points; 1.5 means 1.5%. |
| `duration_years` | Decimal | Artificial duration in years; no economic consistency guarantee. |

## model_portfolios.csv

Discovery key: `portfolio_id, security_id`. This does not authorize production publication.

| Column | Type | Meaning |
|---|---|---|
| `portfolio_id` | string | Example model identifier; distinct from actual client accounts. |
| `security_id` | string | Canonical fictional security key; references securities.csv. |
| `target_weight` | Decimal | Example model fraction, validated to sum exactly to Decimal(1). |

## risk_free_daily.csv

Discovery key: `date`. This does not authorize production publication.

| Column | Type | Meaning |
|---|---|---|
| `date` | ISO date | Observation date on the synthetic Monday-Friday calendar. |
| `annualized_risk_free_rate_decimal` | Decimal | Fabricated annualized decimal rate; no production use. |
| `source` | string | Source provenance, SYNTHETIC in this package. |

## securities.csv

Discovery key: `security_id`. This does not authorize production publication.

| Column | Type | Meaning |
|---|---|---|
| `security_id` | string | Canonical fictional security key; references securities.csv. |
| `symbol` | string | Fictional display symbol; never a live market identifier. |
| `name` | string | Fictional instrument name. |
| `security_type` | string | Observed category: ETF, Mutual Fund, Equity, Benchmark Proxy. |
| `asset_class` | string | Synthetic asset classification; not an independently verified exposure. |
| `currency` | string | ISO currency code; this package supports USD only. |
| `inception_date` | ISO date | Synthetic inception date, YYYY-MM-DD. |
| `exchange` | string | SIMULATED venue in this package. |
| `is_synthetic` | literal True | Must be literal True; provenance classification. |

## security_identifiers.csv

Discovery key: `security_id, provider, identifier_type, valid_from`. This does not authorize production publication.

| Column | Type | Meaning |
|---|---|---|
| `security_id` | string | Canonical fictional security key; references securities.csv. |
| `provider` | string | Synthetic provider identifier. |
| `identifier_type` | string | Provider identifier category (SYMBOL in this package). |
| `identifier` | string | Provider-specific fictional instrument identifier. |
| `valid_from` | ISO date | Inclusive identifier effective start, YYYY-MM-DD. |
| `valid_to` | ISO date | Identifier effective end; blank means open-ended. Endpoint convention unresolved. |

## Non-CSV sources

`README.md` documents provenance and financial conventions. `starter_analytics.py` is preserved source code, inventoried and hashed without execution. Its pandas/NumPy calculations are historical examples, not the validated application engine.

## Interface boundary

These are source-file schemas, not a stable application API. Phase 1 must stage, validate and explicitly publish versioned datasets. RIA-App must consume the pipeline's versioned API, never source CSVs or pipeline database tables.
