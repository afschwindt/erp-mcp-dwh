import pytest

from erpdemo.sqlguard import ConsultaRechazada, validar

PERMITIDAS = frozenset(
    {
        "dim_cliente",
        "marts.dim_cliente",
        "fct_ventas",
        "marts.fct_ventas",
        "stg_clientes",
        "staging.stg_clientes",
    }
)


@pytest.mark.parametrize(
    "consulta",
    [
        "SELECT * FROM dim_cliente",
        "select cliente_id from marts.dim_cliente where activo",
        "SELECT c.razon_social, sum(v.importe_neto) FROM fct_ventas v JOIN dim_cliente c "
        "USING (cliente_id) GROUP BY 1 ORDER BY 2 DESC",
        "WITH t AS (SELECT cliente_id FROM staging.stg_clientes) SELECT count(*) FROM t",
        "SELECT * FROM generate_series(1, 3) AS g",
        "SELECT 1 FROM dim_cliente UNION SELECT 2 FROM fct_ventas",
        "SELECT '50%' AS texto FROM dim_cliente",
        "SELECT * FROM dim_cliente;",
    ],
)
def test_consultas_validas(consulta):
    assert validar(consulta, PERMITIDAS)


@pytest.mark.parametrize(
    ("consulta", "motivo"),
    [
        ("", "vacía"),
        ("DELETE FROM dim_cliente", "Solo se permiten"),
        ("UPDATE dim_cliente SET activo = false", "Solo se permiten"),
        ("INSERT INTO dim_cliente VALUES (1)", "Solo se permiten"),
        ("DROP TABLE dim_cliente", "Solo se permiten"),
        ("COPY dim_cliente TO STDOUT", "Solo se permiten"),
        ("SET statement_timeout = 0", "Solo se permiten"),
        ("SELECT 1; DELETE FROM dim_cliente", "una sola consulta"),
        ("SELECT * FROM dim_cliente FOR UPDATE", "no permitida"),
        ("SELECT * INTO copia FROM dim_cliente", "no permitida"),
        ("WITH x AS (DELETE FROM dim_cliente RETURNING *) SELECT * FROM x", "no permitida"),
        ("SELECT * FROM raw.cli_maestro", "esquemas"),
        ("SELECT * FROM pg_catalog.pg_authid", "esquemas"),
        ("SELECT * FROM pg_authid", "no existe"),
        ("SELECT * FROM information_schema.tables", "esquemas"),
        ("SELECT * FROM otra_base.marts.dim_cliente", "base de datos"),
        ("SELECT * FROM tabla_inventada", "no existe"),
        ("SELECT pg_sleep(10)", "pg_sleep"),
        ("SELECT pg_read_file('/etc/passwd')", "pg_read_file"),
        ("SELECT lo_import('/etc/passwd')", "lo_import"),
        ("SELECT current_setting('data_directory')", "current_setting"),
        ("SELECT set_config('statement_timeout', '0', false)", "set_config"),
        ("SELECT query_to_xml('select * from raw.cli_maestro', true, true, '')", "query_to_xml"),
        ("SELECT nextval('una_secuencia')", "nextval"),
        ("SELECT * FROM", "interpretar"),
    ],
)
def test_consultas_rechazadas(consulta, motivo):
    with pytest.raises(ConsultaRechazada, match=motivo):
        validar(consulta, PERMITIDAS)


def test_largo_maximo():
    with pytest.raises(ConsultaRechazada, match="caracteres"):
        consulta = "SELECT 1 FROM dim_cliente WHERE " + " OR ".join(["true"] * 2000)  # noqa: S608
        validar(consulta, PERMITIDAS)
