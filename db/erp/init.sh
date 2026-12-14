#!/bin/sh
# Inicializa la base del ERP. Lo ejecuta la imagen de Postgres la primera vez
# (docker-entrypoint-initdb.d) y también el job de CI.
set -eu

SECRETS_DIR="${SECRETS_DIR:-/run/secrets}"
SQL_DIR="${SQL_DIR:-/docker-entrypoint-initdb.d/sql}"

for f in "$SQL_DIR"/*.sql; do
  psql -v ON_ERROR_STOP=1 -q \
    --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    -v app_password="$(cat "$SECRETS_DIR/erp_app_password")" \
    -v etl_password="$(cat "$SECRETS_DIR/erp_etl_password")" \
    -f "$f"
done
