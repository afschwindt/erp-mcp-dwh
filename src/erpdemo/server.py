"""Servidor MCP de solo lectura sobre el data warehouse.

Dos niveles de acceso:

- Herramientas específicas para lo que se consulta todos los días y para lo que
  tiene reglas de negocio (crédito, deuda vencida, ventas). Cada una es una
  consulta parametrizada y probada.
- consultar_sql, para todo lo demás: SELECT sobre las vistas de staging (los datos
  extraídos del ERP, con nombres claros) y las tablas de marts. La consulta se
  valida antes de enviarla (sqlguard) y corre con un rol que solo puede leer
  esos dos esquemas, en transacciones de solo lectura, con timeout y límite de filas.
"""

from __future__ import annotations

import functools
import logging
import sys
import time
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from typing import Annotated, Any, Literal

import psycopg
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from psycopg import sql
from pydantic import Field

from erpdemo import audit, sqlguard
from erpdemo.config import ConfigError, db_from_env
from erpdemo.db import Dwh
from erpdemo.policy import EstadoCliente, Politica, cargar_politica, evaluar

INSTRUCCIONES = """\
Datos de una distribuidora copiados del ERP una vez por día: ventas, compras,
clientes, proveedores, cuentas corrientes, tesorería (cobranzas, pagos, medios de
pago, bancos), contabilidad (plan de cuentas, asientos) y stock. Importes en pesos
argentinos; ventas y compras netas de IVA salvo que se indique.
Usá primero las herramientas específicas. Para cualquier otra pregunta, mirá qué hay
con describir_datos y consultá con consultar_sql (solo SELECT, PostgreSQL).
Usá buscar_clientes para obtener el código de un cliente a partir de su nombre.
Si una respuesta viene con "truncado": true, decilo. Si un dato no está disponible,
decilo en lugar de estimarlo.
evaluar_pedido devuelve una recomendación según la política de crédito: no aprueba
ni registra nada en el ERP.
"""

mcp = MCPServer("erp-dwh", instructions=INSTRUCCIONES, log_level="WARNING")

_SOLO_LECTURA = ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False)
_MAX_RANGO_DIAS = 3 * 366


class _Contexto:
    dwh: Dwh
    politica: Politica
    permitidas: frozenset[str] | None = None


ctx = _Contexto()

ClienteId = Annotated[
    str, Field(pattern=r"^C\d{5}$", description="Código de cliente, por ejemplo C00042")
]
Texto = Annotated[str, Field(min_length=2, max_length=60)]
Limite = Annotated[int, Field(ge=1, le=100)]


def herramienta(fn: Callable[..., dict[str, Any]]) -> Callable[..., dict[str, Any]]:
    """Registra la herramienta en el servidor con auditoría y errores controlados."""

    @functools.wraps(fn)
    def envuelta(**kwargs: Any) -> dict[str, Any]:
        inicio = time.perf_counter()
        try:
            res = fn(**kwargs)
        except ToolError:
            audit.registrar(fn.__name__, kwargs, "rechazada", _ms(inicio))
            raise
        except psycopg.Error as exc:
            audit.registrar(fn.__name__, kwargs, "error_db", _ms(inicio), sqlstate=exc.sqlstate)
            raise ToolError(
                "No se pudo consultar el data warehouse. Probá de nuevo más tarde."
            ) from None
        filas = len(res["filas"]) if isinstance(res.get("filas"), list) else None
        audit.registrar(fn.__name__, kwargs, "ok", _ms(inicio), filas=filas)
        return res

    return mcp.tool(annotations=_SOLO_LECTURA)(envuelta)


def _ms(inicio: float) -> float:
    return (time.perf_counter() - inicio) * 1000


def _validar_rango(desde: date, hasta: date) -> None:
    if desde > hasta:
        raise ToolError("'desde' no puede ser posterior a 'hasta'.")
    if (hasta - desde).days > _MAX_RANGO_DIAS:
        raise ToolError("El rango máximo es de 3 años.")


def _patron_like(texto: str) -> str:
    escapado = texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escapado}%"


@herramienta
def buscar_clientes(texto: Texto, limite: Limite = 10) -> dict[str, Any]:
    """Busca clientes por parte de la razón social. Devuelve código, nombre y provincia."""
    filas, truncado = ctx.dwh.consultar(
        "SELECT cliente_id, razon_social, provincia, activo FROM dim_cliente "
        "WHERE razon_social ILIKE %(patron)s ORDER BY razon_social",
        {"patron": _patron_like(texto)},
        max_filas=limite,
    )
    return {"filas": filas, "truncado": truncado}


_GRUPOS = {
    "mes": (sql.SQL("v.mes"), sql.SQL("")),
    "rubro": (sql.SQL("a.rubro"), sql.SQL("JOIN dim_articulo AS a USING (articulo_id)")),
    "cliente": (sql.SQL("c.razon_social"), sql.SQL("JOIN dim_cliente AS c USING (cliente_id)")),
    "provincia": (sql.SQL("c.provincia"), sql.SQL("JOIN dim_cliente AS c USING (cliente_id)")),
}


@herramienta
def ventas_por_periodo(
    desde: date,
    hasta: date,
    agrupar_por: Literal["mes", "rubro", "cliente", "provincia"] = "mes",
    limite: Limite = 36,
) -> dict[str, Any]:
    """Ventas netas, margen y cantidad de facturas entre dos fechas (inclusive).

    Por mes se ordena cronológicamente; el resto, de mayor a menor venta.
    """
    _validar_rango(desde, hasta)
    grupo, join = _GRUPOS[agrupar_por]
    orden = sql.SQL("1") if agrupar_por == "mes" else sql.SQL("ventas_netas DESC")
    query = sql.SQL(
        "SELECT {grupo} AS {alias}, "
        "round(sum(v.importe_neto), 2) AS ventas_netas, "
        "round(sum(v.margen), 2) AS margen, "
        "round(sum(v.margen) / nullif(sum(v.importe_neto), 0), 4) AS margen_pct, "
        "count(DISTINCT v.comprobante) AS facturas "
        "FROM fct_ventas AS v {join} "
        "WHERE v.fecha BETWEEN %(desde)s AND %(hasta)s "
        "GROUP BY 1 ORDER BY {orden}"
    ).format(grupo=grupo, alias=sql.Identifier(agrupar_por), join=join, orden=orden)
    filas, truncado = ctx.dwh.consultar(query, {"desde": desde, "hasta": hasta}, max_filas=limite)
    return {
        "desde": desde.isoformat(),
        "hasta": hasta.isoformat(),
        "moneda": "ARS, neto de IVA",
        "filas": filas,
        "truncado": truncado,
    }


_CRITERIOS = {"importe": "ventas_netas", "margen": "margen", "cantidad": "unidades"}


@herramienta
def top_articulos(
    desde: date,
    hasta: date,
    criterio: Literal["importe", "margen", "cantidad"] = "importe",
    limite: Limite = 10,
) -> dict[str, Any]:
    """Artículos más vendidos en el período, por importe, margen o unidades."""
    _validar_rango(desde, hasta)
    query = sql.SQL(
        "SELECT a.articulo_id, a.descripcion, a.rubro, "
        "sum(v.cantidad) AS unidades, "
        "round(sum(v.importe_neto), 2) AS ventas_netas, "
        "round(sum(v.margen), 2) AS margen "
        "FROM fct_ventas AS v JOIN dim_articulo AS a USING (articulo_id) "
        "WHERE v.fecha BETWEEN %(desde)s AND %(hasta)s "
        "GROUP BY a.articulo_id, a.descripcion, a.rubro "
        "ORDER BY {orden} DESC"
    ).format(orden=sql.Identifier(_CRITERIOS[criterio]))
    filas, truncado = ctx.dwh.consultar(query, {"desde": desde, "hasta": hasta}, max_filas=limite)
    return {"moneda": "ARS, neto de IVA", "filas": filas, "truncado": truncado}


@herramienta
def clientes_con_deuda_vencida(
    dias_minimos: Annotated[int, Field(ge=0, le=365)] = 60,
    limite: Limite = 20,
) -> dict[str, Any]:
    """Clientes con facturas vencidas hace más de `dias_minimos` días, de mayor a menor deuda."""
    params = {"dias": dias_minimos}
    filas, truncado = ctx.dwh.consultar(
        "SELECT a.cliente_id, c.razon_social, "
        "round(sum(a.pendiente), 2) AS deuda_vencida, "
        "max(a.dias_vencido) AS max_dias_vencido, count(*) AS facturas "
        "FROM fct_comprobantes_abiertos AS a JOIN dim_cliente AS c USING (cliente_id) "
        "WHERE a.dias_vencido > %(dias)s "
        "GROUP BY a.cliente_id, c.razon_social ORDER BY deuda_vencida DESC",
        params,
        max_filas=limite,
    )
    total = ctx.dwh.una_fila(
        "SELECT count(DISTINCT cliente_id) AS clientes, "
        "round(coalesce(sum(pendiente), 0), 2) AS total "
        "FROM fct_comprobantes_abiertos WHERE dias_vencido > %(dias)s",
        params,
    )
    return {
        "dias_minimos": dias_minimos,
        "clientes_total": total["clientes"],
        "deuda_total": float(total["total"]),
        "moneda": "ARS",
        "filas": filas,
        "truncado": truncado,
    }


@herramienta
def estado_credito(cliente_id: ClienteId) -> dict[str, Any]:
    """Saldo, límite, deuda vencida por antigüedad y facturas abiertas de un cliente."""
    estado, _ = ctx.dwh.consultar(
        "SELECT * FROM cliente_estado_credito WHERE cliente_id = %(id)s", {"id": cliente_id}, 1
    )
    if not estado:
        raise ToolError(f"No existe el cliente {cliente_id}.")
    filas, truncado = ctx.dwh.consultar(
        "SELECT comprobante, fecha_emision, fecha_vto, importe, pendiente, dias_vencido "
        "FROM fct_comprobantes_abiertos WHERE cliente_id = %(id)s "
        "ORDER BY fecha_vto",
        {"id": cliente_id},
        max_filas=15,
    )
    return {"cliente": estado[0], "moneda": "ARS", "filas": filas, "truncado": truncado}


@herramienta
def evaluar_pedido(
    cliente_id: ClienteId,
    importe: Annotated[Decimal, Field(gt=0, le=Decimal("10000000000"), decimal_places=2)],
) -> dict[str, Any]:
    """Recomienda aprobar, revisar o rechazar un pedido en cuenta corriente según la
    política de crédito. Es solo una recomendación: no aprueba ni graba nada."""
    p = ctx.politica
    fila = ctx.dwh.una_fila(
        "SELECT e.razon_social, e.activo, e.antiguedad_dias, e.limite_credito, e.saldo, "
        "e.max_dias_vencido, "
        "(SELECT coalesce(sum(a.pendiente), 0) FROM fct_comprobantes_abiertos AS a "
        " WHERE a.cliente_id = e.cliente_id AND a.dias_vencido > %(max_dias)s) "
        "AS vencido_fuera_de_plazo "
        "FROM cliente_estado_credito AS e WHERE e.cliente_id = %(id)s",
        {"id": cliente_id, "max_dias": p.max_dias_vencido},
    )
    if fila is None:
        raise ToolError(f"No existe el cliente {cliente_id}.")
    estado = EstadoCliente(
        activo=fila["activo"],
        antiguedad_dias=fila["antiguedad_dias"],
        limite_credito=fila["limite_credito"],
        saldo=fila["saldo"],
        vencido_fuera_de_plazo=fila["vencido_fuera_de_plazo"],
        max_dias_vencido=fila["max_dias_vencido"],
    )
    ev = evaluar(estado, importe, p)
    return {
        "cliente_id": cliente_id,
        "razon_social": fila["razon_social"],
        "importe_pedido": float(importe),
        "recomendacion": ev.decision.value,
        "motivos": ev.motivos,
        "uso_limite_con_pedido": (
            float(ev.uso_limite_con_pedido) if ev.uso_limite_con_pedido is not None else None
        ),
        "saldo_actual": float(estado.saldo),
        "limite_credito": float(estado.limite_credito),
        "politica_version": p.version,
    }


@herramienta
def stock_disponible(
    texto: Texto,
    deposito: Literal["CENT", "NORT", "SUR"] | None = None,
    limite: Limite = 30,
) -> dict[str, Any]:
    """Stock por depósito de los artículos cuya descripción contiene `texto`
    (o cuyo código es `texto`)."""
    filas, truncado = ctx.dwh.consultar(
        "SELECT articulo_id, descripcion, rubro, deposito, cantidad FROM fct_stock "
        "WHERE (descripcion ILIKE %(patron)s OR articulo_id = upper(%(texto)s)) "
        "AND (%(deposito)s::text IS NULL OR deposito = %(deposito)s) "
        "ORDER BY descripcion, deposito",
        {"patron": _patron_like(texto), "texto": texto, "deposito": deposito},
        max_filas=limite,
    )
    return {"filas": filas, "truncado": truncado}


_RELACIONES = (
    "SELECT n.nspname AS esquema, c.relname AS nombre, "
    "CASE c.relkind WHEN 'v' THEN 'vista' ELSE 'tabla' END AS tipo, "
    "obj_description(c.oid, 'pg_class') AS descripcion "
    "FROM pg_catalog.pg_class AS c JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace "
    "WHERE n.nspname IN ('marts', 'staging') AND c.relkind IN ('r', 'v', 'm') "
    "AND has_table_privilege(c.oid, 'SELECT') "
    "ORDER BY 1, 2"
)


def _permitidas() -> frozenset[str]:
    if ctx.permitidas is None:
        filas, _ = ctx.dwh.consultar(_RELACIONES, max_filas=500)
        nombres = {f["nombre"] for f in filas} | {f"{f['esquema']}.{f['nombre']}" for f in filas}
        ctx.permitidas = frozenset(nombres)
    return ctx.permitidas


@herramienta
def describir_datos(
    tabla: Annotated[
        str | None,
        Field(
            pattern=r"^([a-z_]+\.)?[a-z0-9_]+$",
            description="Nombre de una tabla o vista para ver sus columnas. Vacío: lista todas.",
        ),
    ] = None,
) -> dict[str, Any]:
    """Lista las tablas y vistas disponibles para consultar_sql, con su descripción.
    Con `tabla`, devuelve sus columnas, tipos y descripciones.

    staging: los datos extraídos del ERP, uno a uno, con nombres claros.
    marts: modelos calculados (dimensiones, hechos, saldos, estado de crédito).
    """
    if tabla is None:
        filas, truncado = ctx.dwh.consultar(_RELACIONES, max_filas=500)
        return {"filas": filas, "truncado": truncado}
    esquema, _, nombre = tabla.rpartition(".")
    esquemas = [esquema] if esquema else ["marts", "staging"]
    filas, truncado = ctx.dwh.consultar(
        "SELECT n.nspname AS esquema, a.attname AS columna, "
        "format_type(a.atttypid, a.atttypmod) AS tipo, "
        "col_description(a.attrelid, a.attnum) AS descripcion "
        "FROM pg_catalog.pg_attribute AS a "
        "JOIN pg_catalog.pg_class AS c ON c.oid = a.attrelid "
        "JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace "
        "WHERE n.nspname = ANY(%(esquemas)s) AND n.nspname IN ('marts', 'staging') "
        "AND c.relname = %(nombre)s AND a.attnum > 0 AND NOT a.attisdropped "
        "AND has_table_privilege(c.oid, 'SELECT') "
        "ORDER BY n.nspname, a.attnum",
        {"esquemas": esquemas, "nombre": nombre},
        max_filas=200,
    )
    if not filas:
        raise ToolError(f"No existe la tabla {tabla}. Llamá a describir_datos sin argumentos.")
    return {"tabla": tabla, "filas": filas, "truncado": truncado}


@herramienta
def consultar_sql(
    sql: Annotated[
        str,
        Field(
            min_length=10,
            max_length=sqlguard.MAX_LARGO,
            description="Una consulta SELECT o WITH ... SELECT de PostgreSQL.",
        ),
    ],
    limite: Annotated[int, Field(ge=1, le=500)] = 200,
) -> dict[str, Any]:
    """Ejecuta una consulta de solo lectura sobre las tablas de staging y marts.

    Usala cuando ninguna otra herramienta responde la pregunta. Antes, mirá las
    tablas y columnas con describir_datos. Una sola consulta SELECT; sin funciones
    del sistema (pg_*); máximo 500 filas y 5 segundos. Las tablas se pueden nombrar
    con o sin esquema (marts.dim_cliente o dim_cliente).
    """
    try:
        consulta = sqlguard.validar(sql, _permitidas())
    except sqlguard.ConsultaRechazada as exc:
        raise ToolError(str(exc)) from None
    try:
        columnas, filas, truncado = ctx.dwh.consultar_sql(consulta, limite)
    except psycopg.errors.QueryCanceled:
        raise ToolError("La consulta tardó más de 5 segundos. Simplificala o filtrá más.") from None
    except psycopg.errors.InsufficientPrivilege:
        raise ToolError("La consulta intenta leer datos que no están disponibles.") from None
    except (
        psycopg.errors.SyntaxError,
        psycopg.errors.UndefinedColumn,
        psycopg.errors.UndefinedFunction,
        psycopg.errors.DatatypeMismatch,
        psycopg.errors.InvalidTextRepresentation,
        psycopg.errors.GroupingError,
        psycopg.errors.AmbiguousColumn,
        psycopg.errors.DivisionByZero,
    ) as exc:
        # Errores de la consulta en sí: se devuelven para que el modelo la corrija.
        raise ToolError(f"Error en la consulta: {exc.diag.message_primary}") from None
    return {"columnas": columnas, "filas": filas, "truncado": truncado}


@herramienta
def actualizacion_datos() -> dict[str, Any]:
    """Fecha de la última carga desde el ERP y del último comprobante disponible."""
    filas, _ = ctx.dwh.consultar("SELECT * FROM meta_actualizacion", max_filas=1)
    return filas[0] if filas else {}


def main() -> int:
    logging.basicConfig(level=logging.WARNING, stream=sys.stderr)
    audit.configurar()
    try:
        ctx.dwh = Dwh(db_from_env("DWH", default_db="dwh", default_user="mcp_reader"))
        ctx.politica = cargar_politica()
    except (ConfigError, OSError, ValueError) as exc:
        print(f"Error de configuración: {exc}", file=sys.stderr)
        return 2
    mcp.run("stdio")
    return 0


if __name__ == "__main__":
    sys.exit(main())
