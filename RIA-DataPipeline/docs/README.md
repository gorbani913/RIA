# Pipeline operations

This solution owns market data and exposes authenticated `/api/v1` research to RIA-App
over HTTP. All current data are fabricated development inputs. Original files are immutable.

From repository root:

```powershell
python scripts/init_dev_env.py
python scripts/ensure_market_network.py
python scripts/refresh_market_data.py --source D:/RIA/RIA-Data --dry-run
python scripts/refresh_market_data.py --source D:/RIA/RIA-Data
docker compose --env-file RIA-DataPipeline/infrastructure/.env -f RIA-DataPipeline/infrastructure/compose.yaml run --build --rm test
docker compose --env-file RIA-DataPipeline/infrastructure/.env -f RIA-DataPipeline/infrastructure/compose.yaml exec -T api python scripts/verify_research.py
```

The comparison preview requires a running migrated database; omit --compare-current
for source-only validation before initial startup. Normal refresh starts the pipeline,
validates the selected full nine-CSV snapshot, appends corrections/additions, calculates
and atomically publishes. API GET requests require X-API-Key; the browser must never
receive the service key. See root SETUP.md and API_CONTRACTS.md for all routes and options.
The API uses a separate SELECT-only role; publication/migrations use the schema owner.

No exchange calendar, real provider, custodian sync or trading exists. Do not delete
existing volumes or use down -v. Reader grants and .env additions preserve prior credentials.
