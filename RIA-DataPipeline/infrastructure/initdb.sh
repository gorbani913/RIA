#!/bin/sh
set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres --set=owner_password="$PIPELINE_DB_PASSWORD" <<'SQL'
CREATE ROLE ria_pipeline_owner LOGIN PASSWORD :'owner_password' NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE DATABASE ria_pipeline OWNER ria_pipeline_owner;
CREATE DATABASE ria_pipeline_test OWNER ria_pipeline_owner;
SQL
