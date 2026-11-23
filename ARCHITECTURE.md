# Architecture

Status: architecture design with a limited authorized foundation extension: isolated
PostgreSQL 17 development databases, initial Alembic migrations and validated synthetic
CSV import. Production identity, tenant isolation, research analytics and reporting remain
unimplemented. Execution evidence and exact migration/import results belong in `PROGRESS.md`.

## Solution boundaries

| Directory | Responsibility | Deployment boundary |
| --- | --- | --- |
| `RIA-Data` | Original synthetic development inputs; immutable evidence | None |
| `RIA-DataPipeline` | Provider adapters, validation, market-data storage and publication | Independent Python package, API, image, database and credentials |
| `RIA-App/backend` | Firm/client workflows, accounts, portfolios and quantitative application services | Independent Python package, API, image and application database |
| `RIA-App/frontend` | Future Next.js/React/TypeScript adviser, client and administration interfaces | Application frontend, introduced with working API workflows |

Both solutions begin as modular monoliths. FastAPI/Python avoids duplicating financial
logic across languages. PostgreSQL is the intended production database. Redis, queues,
microservices and custodian integrations require a demonstrated need before adoption.

The application consumes versioned market-data HTTP contracts. It must never query the
pipeline database. Separate PostgreSQL instances in local Compose make that boundary
visible; a production cluster may host separate databases with separately authorized roles.
Do not introduce cross-database foreign keys, shared ORM models or shared private tables.

## Phase 0 runtime

Foundation APIs expose process health and their OpenAPI description. Initial migrations
and synthetic import extend infrastructure; research APIs remain pending. A successful
health response proves the API process responds; it does not prove database connectivity,
market-data freshness or readiness for tenant traffic. Business endpoints stay absent
until authentication, authorization and integration tests accompany them. Compose is
development infrastructure, not a production deployment configuration.

## Intended modules

Pipeline modules: security master; provider adapters; ingestion batches; quality and
quarantine; corporate actions and returns; publication; read-only API; operational history.
An adapter normalizes provider output without erasing original values or provenance.
Publication is a deliberate, transactional state change after all mandatory quality gates.

Application modules: identity and tenant membership; clients and households; accounts and
transactions; suitability review; versioned models and benchmarks; valuation and analytics;
recommendation-only rebalancing; reporting; messaging and audit. Module services own writes.
Background work must carry a verified tenant scope and an idempotency key.

## Data and calculation flow

1. Hash every original file and record its classification and source.
2. Stage a batch; validate schemas, keys, references, dates, numeric values and financial identities.
3. Preserve rejected observations and findings in quarantine; never silently repair records.
4. Persist normalized accepted data transactionally and publish an immutable dataset version.
5. Retrieve a specific published version through the market-data API.
6. Value actual account holdings with timestamped validated prices and calculate reproducible outputs.
7. Save report/rebalance inputs, versions, approvals and audit events before exposing results.

Money, prices, quantities, fees and allocation weights use Decimal and database NUMERIC.
API decimal values are strings. Statistical arrays may use finite floating-point values
under an explicit methodology after conversion; they never determine ledger amounts or
whether allocation weights equal exactly one.

## Financial provenance and governance

Keep synthetic, hypothetical, backtested and actual performance distinct throughout storage,
API responses, UI and exports. A synthetic price used to value manually entered accounts
cannot produce a claim of actual investment performance. Fund-provider AUM and model
notional values are not advisory client AUM. Client AUM requires actual holdings, cash,
ownership scope, valuation timestamps and a documented aggregation convention.

Source dates are observations on a synthetic weekday calendar. They do not establish an
exchange trading calendar. No live execution or custody synchronization exists. Alpha
Vantage is a future market-data adapter; redistribution/licensing and category coverage
must be verified before commercial integration.

## Cross-cutting controls

Tenant authorization is derived from a verified identity plus server-side membership and
object ownership, with PostgreSQL RLS as defense in depth. Production app roles must not
own protected tables or have BYPASSRLS. Approved model/benchmark versions are immutable.
Operational logs exclude credentials and client message contents; append-only audit events
record access-sensitive state changes and correlation identifiers.

The Investment Analytics and Research Layer belongs inside `RIA-DataPipeline`, not a
third solution. Its required sequence is ingestion/validation, canonical security master,
prices/total returns, performance, risk, governed benchmark comparisons, effective-dated
fundamentals/providers, reproducible snapshots, research/screening APIs, then the application
research interface. The DataPipeline foundation is not complete until RIA-App can retrieve
validated, reproducible investment-ready security analytics. `METRIC_COVERAGE.md` distinguishes
currently available source inputs from missing data and unimplemented calculations.

See `API_CONTRACTS.md`, `DATABASE_DESIGN.md`, `SECURITY_MODEL.md` and `TESTING.md`.

## Unresolved production decisions

Identity provider and MFA/session policy; hosting region and availability target; retention
and recovery objectives; firm/client identity provisioning; real market-data licensing;
custodian access; report rendering/storage; and independently reviewed regulatory controls
remain open. None blocks a health-only foundation, but each must be resolved before its
dependent feature is released.

## Implemented research flow

A selected full CSV snapshot becomes an immutable source batch. The provider input
boundary loads canonical Decimal observations and reconciles stored prices/actions/returns.
The pure analytics module produces 33 metric records and five dated series kinds.
Publication normalizes availability/effective-dated fundamentals and development benchmark
assignments, atomically freezes all records and their source evidence, then advances a
nonregressing latest alias. A read-only API role serves only published versions. The app
consumes those over authenticated HTTP and pins a version for consistent screens/reports.
The API network does not connect either PostgreSQL service to the other solution.

Real provider introduction changes ingestion/normalization and deliberately migrates
synthetic-only source constraints; it does not require the app to query different tables
or know a vendor brand. No production provider adapter/licensing is asserted yet.
