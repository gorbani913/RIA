# Application operations

From repository root, generate ignored credentials with `python scripts/init_dev_env.py`, then:

```powershell
docker compose --env-file RIA-App/infrastructure/.env -f RIA-App/infrastructure/compose.yaml up --build -d --wait
docker compose --env-file RIA-App/infrastructure/.env -f RIA-App/infrastructure/compose.yaml run --build --rm test
```

Liveness: http://127.0.0.1:8102/health/live. PostgreSQL 17 owns a separate new persistent volume and two databases, ria_app and ria_app_test. Automated Alembic migration creates only an application metadata marker. Runtime business access, tenants, users and authentication are not implemented. The current schema owner credential belongs to migration/test jobs; health API receives no DB credential. A separate non-owner runtime role is required before tenant business endpoints ship. Never remove unrelated containers or volumes.
