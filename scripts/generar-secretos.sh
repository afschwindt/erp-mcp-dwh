#!/bin/sh
# Crea una contraseña aleatoria por rol en ./secrets (excluido del repo).
# No pisa archivos existentes.
#
# El directorio queda en 700: ningún otro usuario del equipo puede entrar.
# Los archivos quedan en 644 porque Docker Compose los monta tal cual y los
# procesos de los contenedores no corren como root.
set -eu

cd "$(dirname "$0")/.."
mkdir -p secrets
chmod 700 secrets

for name in erp_admin_password erp_app_password erp_etl_password \
            dwh_admin_password dwh_loader_password dwh_dbt_password dwh_mcp_password; do
  f="secrets/$name"
  if [ -d "$f" ]; then
    # Pasa si se corrió "docker compose up" antes que este script: Docker crea
    # una carpeta vacía en lugar del archivo que no encuentra.
    echo "$f es una carpeta, no un archivo. Corré:" >&2
    echo "  docker compose --profile jobs down -v && rm -rf secrets && sh $0" >&2
    exit 1
  fi
  if [ ! -s "$f" ]; then
    # 32 caracteres alfanuméricos: sin símbolos que haya que escapar en URLs o shells
    LC_ALL=C tr -dc 'A-Za-z0-9' < /dev/urandom | head -c 32 > "$f"
    chmod 644 "$f"
    echo "creado $f"
  fi
done
