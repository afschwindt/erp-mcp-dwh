"""Validación de consultas SQL antes de enviarlas a la base.

Es la segunda barrera, no la primera. La primera es PostgreSQL: el rol del
servidor solo puede leer los esquemas staging y marts, sus transacciones son de
solo lectura y tienen timeout. Esta validación corta antes de llegar a la base
lo que igual sería rechazado (y lo que no debería intentarse), y le devuelve al
modelo un error que entiende.
"""

from __future__ import annotations

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

ESQUEMAS = frozenset({"staging", "marts"})
MAX_LARGO = 8000

_NODOS_PROHIBIDOS = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Merge,
    exp.Create,
    exp.Drop,
    exp.Alter,
    exp.Command,
    exp.Into,
    exp.Copy,
    exp.Lock,
    exp.Set,
    exp.Transaction,
    exp.Commit,
    exp.Rollback,
    exp.Grant,
    exp.Revoke,
    exp.TruncateTable,
)

# Funciones que leen archivos o configuración, ejecutan SQL dentro de SQL,
# bloquean, o tocan secuencias. pg_* y lo_* se rechazan por prefijo.
_FUNCIONES_PROHIBIDAS = frozenset(
    {
        "current_setting",
        "set_config",
        "dblink",
        "dblink_exec",
        "nextval",
        "setval",
        "currval",
        "lastval",
        "txid_current",
        "version",
        "inet_server_addr",
        "inet_server_port",
        "inet_client_addr",
        "query_to_xml",
        "query_to_xml_and_xmlschema",
        "query_to_xmlschema",
        "cursor_to_xml",
        "cursor_to_xmlschema",
        "table_to_xml",
        "table_to_xml_and_xmlschema",
        "table_to_xmlschema",
        "schema_to_xml",
        "schema_to_xml_and_xmlschema",
        "schema_to_xmlschema",
        "database_to_xml",
        "database_to_xml_and_xmlschema",
        "database_to_xmlschema",
    }
)


class ConsultaRechazada(ValueError):
    pass


def _nombre_funcion(f: exp.Func) -> str:
    return (f.name if isinstance(f, exp.Anonymous) else f.sql_name()).lower()


def validar(texto: str, permitidas: frozenset[str]) -> str:
    """Devuelve la consulta lista para ejecutar, o lanza ConsultaRechazada.

    `permitidas` son los nombres de tablas y vistas que el rol puede leer, con y
    sin esquema ("dim_cliente" y "marts.dim_cliente").
    """
    consulta = texto.strip().rstrip(";").strip()
    if not consulta:
        raise ConsultaRechazada("La consulta está vacía.")
    if len(consulta) > MAX_LARGO:
        raise ConsultaRechazada(f"La consulta supera los {MAX_LARGO} caracteres.")

    try:
        sentencias = [s for s in sqlglot.parse(consulta, read="postgres") if s is not None]
    except SqlglotError as exc:
        raise ConsultaRechazada(f"No se pudo interpretar la consulta: {exc}") from None
    if len(sentencias) != 1:
        raise ConsultaRechazada("Enviá una sola consulta por vez.")
    arbol = sentencias[0]

    if not isinstance(arbol, exp.Query):
        raise ConsultaRechazada("Solo se permiten consultas SELECT (o WITH ... SELECT).")
    if prohibido := arbol.find(*_NODOS_PROHIBIDOS):
        raise ConsultaRechazada(
            f"La consulta incluye una operación no permitida ({prohibido.key})."
        )

    for f in arbol.find_all(exp.Func):
        nombre = _nombre_funcion(f)
        if nombre.startswith(("pg_", "lo_")) or nombre in _FUNCIONES_PROHIBIDAS:
            raise ConsultaRechazada(f"La función {nombre} no está permitida.")

    ctes = {c.alias_or_name.lower() for c in arbol.find_all(exp.CTE)}
    for t in arbol.find_all(exp.Table):
        if isinstance(t.this, exp.Func):
            continue  # función de tabla (generate_series): ya revisada arriba
        nombre, esquema = t.name.lower(), t.db.lower()
        if t.catalog:
            raise ConsultaRechazada(f"No se permite indicar la base de datos ({t.sql()}).")
        if not esquema and nombre in ctes:
            continue
        if esquema and esquema not in ESQUEMAS:
            raise ConsultaRechazada(
                f"Solo se pueden consultar los esquemas {', '.join(sorted(ESQUEMAS))}."
            )
        completo = f"{esquema}.{nombre}" if esquema else nombre
        if completo not in permitidas:
            raise ConsultaRechazada(
                f"La tabla {completo} no existe o no está disponible. Usá describir_datos."
            )
    return consulta
