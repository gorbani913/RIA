#!/bin/sh
set -eu
# Applies to fresh and existing RIA pipeline volumes. No schema creation here.
psql -v ON_ERROR_STOP=1 -h postgres -U postgres -d ria_pipeline \
  --set=reader_password="$PIPELINE_READ_PASSWORD" <<'SQL'
SELECT 'CREATE ROLE ria_pipeline_reader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS'
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ria_pipeline_reader') \gexec
ALTER ROLE ria_pipeline_reader LOGIN PASSWORD :'reader_password' NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT CONNECT ON DATABASE ria_pipeline TO ria_pipeline_reader;
GRANT USAGE ON SCHEMA public TO ria_pipeline_reader;
GRANT SELECT ON ingestion_batches, source_files, securities, provider_identifiers,
 daily_prices, daily_returns, corporate_actions, fundamentals_monthly, fund_holdings_sample,
 source_model_portfolios, risk_free_daily, trading_calendar, calculation_methodologies,
 research_datasets, research_snapshots, research_metrics, research_series,
 research_fundamentals, research_benchmark_assignments, research_aliases,
 research_publication_events TO ria_pipeline_reader;
SQL
