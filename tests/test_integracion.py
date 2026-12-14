"""Pruebas contra el DWH real. Requieren la demo cargada:

make demo
make test-integracion
"""

import asyncio
import os
import sys

import psycopg
import pytest

from erpdemo.config import db_from_env

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def mcp_cfg():
    return db_from_env("DWH", default_db="dwh", default_user="mcp_reader")


@pytest.fixture
def conn(mcp_cfg):
    with psycopg.connect(**mcp_cfg.connect_kwargs("tests")) as c:
        yield c


@pytest.mark.parametrize("tabla", ["raw.cli_maestro", "raw._watermarks", "staging.stg_clientes"])
def test_el_rol_del_servidor_no_ve_raw_ni_staging(conn, tabla):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute(f"SELECT 1 FROM {tabla} LIMIT 1")  # noqa: S608 - nombres fijos del test


def test_el_rol_del_servidor_no_puede_escribir(conn):
    conn.execute("SET default_transaction_read_only = off")
    conn.commit()
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute("DELETE FROM marts.dim_cliente")


def test_el_rol_del_servidor_tiene_timeout(conn):
    with pytest.raises(psycopg.errors.QueryCanceled):
        conn.execute("SELECT pg_sleep(10)")


def test_marts_con_datos(conn):
    n = conn.execute("SELECT count(*) FROM marts.cliente_estado_credito").fetchone()[0]
    assert n > 0


def test_servidor_por_stdio():
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    params = StdioServerParameters(
        command=sys.executable, args=["-m", "erpdemo.server"], env=dict(os.environ)
    )

    async def sesion():
        async with stdio_client(params) as (leer, escribir), ClientSession(leer, escribir) as s:
            await s.initialize()
            nombres = {h.name for h in (await s.list_tools()).tools}
            assert "evaluar_pedido" in nombres
            res = await s.call_tool("clientes_con_deuda_vencida", {"dias_minimos": 30})
            assert not res.is_error
            assert res.structured_content["clientes_total"] >= 1

    asyncio.run(sesion())
