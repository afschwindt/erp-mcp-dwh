"""Exporta el DWH (esquemas staging y marts) a un archivo SQL para Cloudflare D1.

Se conecta con las variables estándar de libpq (PGHOST, PGPORT, PGUSER,
PGPASSWORD, PGDATABASE). Alcanza con un usuario de solo lectura sobre staging
y marts, por ejemplo mcp_reader.

    uv run python demo-remota/scripts/exportar.py demo-remota/datos.sql

Las tablas de staging y los marts calculados se copian como tablas. Los marts
que son simples uniones de staging se recrean como vistas de SQLite para que el
archivo pese menos; el script verifica que devuelvan las mismas filas que en
Postgres.
"""

from __future__ import annotations

import datetime as dt
import decimal
import sqlite3
import sys
from pathlib import Path

import psycopg
from psycopg import sql

ESQUEMAS = ("staging", "marts")

VISTAS = {
    "dim_cliente": """
        select c.cliente_id, c.razon_social, c.cuit, c.localidad, c.provincia, c.condicion_iva,
            c.categoria, c.condicion_venta_id, cv.descripcion as condicion_venta,
            cv.dias_plazo as plazo_pago_dias, c.vendedor_id, v.nombre as vendedor,
            c.limite_credito, c.activo, c.fecha_alta,
            cast(julianday('{hoy}') - julianday(c.fecha_alta) as integer) as antiguedad_dias
        from stg_clientes c
        left join stg_condiciones_venta cv using (condicion_venta_id)
        left join stg_vendedores v using (vendedor_id)""",
    "dim_articulo": """
        select a.articulo_id, a.descripcion, a.rubro, a.unidad, a.precio_lista, a.costo,
            case when a.precio_lista > 0
                then round((a.precio_lista - a.costo) / a.precio_lista, 4) end as margen_lista_pct,
            a.proveedor_habitual_id, p.razon_social as proveedor_habitual, a.stock_minimo, a.activo
        from stg_articulos a
        left join stg_proveedores p on p.proveedor_id = a.proveedor_habitual_id""",
    "dim_proveedor": """
        select p.proveedor_id, p.razon_social, p.cuit, p.provincia, p.rubro, p.condicion_compra_id,
            cc.descripcion as condicion_compra, cc.dias_plazo as plazo_pago_dias, p.activo,
            p.fecha_alta
        from stg_proveedores p
        left join stg_condiciones_compra cc using (condicion_compra_id)""",
    "fct_ventas": """
        select i.comprobante, i.renglon, c.fecha_emision as fecha,
            substr(c.fecha_emision, 1, 7) || '-01' as mes, c.cliente_id, c.vendedor_id,
            i.articulo_id, i.deposito, i.cantidad,
            round(i.cantidad * i.precio_unitario * (1 - i.bonificacion_pct / 100.0), 2)
                as importe_neto,
            round(i.cantidad * i.costo_unitario, 2) as costo,
            round(i.cantidad * i.precio_unitario * (1 - i.bonificacion_pct / 100.0)
                - i.cantidad * i.costo_unitario, 2) as margen
        from stg_ventas_items i
        join stg_ventas_comprobantes c using (comprobante)
        where c.tipo = 'factura' and not c.anulado""",
    "fct_cuenta_corriente": "select * from stg_cc_clientes",
    "fct_compras": """
        select i.compra_id, i.renglon, c.proveedor_id, c.comprobante, c.fecha_emision as fecha,
            substr(c.fecha_emision, 1, 7) || '-01' as mes, i.articulo_id, i.deposito, i.cantidad,
            i.costo_unitario, round(i.cantidad * i.costo_unitario, 2) as importe_neto
        from stg_compras_items i
        join stg_compras_comprobantes c using (compra_id)
        where c.tipo = 'factura' and not c.anulado""",
    "fct_cuenta_corriente_proveedores": "select * from stg_cc_proveedores",
    "fct_tesoreria": """
        select c.tesoreria_id, v.renglon, c.fecha, substr(c.fecha, 1, 7) || '-01' as mes, c.tipo,
            c.comprobante, c.cliente_id, c.proveedor_id, c.concepto, v.medio_pago_id,
            m.descripcion as medio_pago, v.cuenta_tesoreria_id, t.descripcion as cuenta_tesoreria,
            case when c.tipo in ('orden de pago', 'gasto', 'impuesto') then -1 else 1 end as signo,
            v.importe, v.nro_valor, v.fecha_acreditacion
        from stg_tesoreria_valores v
        join stg_tesoreria_comprobantes c using (tesoreria_id)
        join stg_medios_pago m using (medio_pago_id)
        join stg_cuentas_tesoreria t using (cuenta_tesoreria_id)
        where not c.anulado""",
    "fct_libro_diario": """
        select a.asiento_id, l.renglon, a.fecha, substr(a.fecha, 1, 7) || '-01' as mes, a.origen,
            a.referencia, a.descripcion, l.cuenta, p.descripcion as cuenta_descripcion,
            p.tipo as cuenta_tipo, l.debe, l.haber
        from stg_asiento_lineas l
        join stg_asientos a using (asiento_id)
        join stg_plan_cuentas p using (cuenta)""",
    "fct_stock": """
        select s.articulo_id, a.descripcion, a.rubro, s.deposito, s.cantidad
        from stg_stock s
        join stg_articulos a using (articulo_id)""",
}

Q_RELACIONES = """
    select n.nspname, c.relname, coalesce(obj_description(c.oid, 'pg_class'), '')
    from pg_class c join pg_namespace n on n.oid = c.relnamespace
    where n.nspname = any(%s) and c.relkind in ('r', 'v', 'm')
    order by 1, 2"""

Q_COLUMNAS = """
    select a.attname, format_type(a.atttypid, a.atttypmod),
        coalesce(col_description(a.attrelid, a.attnum), '')
    from pg_attribute a
    join pg_class c on c.oid = a.attrelid
    join pg_namespace n on n.oid = c.relnamespace
    where n.nspname = %s and c.relname = %s and a.attnum > 0 and not a.attisdropped
    order by a.attnum"""


def tipo_sqlite(tipo_pg: str) -> str:
    if tipo_pg in ("integer", "bigint", "smallint", "boolean"):
        return "INTEGER"
    if tipo_pg.startswith("numeric") or tipo_pg in ("double precision", "real"):
        return "REAL"
    return "TEXT"


def convertir(v: object) -> object:
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, decimal.Decimal):
        return float(v)
    if isinstance(v, dt.datetime):
        return v.isoformat(sep=" ", timespec="seconds")
    if isinstance(v, dt.date):
        return v.isoformat()
    return v


def comillas(nombre: str) -> str:
    return '"' + nombre.replace('"', '""') + '"'


def exportar(destino: Path) -> None:
    lite = sqlite3.connect(":memory:")
    lite.execute(
        "create table _tablas (esquema text, nombre text primary key, tipo text, descripcion text)"
    )
    lite.execute(
        "create table _columnas (tabla text, posicion integer, columna text, tipo text, "
        "descripcion text, primary key (tabla, posicion))"
    )
    with psycopg.connect(options="-c default_transaction_read_only=on") as pg:
        hoy = pg.execute("select current_date").fetchone()[0].isoformat()
        relaciones = pg.execute(Q_RELACIONES, (list(ESQUEMAS),)).fetchall()
        vistas = []
        for esquema, nombre, descripcion in relaciones:
            columnas = pg.execute(Q_COLUMNAS, (esquema, nombre)).fetchall()
            if nombre in VISTAS:
                vistas.append((esquema, nombre, descripcion, columnas))
                continue
            definicion = ", ".join(f"{comillas(c)} {tipo_sqlite(t)}" for c, t, _ in columnas)
            lite.execute(f"create table {comillas(nombre)} ({definicion})")
            filas = pg.execute(
                sql.SQL("select * from {}.{}").format(
                    sql.Identifier(esquema), sql.Identifier(nombre)
                )
            ).fetchall()
            marcas = ",".join("?" * len(columnas))
            lite.executemany(
                # El nombre sale del catálogo de Postgres y va entre comillas dobles.
                f"insert into {comillas(nombre)} values ({marcas})",  # noqa: S608
                [[convertir(v) for v in fila] for fila in filas],
            )
            catalogar(lite, esquema, nombre, descripcion, columnas)
            print(f"{esquema}.{nombre}: {len(filas)} filas")

        for esquema, nombre, descripcion, columnas in vistas:
            lite.execute(f"create view {comillas(nombre)} as {VISTAS[nombre].format(hoy=hoy)}")
            en_vista = [r[1] for r in lite.execute(f"pragma table_info({comillas(nombre)})")]
            if en_vista != [c for c, _, _ in columnas]:
                raise SystemExit(f"{nombre}: las columnas no coinciden con Postgres")
            n_pg = pg.execute(
                sql.SQL("select count(*) from {}.{}").format(
                    sql.Identifier(esquema), sql.Identifier(nombre)
                )
            ).fetchone()[0]
            n_lite = lite.execute(f"select count(*) from {comillas(nombre)}").fetchone()[0]  # noqa: S608
            if n_pg != n_lite:
                raise SystemExit(f"{nombre}: {n_pg} filas en Postgres y {n_lite} en la vista")
            catalogar(lite, esquema, nombre, descripcion, columnas)
            print(f"{esquema}.{nombre}: vista ({n_lite} filas)")

        ventas_pg = pg.execute("select sum(importe_neto) from marts.fct_ventas").fetchone()[0]
    ventas_lite = lite.execute("select sum(importe_neto) from fct_ventas").fetchone()[0]
    # SQLite suma en punto flotante: se tolera la diferencia de redondeo.
    if abs(float(ventas_pg) - ventas_lite) > 1:
        raise SystemExit(f"Las ventas no coinciden: {ventas_pg} y {ventas_lite}")

    # D1 no acepta BEGIN/COMMIT en un import: cada archivo ya corre como una unidad.
    with destino.open("w", encoding="utf-8") as f:
        for linea in lite.iterdump():
            if linea in ("BEGIN TRANSACTION;", "COMMIT;"):
                continue
            f.write(linea + "\n")
    print(f"Listo: {destino} ({destino.stat().st_size / 1e6:.1f} MB)")


def catalogar(lite, esquema, nombre, descripcion, columnas) -> None:
    tipo = "vista" if esquema == "staging" else "tabla"
    lite.execute("insert into _tablas values (?, ?, ?, ?)", (esquema, nombre, tipo, descripcion))
    lite.executemany(
        "insert into _columnas values (?, ?, ?, ?, ?)",
        [(nombre, i, c, t, d) for i, (c, t, d) in enumerate(columnas, start=1)],
    )


if __name__ == "__main__":
    exportar(Path(sys.argv[1] if len(sys.argv) > 1 else "datos.sql"))
