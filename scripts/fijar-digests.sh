#!/bin/sh
# Fija las imágenes de contenedor por digest (imagen:tag@sha256:...), para que
# un tag movido en el registro no cambie lo que se ejecuta.
# Correrlo antes de publicar y cada vez que se actualice una imagen.
set -eu

cd "$(dirname "$0")/.."

IMAGENES="python:3.13-slim-trixie ghcr.io/astral-sh/uv:0.11.32 postgres:16-alpine"
ARCHIVOS="Dockerfile docker-compose.yml .github/workflows/ci.yml"

for img in $IMAGENES; do
  digest=$(docker buildx imagetools inspect "$img" --format '{{json .Manifest.Digest}}' | tr -d '"')
  case "$digest" in
    sha256:*) ;;
    *) echo "No se pudo obtener el digest de $img" >&2; exit 1 ;;
  esac
  patron=$(printf '%s' "$img" | sed 's/[.]/\\./g')
  for f in $ARCHIVOS; do
    sed -i.bak -E "s#${patron}(@sha256:[0-9a-f]{64})?#${img}@${digest}#g" "$f"
    rm -f "$f.bak"
  done
  echo "$img -> $digest"
done
