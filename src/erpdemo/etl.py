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


# fmt: off
TABLAS = (
    Tabla("cnt_plan_cuentas", ("cod_cuenta",), (
        "cod_cuenta", "descripcion", "tipo", "imputable", "cuenta_padre", "fecha_mod",
    )),
    Tabla("cond_venta", ("cod_cond_vta",), (
        "cod_cond_vta", "descripcion", "dias_plazo", "desc_pronto_pago_pct", "dias_pronto_pago",
        "fecha_mod",
    )),
    Tabla("cond_compra", ("cod_cond_cpa",), (
        "cod_cond_cpa", "descripcion", "dias_plazo", "fecha_mod",
    )),
    Tabla("vendedores", ("cod_vendedor",), (
        "cod_vendedor", "nombre", "zona", "comision_pct", "activo", "fecha_mod",
    )),
    Tabla("tes_cuentas", ("cod_cta_tes",), (
        "cod_cta_tes", "descripcion", "tipo", "cod_cuenta", "fecha_mod",
    )),
    Tabla("medios_pago", ("cod_medio",), (
        "cod_medio", "descripcion", "tipo", "dias_acreditacion", "cod_cuenta", "fecha_mod",
    )),
    Tabla("cli_maestro", ("cod_cli",), (
        "cod_cli", "razon_social", "cuit", "domicilio", "localidad", "provincia", "email",
        "cond_iva", "cod_cond_vta", "cod_vendedor", "categoria", "limite_credito", "activo",
        "fecha_alta", "fecha_baja", "fecha_mod",
    )),
    Tabla("prv_maestro", ("cod_prov",), (
        "cod_prov", "razon_social", "cuit", "provincia", "rubro", "cod_cond_cpa", "email",
        "activo", "fecha_alta", "fecha_mod",
    )),
    Tabla("art_maestro", ("cod_art",), (
        "cod_art", "descripcion", "rubro", "unidad", "alicuota_iva", "precio_lista", "costo",
        "cod_prov_habitual", "stock_minimo", "activo", "fecha_mod",
    )),
    Tabla("vta_cabecera", ("nro_comp",), (
        "nro_comp", "tipo_comp", "cod_cli", "cod_vendedor", "cod_cond_vta", "fecha_emision",
        "fecha_vto", "neto", "iva", "total", "nro_comp_asoc", "anulado", "fecha_mod",
    )),
    Tabla("vta_detalle", ("nro_comp", "renglon",), (
        "nro_comp", "renglon", "cod_art", "cod_dep", "cantidad", "precio_unit", "bonif_pct",
        "costo_unit", "fecha_mod",
    )),
    Tabla("cc_movimientos", ("id_mov",), (
        "id_mov", "cod_cli", "fecha", "tipo_mov", "nro_comp", "importe", "fecha_vto", "fecha_mod",
    )),
    Tabla("cpa_cabecera", ("id_cpa",), (
        "id_cpa", "cod_prov", "tipo_comp", "nro_comp", "cod_cond_cpa", "fecha_emision",
        "fecha_vto", "neto", "iva", "total", "anulado", "fecha_mod",
    )),
    Tabla("cpa_detalle", ("id_cpa", "renglon",), (
        "id_cpa", "renglon", "cod_art", "cod_dep", "cantidad", "costo_unit", "fecha_mod",
    )),
    Tabla("cc_prv_movimientos", ("id_mov",), (
        "id_mov", "cod_prov", "fecha", "tipo_mov", "nro_comp", "importe", "fecha_vto",
        "fecha_mod",
    )),
    Tabla("tes_comprobantes", ("id_tes",), (
        "id_tes", "tipo", "nro_comp", "fecha", "cod_cli", "cod_prov", "concepto", "importe",
        "anulado", "fecha_mod",
    )),
    Tabla("tes_valores", ("id_tes", "renglon",), (
        "id_tes", "renglon", "cod_medio", "cod_cta_tes", "importe", "nro_valor",
        "fecha_acreditacion", "fecha_mod",
    )),
    Tabla("cnt_asientos", ("id_asiento",), (
        "id_asiento", "fecha", "origen", "referencia", "descripcion", "fecha_mod",
    )),
    Tabla("cnt_asiento_lineas", ("id_asiento", "renglon",), (
        "id_asiento", "renglon", "cod_cuenta", "debe", "haber", "fecha_mod",
    )),
    Tabla("stk_saldos", ("cod_art", "cod_dep",), (
        "cod_art", "cod_dep", "cantidad", "fecha_mod",
    )),
)
# fmt: on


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
                log.info("%-20s %7d filas", t.nombre, n)
    except psycopg.Error as exc:
        log.error("Falló la carga: %s (sqlstate %s)", type(exc).__name__, exc.sqlstate)
        log.debug("Detalle", exc_info=True)
        return 1

    log.info("Listo en %.1f s", time.monotonic() - inicio)
    return 0


if __name__ == "__main__":
    sys.exit(main())
