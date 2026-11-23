# Pipeline operations

This solution owns market data and never shares its database with RIA-App. Source files are read-only, synthetic and unlicensed for actual performance claims. See root DATA_INVENTORY.md and generated data-quality.json.

From repository root:

```powershell
python scripts/init_dev_env.py
docker compose --env-file RIA-DataPipeline/infrastructure/.env -f RIA-DataPipeline/infrastructure/compose.yaml up --build -d --wait
docker compose --env-file RIA-DataPipeline/infrastructure/.env -f RIA-DataPipeline/infrastructure/compose.yaml run --rm import-data
docker compose --env-file RIA-DataPipeline/infrastructure/.env -f RIA-DataPipeline/infrastructure/compose.yaml run --build --rm test
```

The only API route is process liveness at http://127.0.0.1:8101/health/live. Migrations run before API startup. Import is explicit and requires all data validation to pass. No exchange calendar, live provider or custodian integration exists. Compose creates only its named project and volume. Do not use `down -v` against unrelated stacks. Database owner is not a production tenant runtime role.
