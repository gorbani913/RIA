# API contracts

The investment research milestone introduces a read-only, versioned market-data API and
an independent RIA-App HTTP consumer. OpenAPI from the running service and executable
contract tests define available routes; PROGRESS.md records actual publication and tests.
Tenant business APIs and the research frontend remain a later application milestone.
Market-data endpoints do not authorize client-record access.

## Boundary, authentication and version selection

RIA-App consumes `/api/v1` over HTTP. It never imports pipeline ORM models or queries its
private tables. Requests require `X-API-Key`, configured for server-side services through
ignored environment settings. Never put this key in a browser bundle, query string,
repository or log. The pipeline API uses a separate read-only database URL/role, not
migration/publication credentials.

Missing server key/database configuration returns 503; missing/incorrect service credentials
return 401. `/health/live` remains unauthenticated process liveness, not database/research
readiness. Service credentials are not tenant identity or client-record authorization.

Financial routes accept `dataset_version`, default `latest`, resolving one published version
before reading. Responses expose the immutable resolved ID. Unknown/unpublished versions
return 404. Resolve a version once and pin related requests; independent latest calls could
span a refresh. The application client pins its first resolved version until explicit refresh.

Money, prices, rates, quantities, weights and statistical metric values are decimal strings.
Dates are ISO 8601 and timestamps retain UTC timezone information. Missing values are null
plus availability reason. Classification is explicit, never inferred from a symbol.

## Response envelope and metric shape

Version-scoped financial responses contain:

| Field | Meaning |
| --- | --- |
| `api_version` | Wire schema `1.0`; incompatible changes need a new major API |
| `dataset_version` | Resolved immutable research version |
| `classification` | `SYNTHETIC_DEVELOPMENT_ONLY` for current data |
| `as_of` | Observation cutoff, separate from calculation/publication timestamps |
| `methodology_version` | `security_research_v1` calculation definition |
| `benchmark_policy_version` | Explicit development comparison policy |
| `calendar_id` | Synthetic weekday identity, not an exchange calendar |
| `published_at` | UTC publication timestamp |
| `source` | Provenance |
| `data` | Endpoint object or array |
| `next_offset` | Paginated responses: integer or null |

Metrics contain `value`, `status`, `reason`, `start_date`, `end_date`, `observations`, `unit`.
Available metrics have finite decimal-string values and no unavailable reason; unavailable
metrics have null value and a typed reason. Snapshot metadata supplies shared source,
classification, calculation timestamp, method, version, calendar and policy. Fundamental
attributes retain their own dated source/availability.

`GET /datasets` spans versions: top-level fields are `api_version`, `data`, `next_offset`;
each dataset row retains its own source/classification/version metadata. Different rows
must not be represented as sharing one enclosing dataset version.

## Research route contract

| Method and route | Capability |
| --- | --- |
| `GET /api/v1/datasets` | Published versions; bounded pagination |
| `GET /api/v1/datasets/{version}` | Metadata/manifest; version may be latest |
| `GET /api/v1/freshness` | Observation/publication dates and calendar |
| `GET /api/v1/securities` | Search, classifications and screening summary values |
| `GET /api/v1/securities/{security_id}` | Profile, metrics, fundamentals and quality; excludes large series |
| `GET /api/v1/securities/{security_id}/latest-price` | Validated available close, date and currency |
| `GET /api/v1/securities/{security_id}/prices` | Dated OHLCV history |
| `GET /api/v1/securities/{security_id}/returns` | Dated total returns/index; initial return may be unavailable |
| `GET /api/v1/securities/{security_id}/corporate-actions` | Dated source cash-distribution events |
| `GET /api/v1/securities/{security_id}/performance` | Daily, period, trailing and inception metrics |
| `GET /api/v1/securities/{security_id}/risk` | Volatility, Sharpe, Sortino, downside, drawdown, VaR, ES |
| `GET /api/v1/securities/{security_id}/benchmark` | Assignment, beta, R-squared, alpha and relative metrics |
| `GET /api/v1/securities/{security_id}/fundamentals` | Available and explicitly unavailable dated attributes |
| `GET /api/v1/securities/{security_id}/analytics/history` | Daily/weekly/monthly/year/rolling series |
| `GET /api/v1/benchmarks` | Existing synthetic proxy securities |
| `GET /api/v1/calendars/{calendar_id}/sessions` | Selected calendar sessions through dataset as-of |
| `GET /api/v1/screen` | Allowlisted numeric filtering/sorting of published snapshots |

History always clamps to the published dataset as-of, even when the source batch contains
later data or callers request later end dates. Fundamentals/metrics obey the same no-lookahead
rule. Unknown security/calendar IDs return 404 rather than an empty successful profile.

## Pagination, history and screening

Search accepts `q` (maximum 150 characters), `security_type`, `asset_class`, `limit` (1-100)
and nonnegative `offset`. Literal wildcard characters in q are escaped. Histories accept
`start_date`, `end_date`, `limit` (up to 1,000), `offset`; inverted dates return 422. Analytics
history adds `kind`: daily, weekly, monthly, calendar_year, rolling.

Screening accepts asset class/type/category and paired min/max bounds:

| Query suffix | Meaning |
| --- | --- |
| `expense_ratio` | Generic synthetic fraction, never gross/net |
| `return_1y` | Trailing one-year total return |
| `sharpe` | Sharpe ratio |
| `volatility` | Annualized volatility |
| `beta` | Benchmark beta |
| `r_squared` | R-squared constrained to [0,1] |
| `max_drawdown` | Drawdown fraction constrained to [-1,0] |
| `aum` | Synthetic provider fund AUM, never client advisory AUM |

Prefix suffixes with `min_`/`max_`. Values must be finite; inverted bounds return 422.
`sort_by` is allowlisted; `descending` controls direction. Numeric database ordering puts
nulls last with security ID as a tie-breaker, never lexical decimal-string ordering. Unavailable
values cannot satisfy numeric filters. Current category coverage is absent, so filtering
by category cannot manufacture matches. Repeat filters and pinned version with next_offset.
This bounded development universe uses offset pagination, not cursor pagination.

There are no ingestion/publication write routes. Operators use the controlled refresh
utility in SETUP.md; application service keys cannot initiate data changes.

## Independent consumer and errors

RIA-App's market-data client has no pipeline imports/database credentials. It validates
schema/classification/version agreement, preserves decimal/availability metadata, and pins
its first resolved dataset. Explicit latest refresh selects a new version. Malformed or
non-finite numeric values and unexpected classification/version changes are rejected.

Reserved structured `weights` attributes may become available as a list of records with
decimal-string `weight` fields or a mapping from exposure label to decimal-string weight.
The consumer validates finite strings while preserving partial, signed or leveraged
exposures; it does not assume long-only weights or a total of one. Current placeholder
fund holdings remain unavailable as real exposures. The profile's latest-price value is
validated even though it is a price object rather than a status-bearing metric.

Retries are bounded for safe reads and selected transient upstream/network failures,
never authentication failures. Timeout/response-size limits and redirect rejection prevent
unbounded reads and forwarding keys to another location. Keep URL/key settings server-side.

Domain/service failures use FastAPI `detail.code`, such as published_dataset_not_found,
security_not_found, invalid_service_credentials, invalid_date_bounds or
market_database_unavailable. Request validation uses standard FastAPI 422 detail. Responses
must not disclose stack traces or database credentials. Correlation IDs and production
rate-limit infrastructure are future controls, not implied by this document.

## Planned application business contracts

Before tenant/client workflows, validate OIDC identity plus active server-side membership,
role and object authorization. Header/path/body tenant IDs are never proof of access.
Firm admins manage their own firm, advisers assigned records, clients their authorized
household/accounts. Separate non-owner runtime roles/RLS require adversarial integration tests.

Future commands require validated schemas, concurrency/idempotency where appropriate and
trusted audit identity/tenant/time. Suitability/rebalance approvals are human actions.
No brokerage execution or live custody synchronization route exists.

## Verification gates

Test auth, version pinning, synthetic labels, finite decimal strings, unavailable values,
date bounds, pagination and numeric sorting. Real PostgreSQL tests must prove only published
versions are visible and the API role cannot write. Real HTTP tests must exercise the
independent app consumer. Actual publication/retrieval evidence is in PROGRESS.md; missing
provider coverage is separate from calculation defects.
