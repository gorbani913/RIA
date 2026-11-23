# Testing and verification

Test execution results belong in `PROGRESS.md` and CI receipts. This document defines
coverage and evidence requirements; it does not claim checks have passed.

## Phase 0 checks

- Discovery scans every original file without modifying it; compare SHA-256 manifests before and after.
- Validate actual CSV schemas, required fields, keys, references, classification, calendar/date coverage,
  OHLCV, finite values, corporate actions, model/holding weights and price/return/index identities.
- Use independent Decimal calculations and documented tolerances derived from stored precision.
- Corrupt temporary fixtures to demonstrate detection of duplicates, missing records, invalid values
  and reconciliation failures; never corrupt original `RIA-Data` files.
- Exercise foundation health responses and verify they expose no client data or credentials.
- Run formatting, lint, type checks and Python tests independently for both solution packages.
- Build both images; start development Compose; wait for PostgreSQL and APIs; smoke-test each API.
- Inspect generated OpenAPI contracts and ensure the foundation does not imply business features exist.
- Validate CI workflow definitions and record remote CI results separately from local results.

Use repository README and each solution's package configuration for exact executable
commands. Discovery is expected to be runnable with the Python standard library. Test
fixtures must be deterministic, labeled synthetic and small enough for frequent execution.

## Financial reconciliation conventions

The current source contract uses unadjusted close and cash distributions on ex-date:
`total_return[t] = (close[t] + distribution[t]) / close[t-1] - 1`.
The first return has no preceding price and may be blank. Index recursion uses the supplied
daily return and previous index. Report maximum errors, number of comparisons, tolerances
and failures; a passing tolerance must not conceal missing comparisons or duplicate joins.
Current source actions must be inspected before assuming split support. The source weekday
calendar does not justify comparisons to exchange holidays.

Later calculations must state start/end valuation timing, external cash flows, fees,
dividend reinvestment, missing data, annualization sessions, currency and rounding.
Test hand-calculated examples plus a separately implemented oracle. Verify time-weighted
subperiod linking, cash-flow signs/timing for money-weighted results, drawdown and benchmark
alignment. Undefined metrics return explicit unavailable reasons. Tax-lot and custodian
coverage must not be claimed without underlying data and tests.

## Required later database checks

Use real PostgreSQL integration tests, not SQLite substitutes for PostgreSQL invariants.
Test migration from empty and previous schemas, transactional rollback, idempotent ingestion,
quarantine, concurrent publication and immutable approved versions including direct SQL.
For tenant isolation, seed two firms and multiple clients; attempt cross-tenant reads,
writes, relationship creation, guessed IDs, list/search leakage, downloads and jobs.
Exercise missing/forged tenant context and connection reuse under the non-owner runtime role.

The authorized extension includes initial migrations, validated synthetic import and
independent PostgreSQL 17 integration tests. Verify both separate databases and runtime
users, migration heads, rollback/idempotency and imported values against original sources.
Record exact executed tests in `PROGRESS.md`; an empty directory is not a migration test.
Do not alter old containers or volumes during verification.

## Added research acceptance

Every core metric requires deterministic hand-calculated examples and an independent
oracle. Cover short/missing history, zero volatility, negative returns, benchmark
misalignment, distributions/splits, non-trading days, corrections, stale fundamentals
and unsupported metrics. Null plus a reason is required for invalid/undefined/unavailable
results; missing risk-free rates or fund expenses cannot become zero. Test covariance-based
portfolio risk, not weighted averages of standalone volatilities. Compare per-metric
provenance and periods through snapshots, research APIs and the application consumer.
The pipeline foundation remains incomplete until that end-to-end analytics retrieval works.

## Frontend and release checks

When the frontend exists, require TypeScript, lint, formatting, component tests, production
build and critical end-to-end tests against working APIs. Verify responsive navigation,
keyboard accessibility, empty/loading/error states, synthetic labels and stale-data displays.
Include screenshots in UI PRs. No disconnected mock dashboard satisfies integration coverage.

## CI and release evidence

Pipeline CI should evolve to formatting/lint/types, unit/financial tests, PostgreSQL
integration, migrations, image builds and dependency scans. App CI adds tenant isolation,
frontend checks and critical end-to-end flows as those modules are introduced. Shared
contract changes run both. Remote passing checks and branch rules must be verified through
GitHub; never infer enforcement from local YAML. Record skipped checks and exact blockers.

## Executable research verification

The full Compose test image runs calculation oracles, source discovery, isolated PostgreSQL
publication/SQL immutability, numeric screening, refresh additions/corrections and rollback.
App tests exercise an independent real HTTP test server, version pinning, decimal/date/text
fields, unavailable values, metadata counts, safe errors and bounded retries. App CI also
starts the actual producer and executes its client inside the app container.

`RIA-DataPipeline/scripts/verify_research.py` independently verifies every published
security's core statistics using 50-digit Decimal centered moments. It uses the read-only
API database role and saves no financial records. Actual receipts and coverage belong in
PROGRESS.md and docs/research-readiness.json.
