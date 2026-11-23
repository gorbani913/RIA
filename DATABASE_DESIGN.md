# Database design

Status: source-import schema plus the current investment-research extension. Alembic
owns all tables and schema changes. The research implementation adds nine tables to the
13 source-import tables. Actual migration/publication evidence is in PROGRESS.md; the
application business tables described below remain future work.

## Ownership, migrations and roles

RIA-DataPipeline and RIA-App own isolated PostgreSQL 17 databases `ria_pipeline` and
`ria_app`, different users/credentials, distinct persistent volumes/networks and unique
Compose projects. Existing old RIA/Maestro containers and prior volumes remain excluded.
All schema changes use the owning solution's Alembic revisions and clean/upgrade tests.
Destructive changes require explicit authorization and a verified recovery plan.

Migration/import/publication credentials belong to controlled operator processes. The
pipeline HTTP API uses a separate read-only role and URL; it must not own protected tables
or hold superuser/BYPASSRLS/DDL rights. RIA-App receives the market service URL/key, never
pipeline DB credentials. App runtime tenant roles and RLS are a later application gate.

## Source-import tables

| Table | Keys/invariants | Purpose |
| --- | --- | --- |
| `ingestion_batches` | SHA-256 contract/manifest identity; synthetic classification | Idempotent accepted source versions |
| `source_files` | Batch/path; SHA-256, size, row count and schema | Immutable original-file audit evidence |
| `securities` | Batch/security ID; USD and synthetic constraints | Canonical fictional reference universe |
| `provider_identifiers` | Batch/security/provider/type/effective start | Dated provider identifiers |
| `daily_prices` | Batch/security/date; positive OHLC relationships/volume | Unadjusted source OHLCV |
| `daily_returns` | Batch/security/date; nullable initial return, positive index | Source total returns/methodology/index |
| `corporate_actions` | Batch/security/ex-date/type; cash/nonnegative/no unsupported split | Source distributions |
| `fundamentals_monthly` | Batch/security/as-of; exact numeric source values | Generic synthetic expense/AUM/yield/duration |
| `fund_holdings_sample` | Batch/fund/as-of/fictional constituent | Placeholder source holdings, not client holdings |
| `source_model_portfolios` | Batch/model/security | Example target allocations, not approved application models |
| `risk_free_daily` | Batch/date | Synthetic annual effective rate observations |
| `trading_calendar` | Batch/date; synthetic calendar classification | Derived weekday sessions, not exchange calendar |
| `quarantine_reports` | UUID, manifest hash, classification, quality report | Rejected-input evidence outside accepted financial rows |

Source IDs are batch-qualified so a correction creates a new source version without
rewriting old data. Import contract/schema versions contribute to identity in addition
to file bytes. Original RIA-Data files are never altered. NUMERIC representability is
validated before storage; no database rounding silently changes accepted values.

## Research and publication tables

| Table | Keys/invariants | Purpose |
| --- | --- | --- |
| `calculation_methodologies` | Version; JSON definition and creation timestamp | Versioned financial conventions/configuration |
| `research_datasets` | Content-derived ID; source batch/as-of/method/policy/calendar; draft/published status | Complete immutable publication identity and manifest |
| `research_snapshots` | Dataset/security; typed screening fields and JSON profile | Application-ready security profile/provenance/quality |
| `research_metrics` | Dataset/security/metric; exact NUMERIC value or explicit reason; period/count/unit | Queryable finite performance/risk/relative results |
| `research_series` | Dataset/security/kind; dated JSON points | Daily/weekly/monthly/year/rolling history |
| `research_fundamentals` | Dataset/security/field; numeric/text value, dates, status/reason/source/unit | Effective-dated available and unavailable attributes |
| `research_benchmark_assignments` | Dataset/security; benchmark ID, policy, dates, rationale/status | Reproducible disclosed development comparisons |
| `research_aliases` | Alias name to published dataset, timestamp | Atomic nonregressing latest selection |
| `research_publication_events` | UUID, dataset/action/details/timestamp | Append-only publication/promotion audit history |

Research metrics use unbounded NUMERIC to preserve the calculator's canonical finite
statistical strings exactly. Available rows have value and no unavailable reason;
unavailable rows have null value and a reason. No unknown fundamental becomes zero.
The snapshot carries common classification, source, observation/calculation dates,
methodology, calendar and policy; attribute-specific dates/source remain available.

Published payloads, their normalized children, referenced methods and raw source versions
are immutable under database guards. Direct INSERT/UPDATE/DELETE paths must be covered,
not only service setters. A complete dataset is constructed transactionally, validated,
then published; partial drafts cannot be read through the API. Latest promotion is atomic
and cannot regress `(as_of, published_at, version)`. Retrying an old same-as-of version
cannot replace a newer correction. Historical versions remain addressable after a refresh.

The development benchmark policy matches exact synthetic asset class to existing proxies,
records its rationale/effective date and labels proxy self-comparisons. Missing mappings
remain unavailable; these assignments are not approved adviser benchmark governance.
All 100 securities require contract-shaped snapshots, even when individual fields lack
provider/history/benchmark coverage. Calculation defects block the publication transaction.

A provider adapter normalizes into this stable publication contract. Current raw tables
intentionally constrain synthetic content; introducing real sources requires deliberate
pipeline persistence/schema and licensing work. The application HTTP contract remains
provider-independent. No real provider, custody data or live trading is enabled here.

## Application database

Tenant-owned tables carry `tenant_id NOT NULL`. Use composite foreign keys such as
`(tenant_id, client_id)` to prevent a same-database cross-tenant relationship even if a
service omits a filter. IDs alone are not authorization evidence.

| Group | Proposed entities | Key invariants |
| --- | --- | --- |
| Identity | firms, users, memberships, role grants | Verified subject; active tenant membership |
| Client records | households, clients, profiles, profile revisions, reviews | Tenant/object ownership; profile history |
| Accounts | accounts, positions, cash balances, transactions, valuation snapshots | Decimal quantities/money; explicit currency/as-of/source |
| Suitability | questionnaire versions, answers, assessments, overrides, approvals | Separate tolerance/capacity; justified human decision |
| Models | model definitions, versions, allocations, assignments | Exact Decimal weight total 1; immutable approval |
| Benchmarks | benchmark definitions, versions, constituents, assignments | Effective dates, methodology, approved immutable versions |
| Rebalancing | proposals, proposed trades, constraints, approvals, history | Recommendation-only; price freshness controls |
| Reports | report requests, input snapshots, artifacts, permissions | Tenant access; reproducible inputs/calculation versions |
| Communication | conversations, participants, messages, read receipts | Participant authorization and retention policy |
| Audit | append-only audit events | Actor, tenant, action, object, time, correlation and revision |

Market-data references store canonical IDs and immutable dataset versions, not foreign
keys into the pipeline database. Provider holdings samples never populate client positions.
Valuation snapshots capture price/currency, quantity, cash, source, classification and time.

## Enforcement design

RLS policies apply both `USING` and `WITH CHECK` to tenant data. Establish verified tenant
context transaction-locally; clear it through transaction/pool boundaries. Use FORCE ROW
LEVEL SECURITY and a runtime role without ownership, superuser or BYPASSRLS privileges.
Administrative cross-tenant operations require separately audited authorization.

Approved financial definitions and children require database enforcement against UPDATE,
DELETE and mutation through alternate write paths. A controlled approval transaction checks
allocation totals, constituent validity and effective dates, then freezes the version.
Use triggers where cross-row invariants require them; service checks alone are insufficient.

## Investment research extensions

Normalize effective-dated security classifications, fund profiles, fundamentals, expenses,
holdings/exposures and benchmark assignments. Separate source-supplied values from calculated
analytics. Each observation records source, classification, effective/observation date,
ingestion/calculation timestamp, methodology version, dataset version and quality status.
Preserve corrections as revisions; never infer missing fundamentals from prices.

Security analytics and rolling analytics use a metric-definition/version registry with
window, frequency, minimum observations, risk-free source and benchmark version. Store
availability status and reason separately from value: missing/unsupported/insufficient history
differs from calculation failure. Snapshot keys pin security, dataset, methodology, as-of and
benchmark/fundamental revisions, making batch/incremental refresh idempotent and reproducible.

Store monetary inputs at sufficient NUMERIC precision; define currency-specific rounding
only at documented posting/display boundaries. Never sum mixed currencies without an
explicit versioned FX source. Model weight totals use exact Decimal equality, not epsilon.
Migration and runtime-role integration tests must demonstrate every enforcement claim.
