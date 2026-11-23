# Reproducible development infrastructure

Run commands from the repository root with Docker Desktop/Engine running and Python 3.12+.
No old RIA database, existing volume, or Maestro service is a dependency.

## Create independent local credentials

```powershell
python scripts/init_dev_env.py
```

This creates ignored `RIA-DataPipeline/infrastructure/.env` and
`RIA-App/infrastructure/.env` with different random bootstrap and schema-owner
passwords. Existing files are never overwritten. Each solution can be configured
independently using `--solution RIA-DataPipeline` or `--solution RIA-App`.
Do not copy example placeholders into a running stack. Do not print rendered
Compose configuration or commit credentials.

## Start the pipeline

```powershell
docker compose --env-file RIA-DataPipeline/infrastructure/.env -f RIA-DataPipeline/infrastructure/compose.yaml config -q
docker compose --env-file RIA-DataPipeline/infrastructure/.env -f RIA-DataPipeline/infrastructure/compose.yaml up --build -d --wait api
docker compose --env-file RIA-DataPipeline/infrastructure/.env -f RIA-DataPipeline/infrastructure/compose.yaml run --build --rm import-data
docker compose --env-file RIA-DataPipeline/infrastructure/.env -f RIA-DataPipeline/infrastructure/compose.yaml run --rm migrate alembic check
```

PostgreSQL initialization creates `ria_pipeline_owner` with no superuser,
createdb, createrole, replication, or BYPASSRLS privileges and databases
`ria_pipeline` and `ria_pipeline_test`. The migration service runs `alembic upgrade head`
before the API. The importer mounts `RIA-Data` read-only, validates every source,
records hashes/contract version and inserts all nine CSVs in one transaction.
A repeated import returns `already_imported: true`; changed content gets a new
version. Failed validation records a quarantine report and adds no accepted
financial rows. These snapshots are **SYNTHETIC DEVELOPMENT ONLY**, validated imports,
not published research datasets. Original source code is never executed.

## Start the application

```powershell
docker compose --env-file RIA-App/infrastructure/.env -f RIA-App/infrastructure/compose.yaml config -q
docker compose --env-file RIA-App/infrastructure/.env -f RIA-App/infrastructure/compose.yaml up --build -d --wait api
```

Initialization creates independent `ria_app_owner`, `ria_app`, and `ria_app_test`.
The application migration creates only its foundation marker, never pipeline tables.
API containers have no database credentials or business endpoints at this stage.

| Resource | Pipeline | Application |
|---|---|---|
| Compose project | `ria-pipeline-v1` | `ria-app-v1` |
| PostgreSQL container | `ria-pipeline-v1-postgres` | `ria-app-v1-postgres` |
| API container | `ria-pipeline-v1-api` | `ria-app-v1-api` |
| Persistent volume | `ria-pipeline-v1-postgres-data` | `ria-app-v1-postgres-data` |
| Database / owner | `ria_pipeline` / `ria_pipeline_owner` | `ria_app` / `ria_app_owner` |
| Loopback health URL | http://127.0.0.1:8101/health/live | http://127.0.0.1:8102/health/live |

PostgreSQL 17 images and Python base images are pinned by verified SHA-256 digests;
`requirements.lock` in each package pins its verified runtime dependency graph.
Refresh these deliberately with dependency scans and full tests. Compose names,
volumes, networks and credentials are distinct. Neither database publishes a host
port. Only the two loopback API ports are published; check they are available on
a different workstation. Explicit names allow one local instance per project;
parameterize names and ports before running multiple copies.

Schema owners are for migrations/import and tests, not future tenant runtime access.
Production runtime roles and tenant RLS are later security gates.

## Verify databases independently

```powershell
docker compose --env-file RIA-DataPipeline/infrastructure/.env -f RIA-DataPipeline/infrastructure/compose.yaml run --build --rm test
docker compose --env-file RIA-App/infrastructure/.env -f RIA-App/infrastructure/compose.yaml run --build --rm test
python RIA-DataPipeline/scripts/discover_data.py --check
python scripts/validate_agent_configs.py
```

Pipeline tests use `ria_pipeline_test` and a fresh generated, guarded test schema;
cleanup removes only that schema. They test an empty-schema migration, every source
row count, repeated-import idempotency, Decimal round trips, foreign keys, quarantine,
and transactional rollback. App tests use `ria_app_test` and check PG17, the
non-superuser role, repeated migration upgrade, schema drift and the solution boundary.
Development data and all original external Docker resources stay outside test cleanup.
No account/client/tenant isolation claim is made by these foundation tests.

## Stop without deleting data

```powershell
docker compose --env-file RIA-DataPipeline/infrastructure/.env -f RIA-DataPipeline/infrastructure/compose.yaml stop
docker compose --env-file RIA-App/infrastructure/.env -f RIA-App/infrastructure/compose.yaml stop
```

Restart with the same `up` commands and credentials. Do not run Docker prune,
volume deletion, or commands against `ria-platform`, `ria-postgres`, or Maestro.
Never use `down -v`. Changing `.env` after initialization does not rotate existing
PostgreSQL passwords; use a separately planned credential rotation. Migrations are
the only schema-change mechanism. Destructive downgrade paths deliberately fail.

These are local development stacks. Backup/restore drills, production secrets,
TLS ingress, monitoring, authorization and operational recovery remain release gates.
