#!/bin/sh
set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres --set=owner_password="$APP_DB_PASSWORD" <<'SQL'
CREATE ROLE ria_app_owner LOGIN PASSWORD :'owner_password' NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE DATABASE ria_app OWNER ria_app_owner;
CREATE DATABASE ria_app_test OWNER ria_app_owner;
SQL
