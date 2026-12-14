"""Extracción incremental ERP -> raw del DWH.

Por cada tabla se leen solo las filas con fecha_mod posterior a la última carga
(menos un margen, por transacciones que confirman tarde) y se hace upsert por
clave primaria. Volver a correrlo no duplica nada.

Se conecta al ERP con un usuario de solo lectura, idealmente contra una réplica.
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta

import psycopg
from psycopg import sql

from erpdemo.config import ConfigError, db_from_env

log = logging.getLogger("erp-etl")

SOLAPAMIENTO = timedelta(minutes=5)
LOTE = 5000


@dataclass(frozen=True)
class Tabla:
    nombre: str
    clave: tuple[str, ...]
    columnas: tuple[str, ...]


TABLAS = (
    Tabla(
        "cli_maestro",
        ("cod_cli",),
        (
            "cod_cli",
            "razon_social",
            "provincia",
            "cond_iva",
            "limite_credito",
            "cond_pago_dias",
            "activo",
            "fecha_alta",
            "fecha_mod",
        ),
    ),
    Tabla(
        "art_maestro",
        ("cod_art",),
        (
            "cod_art",
            "descripcion",
            "rubro",
            "precio_lista",
            "costo",
            "activo",
            "fecha_mod",
        ),
    ),
    Tabla(
        "vta_cabecera",
        ("nro_comp",),
        (
            "nro_comp",
            "tipo_comp",
            "cod_cli",
            "fecha_emision",
            "fecha_vto",
            "total",
            "anulado",
            "fecha_mod",
        ),
    ),
    Tabla(
        "vta_detalle",
        ("nro_comp", "renglon"),
        (
            "nro_comp",
            "renglon",
            "cod_art",
            "cantidad",
            "precio_unit",
            "bonif_pct",
            "costo_unit",
            "fecha_mod",
        ),
    ),
    Tabla(
        "cc_movimientos",
        ("id_mov",),
        (
            "id_mov",
            "cod_cli",
            "fecha",
            "tipo_mov",
            "nro_comp",
            "importe",
            "fecha_vto",
            "fecha_mod",
        ),
    ),
    Tabla(
        "stk_saldos",
        ("cod_art", "cod_dep"),
        (
            "cod_art",
            "cod_dep",
            "cantidad",
            "fecha_mod",
        ),
    ),
)


def _select(t: Tabla, completo: bool) -> sql.Composed:
    query = sql.SQL("SELECT {cols} FROM {tabla}").format(
        cols=sql.SQL(", ").join(map(sql.Identifier, t.columnas)),
        tabla=sql.Identifier("erp", t.nombre),
    )
    if not completo:
        query += sql.SQL(" WHERE fecha_mod > %s")
    return query + sql.SQL(" ORDER BY fecha_mod")


def _upsert(t: Tabla) -> sql.Composed:
    no_clave = [c for c in t.columnas if c not in t.clave]
    return sql.SQL(
        "INSERT INTO {tabla} ({cols}) VALUES ({vals}) "
        "ON CONFLICT ({clave}) DO UPDATE SET {sets}, _cargado_en = now() "
        "WHERE {tabla}.fecha_mod <= EXCLUDED.fecha_mod"
    ).format(
        tabla=sql.Identifier("raw", t.nombre),
        cols=sql.SQL(", ").join(map(sql.Identifier, t.columnas)),
        vals=sql.SQL(", ").join(sql.Placeholder() * len(t.columnas)),
        clave=sql.SQL(", ").join(map(sql.Identifier, t.clave)),
        sets=sql.SQL(", ").join(
            sql.SQL("{c} = EXCLUDED.{c}").format(c=sql.Identifier(c)) for c in no_clave
        ),
    )


def cargar_tabla(src: psycopg.Connection, dst: psycopg.Connection, t: Tabla, completo: bool) -> int:
    marca = dst.execute(
        "SELECT ultimo_fecha_mod FROM raw._watermarks WHERE tabla = %s", (t.nombre,)
    ).fetchone()
    completo = completo or marca is None
    params = () if completo else (marca[0] - SOLAPAMIENTO,)

    idx_fecha = t.columnas.index("fecha_mod")
    ultima: datetime | None = None
    filas = 0
    upsert = _upsert(t)

    with src.transaction(), src.cursor(name=f"etl_{t.nombre}") as cur:
        cur.execute(_select(t, completo), params)
        while lote := cur.fetchmany(LOTE):
            with dst.cursor() as out:
                out.executemany(upsert, lote)
            filas += len(lote)
            ultima = lote[-1][idx_fecha]

    if ultima is not None:
        dst.execute(
            "INSERT INTO raw._watermarks (tabla, ultimo_fecha_mod, filas_ultima) "
            "VALUES (%s, %s, %s) ON CONFLICT (tabla) DO UPDATE SET "
            "ultimo_fecha_mod = greatest(raw._watermarks.ultimo_fecha_mod, "
            "EXCLUDED.ultimo_fecha_mod), "
            "filas_ultima = EXCLUDED.filas_ultima, actualizado_en = now()",
            (t.nombre, ultima, filas),
        )
    dst.commit()
    return filas


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Carga incremental ERP -> DWH (esquema raw)")
    parser.add_argument("--completo", action="store_true", help="ignora las marcas y relee todo")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    try:
        erp = db_from_env("ERP", default_db="erp", default_user="etl_reader")
        dwh = db_from_env("DWH", default_db="dwh", default_user="etl_loader")
    except ConfigError as exc:
        log.error("Error de configuración: %s", exc)
        return 2

    inicio = time.monotonic()
    try:
        with (
            psycopg.connect(**erp.connect_kwargs("erp-etl")) as src,
            psycopg.connect(**dwh.connect_kwargs("erp-etl")) as dst,
        ):
            src.read_only = True
            for t in TABLAS:
                n = cargar_tabla(src, dst, t, args.completo)
                log.info("%-15s %7d filas", t.nombre, n)
    except psycopg.Error as exc:
        log.error("Falló la carga: %s (sqlstate %s)", type(exc).__name__, exc.sqlstate)
        log.debug("Detalle", exc_info=True)
        return 1

    log.info("Listo en %.1f s", time.monotonic() - inicio)
    return 0


if __name__ == "__main__":
    sys.exit(main())
