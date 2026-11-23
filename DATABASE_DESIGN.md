# Database design

Status: logical design, with initial Alembic migrations and validated synthetic CSV import
authorized as a limited foundation extension. The tables below describe the complete target
model, not a claim that all are implemented. `PROGRESS.md` and each solution's migrations
record actual applied schema/import evidence. Production tenant and research schemas remain pending.

## Ownership and migrations

The pipeline and application own isolated PostgreSQL 17 databases `ria_pipeline` and
`ria_app`, separate users/credentials, new project/container names and distinct volumes.
Existing `ria-postgres`, Maestro containers and all prior volumes must remain untouched.
Alembic revisions
will be maintained independently under each solution's migration directory. All schema
changes must pass clean-database upgrades and upgrade-from-previous-version tests.
Destructive migrations require explicit authorization and a verified recovery plan.
Production runtime roles cannot run DDL; migrations use separately managed credentials.

## Pipeline database

| Entity | Keys and constraints | Purpose |
| --- | --- | --- |
| `data_sources` | Unique provider/source code | Classification, source, licensing metadata |
| `securities` | Canonical ID; instrument/currency constraints | Reference identity and lifecycle |
| `provider_identifiers` | Security FK; effective range; no conflicting mappings | Provider and identifier history |
| `ingestion_batches` | UUID; input SHA-256; provider/config version; state | Idempotency, retries and provenance |
| `staged_observations` | Batch/source-row identity | Original parsed values and rejection evidence |
| `quality_findings` | Batch FK; rule version; severity; source location | Blocking errors and warnings |
| `daily_prices` | Dataset/security/date; OHLCV validity | Unadjusted prices, separately labeled adjusted fields |
| `daily_returns` | Dataset/security/date/methodology | Simple/total returns and quality metadata |
| `corporate_actions` | Source event identity plus revision | Ex-date, type, currency, cash/split conventions |
| `trading_calendars` / `calendar_sessions` | Calendar/version/date | Versioned synthetic or exchange session definitions |
| `dataset_versions` | UUID; manifest hash; immutable published payload | Reproduction and correction lineage |
| `publication_events` | Dataset FK; actor/time/state | Approved publication/revocation history |

Uniqueness includes dataset/version where revisions are retained. A correction creates
a new revision and dataset; it does not overwrite published financial evidence. A batch
identity must include provider/configuration/schema versions as well as bytes so changed
methodology cannot be mistaken for a duplicate import. Publish only when mandatory
findings are resolved; preserve rejected batches and observations under the retention policy.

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
