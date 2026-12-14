#!/bin/sh
# Inicializa el data warehouse: roles, esquemas y tablas raw.
set -eu

SECRETS_DIR="${SECRETS_DIR:-/run/secrets}"
SQL_DIR="${SQL_DIR:-/docker-entrypoint-initdb.d/sql}"

for f in "$SQL_DIR"/*.sql; do
  psql -v ON_ERROR_STOP=1 -q \
    --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    -v loader_password="$(cat "$SECRETS_DIR/dwh_loader_password")" \
    -v dbt_password="$(cat "$SECRETS_DIR/dwh_dbt_password")" \
    -v mcp_password="$(cat "$SECRETS_DIR/dwh_mcp_password")" \
    -f "$f"
done
