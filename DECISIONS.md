# Architectural decisions

## ADR-001: two independent modular monoliths

Accepted for the foundation. `RIA-DataPipeline` owns normalized market data and publication;
`RIA-App` owns advisory/client workflows. Communicate through versioned read-only HTTP APIs.
Separate databases and credentials prevent accidental table sharing. This keeps deployment
independent without introducing distributed service coordination inside each solution.

## ADR-002: Python application backend

Accepted. Use FastAPI/Python for both APIs and financial application services. This keeps
quantitative methods close to domain logic and avoids parallel financial implementations
in TypeScript. Next.js/React/TypeScript remains the planned frontend. No frontend screen
is required in Phase 0; later screens must connect to real APIs.

## ADR-003: PostgreSQL and migration ownership

Accepted design. Each solution owns Alembic migrations and distinct runtime/migration roles.
The authorized extension adds isolated PostgreSQL 17 development databases, initial
Alembic migrations and validated synthetic import. Existing containers and volumes remain
untouched. Production
tenancy enforcement and immutable financial definitions require real PostgreSQL tests.

## ADR-004: immutable evidence and fail-closed publication

Accepted. Preserve original source bytes and SHA-256 manifest. Quarantine invalid data;
never silently repair it. Publish only a validated immutable dataset version. Corrections
create a new revision with lineage. Reports record their exact inputs and calculation version.

## ADR-005: Decimal boundaries

Accepted. Decimal/NUMERIC for prices, money, quantities and weights; serialize these as
decimal strings. Require model weights to sum exactly to one. Statistical floating-point
arrays are permitted only for documented finite analytical methods, never ledger arithmetic.

## ADR-006: explicit synthetic classification

Accepted. Original inputs are development-only fabrications. Persist and expose source,
classification and methodology in all downstream outputs. The synthetic weekday calendar
is not an exchange calendar. Sample fund holdings, fund AUM and model allocations cannot
be used as actual client account records or advisory AUM.

## ADR-007: tenant identity and defense in depth

Accepted design, not implemented authorization. Verify identity, derive tenant membership
server-side and check object ownership. Add RLS with a non-owner runtime role and composite
tenant foreign keys. Background work and downloads receive the same scope protections.

## ADR-008: recommendation-only investment workflows

Accepted. Suitability classifications and rebalancing calculations require adviser review.
No live trading, brokerage order execution or automatic AI advice distribution. Approved
models and benchmarks are immutable; changes require new versions and approvals.

## ADR-009: evidence-based foundation gates

Accepted. Local checks, Docker startup, GitHub authentication, remote CI and branch protection
are separate verification claims. A workflow file does not prove CI passed. Do not mark the
foundation complete while any required gate lacks evidence. Follow `PROGRESS.md` for actual
status rather than treating proposed architecture as implemented capability. GitHub
branch-protection inspection returned HTTP 403 for the private repository plan; active
protection is unavailable and must not be claimed.

## ADR-010: research layer extends the pipeline

Accepted added requirement. Implement effective-dated fundamentals, versioned methodologies,
performance/risk/benchmark analytics, snapshots and screening inside `RIA-DataPipeline`.
The application consumes published research APIs and builds the adviser research interface.
Initial coverage is documented in `METRIC_COVERAGE.md`; no new metrics are claimed merely
because the source inputs permit calculation. Pipeline foundation completion requires an
application consumer retrieving validated reproducible investment-ready analytics.

## Research publication and refresh (2026-11-23)

- Keep calculation code pure and provider independent; preserve Decimal financial inputs
  and outputs, finite statistical arithmetic, typed unavailable reasons and period metadata.
- Use same-asset-class synthetic benchmark comparisons with explicit development labels.
  Twelve unmatched securities remain unavailable for benchmark metrics; no arbitrary fallback.
- Publish 100 complete profiles with 33 metric records, 22 fundamental availability records
  and five series kinds per security. Missing gross/net/sector/geographic data stays missing.
- Freeze published research and source rows with SQL triggers covering inserts, updates,
  deletes, moves and truncate. Append corrections as new versions. Monotonic latest ordering
  is (as_of,published_at,id), preventing old same-date retries reversing a correction.
- Use a separately credentialed SELECT-only database role for the market API and a shared
  service key only across the API transport network. App code never imports pipeline ORM.
- Refresh from an explicit folder; dry-run cannot write, optional comparison reads the active
  source manifest, and full refresh reports changes before accepting/publishing a new version.
- Verify every published security with an independent 50-digit Decimal oracle and verify
  the entire universe through the real app HTTP consumer. Keep receipts in each solution's docs.
