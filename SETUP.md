# Reproducible synthetic research setup

Run these commands from the repository root with Docker Desktop/Engine running and
Python 3.12+. No old RIA database, old volume or Maestro service is a dependency.
The application consumes the published HTTP contract; it never queries pipeline tables.

## Prepare credentials and API transport

```powershell
python scripts/init_dev_env.py
python scripts/ensure_market_network.py
```

The credential helper creates ignored `RIA-DataPipeline/infrastructure/.env` and
`RIA-App/infrastructure/.env`. On an existing installation it appends missing settings
while preserving existing values/passwords. Bootstrap and schema-owner passwords are
different between solutions; `PIPELINE_READ_PASSWORD` is independent. One generated
`RIA_MARKET_DATA_API_KEY` is shared only by the pipeline and server-side app consumer.
Existing inconsistent service keys cause an explicit error instead of silent rotation.
Never copy GENERATE placeholders into a running stack or commit/print secret values.

Each solution can be initialized separately with `--solution RIA-DataPipeline` or
`--solution RIA-App`. Run the helper again when templates add required keys; it does
not rotate existing database credentials. Changing .env alone does not change passwords
inside an initialized PostgreSQL volume.

The network helper creates/reuses only the explicitly labeled external API transport
network `ria-market-data-v1`; a conflicting name owned elsewhere causes an error with
no changes. Both independent Compose projects require this prepared network. Only their
API containers join it. Database/migration containers remain on separate project networks.
Do not remove any existing external application's networks, containers or volumes.

## Inspect a selected dataset without database writes

```powershell
python scripts/refresh_market_data.py --source D:/RIA/RIA-Data --dry-run
```

Choose the actual source-folder path on your workstation. The host utility mounts that
folder read-only into a temporary refresh container and returns validation findings,
source counts, coverage and a proposed source-batch hash. Docker --no-deps skips database
and migration dependency services. Dry-run does not connect to PostgreSQL, create accepted
batches/quarantine records, publish research or change latest. It still requires Docker,
the generated Compose environment and a buildable runtime image. Its offline report has
no current database comparison baseline; changed-file/count fields are inventory-relative.
A failing quality finding returns nonzero and is never silently repaired.

## Import, calculate and publish application-ready research

```powershell
python scripts/refresh_market_data.py --source D:/RIA/RIA-Data
```

This prepares the API network, builds/starts the pipeline and PostgreSQL, applies Alembic,
configures the read-only API role, then runs validated import and research publication.
It accepts a complete source folder with all nine required CSVs, not an arbitrary partial
file or a database dump. It never copies from the old RIA database or overwrites originals.
Original starter_analytics.py is inventoried/hashed and never executed.

The importer records the file/contract manifest, preserves exact Decimal values, quarantines
invalid accepted-run input, and transactionally inserts source rows. The publisher builds
all security snapshots/metrics/fundamentals/series under an immutable research version,
then publishes/promotes only after validation succeeds. Missing benchmark/provider/history
coverage remains explicit; calculation defects cannot become successful publication.
A calculation failure leaves the prior published latest version unchanged; an accepted
source batch remains auditable and retryable.

Repeating identical source/as-of/method inputs is idempotent. Additions/corrections should
be supplied in a separate complete source folder and create new batch/research versions.
Previous published source data and research remain immutable and queryable. Latest ordering
uses as-of, publication time and version tie-breaker; retrying an older same-as-of publication
cannot undo a later correction or methodology publication.

For a historical version, optionally avoid changing latest:

```powershell
python scripts/refresh_market_data.py --source D:/RIA/RIA-Data --as-of 2026-10-30 --no-promote
```

The as-of must be an available source-calendar observation. Future source observations
never leak into an earlier snapshot/history response. An older historical as-of cannot
regress latest even without --no-promote. To publish current data again, repeat the normal
refresh command with the desired complete source folder.

## Explicit pipeline commands

The host utility is the standard operator entry point. The equivalent default-source
Compose commands, after credential/network preparation, are:

```powershell
docker compose --env-file RIA-DataPipeline/infrastructure/.env -f RIA-DataPipeline/infrastructure/compose.yaml config -q
docker compose --env-file RIA-DataPipeline/infrastructure/.env -f RIA-DataPipeline/infrastructure/compose.yaml up --build -d --wait api
docker compose --env-file RIA-DataPipeline/infrastructure/.env -f RIA-DataPipeline/infrastructure/compose.yaml run --build --rm refresh
docker compose --env-file RIA-DataPipeline/infrastructure/.env -f RIA-DataPipeline/infrastructure/compose.yaml run --rm migrate alembic check
```

For an already accepted source batch, the publication CLI can choose an explicit batch/as-of:

```powershell
docker compose --env-file RIA-DataPipeline/infrastructure/.env -f RIA-DataPipeline/infrastructure/compose.yaml run --rm refresh python -m ria_pipeline.publication --batch-id SOURCE_BATCH_ID --as-of 2026-10-30 --no-promote
```

Replace SOURCE_BATCH_ID with an actual accepted batch ID. The refresh utility normally
selects/imports the correct batch automatically. There is no HTTP write/publish endpoint.
Do not print fully rendered Compose configuration; use config -q to validate without secrets.

## Start the application and verify real HTTP retrieval

```powershell
docker compose --env-file RIA-App/infrastructure/.env -f RIA-App/infrastructure/compose.yaml config -q
docker compose --env-file RIA-App/infrastructure/.env -f RIA-App/infrastructure/compose.yaml up --build -d --wait api
docker compose --env-file RIA-App/infrastructure/.env -f RIA-App/infrastructure/compose.yaml exec -T api python -m ria_app.market_data
```

The final command runs the independent app consumer inside the actual app API container.
It reads its configured service URL/key, resolves/pins a published version, retrieves
security data over HTTP and validates decimal strings/provenance/availability. Success
prints status=ready, the resolved dataset/classification, sample security and metric keys;
health alone is insufficient. See PROGRESS.md for actual dataset IDs/counts/test receipts.

Within the API-only shared network the application uses `http://ria-market-data:8101`.
Only the pipeline API has the alias ria-market-data. The application receives no pipeline
DB URL/password. The pipeline API uses `ria_pipeline_reader`, not the schema owner.
The application database still contains only its independent foundation marker; business
identity/tenant/client tables and the frontend are the next application milestone.

| Resource | Pipeline | Application |
| --- | --- | --- |
| Compose project | ria-pipeline-v1 | ria-app-v1 |
| PostgreSQL container | ria-pipeline-v1-postgres | ria-app-v1-postgres |
| API container | ria-pipeline-v1-api | ria-app-v1-api |
| Persistent volume | ria-pipeline-v1-postgres-data | ria-app-v1-postgres-data |
| Database / schema owner | ria_pipeline / ria_pipeline_owner | ria_app / ria_app_owner |
| API DB role | ria_pipeline_reader, SELECT only | No pipeline DB access |
| Loopback health | http://127.0.0.1:8101/health/live | http://127.0.0.1:8102/health/live |

Neither database publishes a host port. APIs bind only loopback host ports 8101/8102; check
these are available on another workstation. Both APIs have separate default networks;
only API-to-API traffic uses the labeled transport network. Explicit names allow one local
instance per project; parameterize names/ports before running parallel copies.

PostgreSQL 17 and Python base images use verified immutable digests; each package has an
independent verified runtime requirements.lock. Refresh pins deliberately with scans/tests.
Schema owners have no superuser/createdb/createrole/replication/BYPASSRLS. Production tenant
runtime roles/RLS remain a separate gate; market read-only credentials are not tenant auth.

## Run verification

```powershell
docker compose --env-file RIA-DataPipeline/infrastructure/.env -f RIA-DataPipeline/infrastructure/compose.yaml run --build --rm test
docker compose --env-file RIA-App/infrastructure/.env -f RIA-App/infrastructure/compose.yaml run --build --rm test
python RIA-DataPipeline/scripts/discover_data.py --check
python scripts/validate_agent_configs.py
```

Pipeline DB tests use ria_pipeline_test and generated guarded schemas, leaving development
and original external data outside cleanup. Research checks cover independent numerical
oracles, complete publication, immutability, idempotency, same-as-of corrections/latest
ordering, unavailable coverage, authentication, finite numeric contracts and date bounds.
App tests cover its separate PG17 schema and independent HTTP consumer. Actual run outcomes
belong in PROGRESS.md and CI, not inferred from these command definitions.

## Stop while retaining data

```powershell
docker compose --env-file RIA-DataPipeline/infrastructure/.env -f RIA-DataPipeline/infrastructure/compose.yaml stop
docker compose --env-file RIA-App/infrastructure/.env -f RIA-App/infrastructure/compose.yaml stop
```

Restart with the same up commands, credentials and preserved volumes. Do not run Docker
prune, volume deletion, down -v, or commands against ria-platform/ria-postgres/Maestro.
All schema changes use Alembic; destructive downgrades deliberately fail. These are local
development stacks, not a production deployment. TLS ingress, rotation, backup/restore,
monitoring, tenant authorization, provider licensing and operational recovery remain gates.

## Compare an update with the active dataset

With the pipeline database running, add `--compare-current` to a dry run:

```powershell
python scripts/refresh_market_data.py --source D:/RIA/RIA-Data --dry-run --compare-current
```

This reads the current published source manifest to report changed files and row-count
deltas, and still performs no database writes. A dry run without this flag remains
source-only and needs no database connection. Normal refresh output also includes the
comparison. Repeating an already imported/published version reports no database writes.

Verify published core statistics independently for the entire universe:

```powershell
docker compose --env-file RIA-DataPipeline/infrastructure/.env -f RIA-DataPipeline/infrastructure/compose.yaml exec -T api python scripts/verify_research.py
```

The oracle uses 50-digit Decimal centered moments independently of the production
statistical implementation. It verifies every available volatility, Sharpe, beta,
R-squared and Jensen alpha and reports coverage gaps separately.

Verify every security and all required research fields over real HTTP:

```powershell
docker compose --env-file RIA-App/infrastructure/.env -f RIA-App/infrastructure/compose.yaml exec -T api python -m ria_app.verify_research
```

This checks the complete published universe, pinned provenance, 33 required metric
fields per security and fundamental availability records without accessing the
pipeline database. App CI executes this same command against the real producer.
