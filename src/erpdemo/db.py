"""Acceso de solo lectura al DWH para el servidor MCP."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

import psycopg
from psycopg import sql
from psycopg.rows import dict_row, tuple_row

from erpdemo.config import DbConfig

MAX_FILAS = 200
MAX_TEXTO_CELDA = 300

# Defensa en profundidad: el rol ya tiene estos valores por defecto en la base.
_OPCIONES = (
    "-c default_transaction_read_only=on -c statement_timeout=5000 -c search_path=marts,staging"
)


def _a_json(valor: Any) -> Any:
    if isinstance(valor, Decimal):
        return float(round(valor, 4))
    if isinstance(valor, date | datetime):
        return valor.isoformat()
    if isinstance(valor, str) and len(valor) > MAX_TEXTO_CELDA:
        return valor[:MAX_TEXTO_CELDA] + "…"
    return valor


class Dwh:
    def __init__(self, cfg: DbConfig) -> None:
        self._cfg = cfg

    def _conectar(self) -> psycopg.Connection:
        conn = psycopg.connect(
            **self._cfg.connect_kwargs("erp-mcp"), options=_OPCIONES, row_factory=dict_row
        )
        conn.read_only = True
        return conn

    def consultar(
        self,
        query: sql.Composable | str,
        params: dict[str, Any] | None = None,
        max_filas: int = MAX_FILAS,
    ) -> tuple[list[dict[str, Any]], bool]:
        """Devuelve (filas, truncado). Nunca más de max_filas."""
        with self._conectar() as conn, conn.cursor() as cur:
            cur.execute(query, params or {})
            filas = cur.fetchmany(max_filas + 1)
        truncado = len(filas) > max_filas
        return [{k: _a_json(v) for k, v in f.items()} for f in filas[:max_filas]], truncado

    def una_fila(
        self, query: sql.Composable | str, params: dict[str, Any]
    ) -> dict[str, Any] | None:
        with self._conectar() as conn, conn.cursor() as cur:
            cur.execute(query, params)
            return cur.fetchone()

    def consultar_sql(self, consulta: str, max_filas: int) -> tuple[list[str], list[list], bool]:
        """Ejecuta una consulta ya validada por sqlguard. Devuelve (columnas, filas, truncado).

        Se envuelve como subconsulta con LIMIT: así nunca corre más de una sentencia
        y nunca devuelve más filas que las pedidas.
        """
        # La consulta viene validada por sqlguard y corre con un rol de solo lectura.
        envuelta = sql.SQL("SELECT * FROM (\n{}\n) AS consulta LIMIT {}").format(
            sql.SQL(consulta), sql.Literal(int(max_filas) + 1)
        )
        with self._conectar() as conn, conn.cursor(row_factory=tuple_row) as cur:
            cur.execute(envuelta)
            columnas = [d.name for d in cur.description or []]
            filas = cur.fetchall()
        truncado = len(filas) > max_filas
        return columnas, [[_a_json(v) for v in f] for f in filas[:max_filas]], truncado

    def ping(self) -> None:
        with self._conectar() as conn:
            conn.execute("SELECT 1")
