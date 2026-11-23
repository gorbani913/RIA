# Progress

## Current milestone: synthetic research ready for application development

Implemented and verified the investment data/research layer, published the full source
universe, connected the independent application HTTP consumer, and added the requested
safe utility for selecting and refreshing a dataset folder. All observations remain
**SYNTHETIC_DEVELOPMENT_ONLY**. Application tenant/business UI work is the next milestone.

Branch: `feature/investment-research-data`, based on merged main `36386dc` (PR #1).
Implementation commit: `d83ffae`. Review PR: https://github.com/gorbani913/RIA/pull/2
(open draft while remote CI is verified). This follow-up changes documentation only.
No automatic merge or force-push is authorized. Main is unchanged by this milestone.

## Published dataset and application proof

- Published version: `1530d7e183e9280c159e6367c8eb827d6cc98215f94bd90b529bd9613b3348c6`.
- Source batch: `797d12b4f061edec02bf5b7bf269790b05a79e2ee60496874204f9cfdbb747f5`.
- As-of: 2026-11-20; 100 securities, 33 metric records each (**3,300 total**).
- 22 normalized fundamental availability fields per security (**2,200 records**).
- Five historical/rolling series kinds per security (**500 stored series**).
- **3,058 available metrics, 242 explicitly unavailable**, with reasons and periods.
- Sharpe and volatility: 100 available. Beta, R-squared and Jensen alpha: 88 available,
  12 unavailable because no same-asset-class benchmark exists. Ten proxies self-compare;
  their information ratio is undefined with zero tracking error. Strict trailing ten-year
  return is unavailable for all100; the source is ten calendar years minus one day.
- Generic synthetic expense ratios cover70 funds. Gross/net expenses and sourced sector/
  geographic look-through remain unavailable, with typed reasons; nothing is zero-filled.
- Actual app-container HTTP verification retrieved **all100 profiles/all3300 metric records**,
  enforcing version pinning, provenance, required fields and Decimal/null semantics.
  Receipt: `RIA-App/docs/market-data-readiness.json` (status ready).
- Independent whole-universe 50-digit Decimal oracle verified100 volatilities/Sharpes and
  88 betas/R-squared/alphas. Largest absolute error **5.68E-16**, tolerance1E-11; no discrepancy.
  Reproducible script/report: `RIA-DataPipeline/scripts/verify_research.py` and
  `RIA-DataPipeline/docs/research-readiness.json`.

## Implemented code and interfaces

- Pure provider-independent analytics with dated daily/weekly/monthly/calendar-year and
  daily rolling63/126/252 series; MTD/QTD/YTD/trailing/since-inception performance; risk and
  benchmark-relative measures; finite strings and explicit coverage/undefined reasons.
- Normalized provider input boundary revalidates stored source counts, calendar and
  price/action/total-return/index identities before calculation. Raw source files stay unchanged.
- Atomic immutable publication, methodology/source identities, effective-dated fundamentals,
  explicit synthetic development benchmark policy, snapshot hashes, publication audit and latest alias.
- Read-only `/api/v1` research/search/screen/history/price/return/calendar/benchmark/freshness
  endpoints with service authentication, numeric sorting/filtering and publication/as-of bounds.
- Independent RIA-App HTTP client and all-universe verifier; no pipeline ORM imports or
  direct pipeline database access in application code. Real-provider classification/typed
  availability can use the same app contract; actual real-data adapters/migrations remain future work.
- Folder utility `scripts/refresh_market_data.py`: source inventory dry run, optional running-DB
  comparison, versioned import/update/add/correction, history retention, recalculation and safe latest promotion.

## Database and security changes

Additive Alembic revision `0002_research` creates nine research tables (22 owned tables total).
No destructive migration or source rewrite. `alembic check` reports no new upgrade operations.
Published source/research rows are protected against INSERT/UPDATE/DELETE/moves/TRUNCATE;
incomplete publication is rejected. Alias removal/rename/regression is rejected. Same-as-of
corrections order by (as_of,published_at,id); replaying an older version cannot reverse a correction.

API role `ria_pipeline_reader` is separate from the migration owner: non-superuser,
NOCREATEDB/NOCREATEROLE/NOBYPASSRLS, SELECT granted, INSERT/UPDATE denied by direct checks.
API containers have no producer owner credentials. Separate PostgreSQL networks/volumes
remain; only the API transport network is shared. Common service key and read-role password
were generated into ignored .env files without changing existing database passwords.
No client/tenant data routes, brokerage execution or production compliance claims.

## Executed verification

- Full pipeline Docker suite: **98 passed**, including all real PostgreSQL integration tests
  and18 SQL mutation subtests. Covers financial hand oracles, independent calendar/statistical
  tests, full100 publication, immutable raw/child/methodology/alias paths, atomic rollback,
  historical as-of, numeric screening and source refresh/new-security/correction semantics.
- Final app Docker suite: **20 passed**, including real loopback HTTP contract tests and
  its independent PostgreSQL migration boundary test.
- Latest refresh comparison/report change retested against real PG: **3 passed**; repeated
  current-source preview returned no changed files/zero row deltas and database_writes=false.
- Actual selected-folder utility dry run and full refresh succeeded; publication latest resolved
  correctly. Older versions remain addressable; invalid input quarantines without replacing latest.
- Exact CI Ruff lint/format and strict mypy passed (pipeline10 source files, app5 source files).
- Source discovery --check: 11 files, zero errors/warnings, deterministic reports match.
- All8 specialist configurations validated. pip-audit: no known installed third-party vulnerabilities.
- Both Docker builds/startups succeeded; application-to-pipeline real HTTP and whole-universe
  Decimal oracle passed as described above. No first-party financial discrepancy is unresolved.
- All11 original source SHA-256 hashes unchanged. Original10 containers and original3 volume
  metadata unchanged, including stopped ria-postgres and Maestro applications.

Real integration found a client bug confusing integer manifest null counts with financial
values. Fixed metadata-aware validation with regression cases while preserving strict
financial/date/text/weights validation; real100-profile verification then passed.
Nonblocking library deprecation warnings remain (Starlette TestClient/httpx, Alembic
path_separator and SQLAlchemy Result.tuples). Future cleanup can address these independently.

## CI and PR

Both workflows include quality checks on Python3.12/3.13 and PostgreSQL/Docker integration.
Producer changes trigger the consumer workflow. Pipeline CI independently reconciles all100
published securities; app CI starts the actual producer and verifies the full universe over HTTP.
Both workflows have been triggered for the pushed branch/PR. Final remote conclusions
are recorded in the PR checks and review description after verification.
Branch protection remains unavailable under the private repository plan (verified HTTP403
in Phase0); it is not active. No repository visibility change or merge has been performed.

## Next milestone and remaining coverage

Build application identity/membership/tenant isolation and adviser research workflows on
these working APIs, followed by clients, actual/manual accounts, models, suitability and
portfolio calculations. No client AUM is inferred from source fund attributes or model weights.

Actual market-data/provider licensing, real fundamental coverage, custodian synchronization,
production TLS/secrets/backup/restore and independent regulatory review remain separate gates.
The CSV utility currently accepts the complete validated synthetic nine-file format; real
providers require deliberate normalization/schema work while preserving application contracts.
See SETUP.md, RESEARCH_METHODOLOGY.md, API_CONTRACTS.md and METRIC_COVERAGE.md.
