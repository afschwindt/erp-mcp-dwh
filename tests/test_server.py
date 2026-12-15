import asyncio
import inspect
from datetime import date

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from psycopg import sql

from erpdemo import server
from erpdemo.policy import cargar_politica


class DwhFalso:
    def __init__(self):
        self.consultas = []

    def _texto(self, query):
        return query if isinstance(query, str) else query.as_string()

    def consultar(self, query, params=None, max_filas=200):
        self.consultas.append((self._texto(query), params))
        return [], False

    def una_fila(self, query, params):
        self.consultas.append((self._texto(query), params))
        return {"clientes": 0, "total": 0}


@pytest.fixture
def dwh(monkeypatch):
    falso = DwhFalso()
    monkeypatch.setattr(server.ctx, "dwh", falso, raising=False)
    monkeypatch.setattr(server.ctx, "politica", cargar_politica(), raising=False)
    return falso


def llamar(nombre, args):
    return asyncio.run(server.mcp.call_tool(nombre, args))


def herramientas():
    return asyncio.run(server.mcp.list_tools())


def test_todas_las_herramientas_son_de_solo_lectura():
    for h in herramientas():
        assert h.annotations.read_only_hint is True, h.name
        assert h.annotations.open_world_hint is False, h.name


def test_solo_consultar_sql_recibe_sql():
    for h in herramientas():
        props = set(h.input_schema.get("properties", {}))
        if h.name == "consultar_sql":
            assert props == {"sql", "limite"}
        else:
            assert not props & {"sql", "query", "consulta"}, h.name


def test_consultar_sql_valida_antes_de_ejecutar(dwh, monkeypatch):
    monkeypatch.setattr(server.ctx, "permitidas", frozenset({"dim_cliente"}), raising=False)
    ejecutadas = []
    monkeypatch.setattr(
        dwh, "consultar_sql", lambda c, n: ejecutadas.append(c) or ([], [], False), raising=False
    )
    with pytest.raises(ToolError, match="permitida"):
        llamar("consultar_sql", {"sql": "SELECT pg_read_file('/etc/passwd')"})
    with pytest.raises(ToolError, match="Solo se permiten"):
        llamar("consultar_sql", {"sql": "DELETE FROM dim_cliente"})
    assert ejecutadas == []
    llamar("consultar_sql", {"sql": "SELECT count(*) FROM dim_cliente;"})
    assert ejecutadas == ["SELECT count(*) FROM dim_cliente"]


def test_consultar_sql_limite_maximo(dwh):
    with pytest.raises(ToolError):
        llamar("consultar_sql", {"sql": "SELECT 1 FROM dim_cliente", "limite": 501})


@pytest.mark.parametrize("cliente_id", ["C1", "c00001", "C00001; DROP TABLE x", "' OR 1=1 --"])
def test_codigo_de_cliente_invalido_se_rechaza_antes_de_consultar(dwh, cliente_id):
    with pytest.raises(ToolError):
        llamar("estado_credito", {"cliente_id": cliente_id})
    assert dwh.consultas == []


def test_el_texto_del_usuario_viaja_como_parametro(dwh):
    llamar("buscar_clientes", {"texto": "x' OR '1'='1"})
    query, params = dwh.consultas[0]
    assert "OR '1'='1" not in query
    assert params["patron"] == "%x' OR '1'='1%"


def test_comodines_de_like_se_escapan():
    assert server._patron_like("50%_a\\b") == "%50\\%\\_a\\\\b%"


def test_rango_de_fechas_invertido_o_muy_largo(dwh):
    with pytest.raises(ToolError, match="posterior"):
        llamar("ventas_por_periodo", {"desde": "2026-02-01", "hasta": "2026-01-01"})
    with pytest.raises(ToolError, match="3 años"):
        llamar("top_articulos", {"desde": "2015-01-01", "hasta": "2026-01-01"})
    assert dwh.consultas == []


def test_limite_maximo_de_filas(dwh):
    with pytest.raises(ToolError):
        llamar("clientes_con_deuda_vencida", {"limite": 5000})


def test_agrupacion_fuera_de_la_lista_se_rechaza(dwh):
    with pytest.raises(ToolError):
        llamar(
            "ventas_por_periodo",
            {"desde": "2026-01-01", "hasta": "2026-02-01", "agrupar_por": "1; DROP TABLE x"},
        )


def test_las_agrupaciones_son_fragmentos_fijos():
    for grupo, join in server._GRUPOS.values():
        assert isinstance(grupo, sql.SQL)
        assert isinstance(join, sql.SQL)


def test_el_servidor_no_escribe_ni_lee_raw():
    fuente = inspect.getsource(server)
    for prohibido in ("raw.", "INSERT", "UPDATE ", "DELETE", "DROP"):
        assert prohibido not in fuente


def test_evaluar_pedido_cliente_inexistente(dwh, monkeypatch):
    monkeypatch.setattr(dwh, "una_fila", lambda q, p: None)
    with pytest.raises(ToolError, match="No existe"):
        llamar("evaluar_pedido", {"cliente_id": "C00001", "importe": 1000})


def test_rango_valido_consulta_con_parametros(dwh):
    llamar("ventas_por_periodo", {"desde": "2026-01-01", "hasta": "2026-03-31"})
    _, params = dwh.consultas[0]
    assert params == {"desde": date(2026, 1, 1), "hasta": date(2026, 3, 31)}
