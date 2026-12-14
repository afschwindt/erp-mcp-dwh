from decimal import Decimal

import pytest
from pydantic import ValidationError

from erpdemo.policy import Decision, EstadoCliente, Politica, cargar_politica, evaluar, pesos


@pytest.fixture
def politica() -> Politica:
    return cargar_politica()


def cliente(**cambios) -> EstadoCliente:
    base = {
        "activo": True,
        "antiguedad_dias": 800,
        "limite_credito": Decimal("1000000"),
        "saldo": Decimal("200000"),
        "vencido_fuera_de_plazo": Decimal(0),
        "max_dias_vencido": 0,
    }
    return EstadoCliente(**{**base, **cambios})


def test_cliente_al_dia_se_aprueba(politica):
    ev = evaluar(cliente(), Decimal("100000"), politica)
    assert ev.decision is Decision.APROBAR
    assert ev.uso_limite_con_pedido == Decimal("0.3")


def test_deuda_vencida_fuera_de_plazo_rechaza(politica):
    ev = evaluar(
        cliente(vencido_fuera_de_plazo=Decimal("300000"), max_dias_vencido=75),
        Decimal("10000"),
        politica,
    )
    assert ev.decision is Decision.RECHAZAR
    assert "75 días" in ev.motivos[0]


def test_vencido_menor_a_la_tolerancia_no_rechaza(politica):
    ev = evaluar(cliente(vencido_fuera_de_plazo=Decimal("1000")), Decimal("10000"), politica)
    assert ev.decision is Decision.APROBAR


@pytest.mark.parametrize(
    ("pedido", "esperado"),
    [("600000", Decision.APROBAR), ("700000", Decision.REVISAR), ("950000", Decision.RECHAZAR)],
)
def test_umbrales_de_uso_del_limite(politica, pedido, esperado):
    assert evaluar(cliente(), Decimal(pedido), politica).decision is esperado


def test_la_decision_mas_severa_gana_y_se_listan_todos_los_motivos(politica):
    ev = evaluar(cliente(activo=False, antiguedad_dias=10), Decimal("10000"), politica)
    assert ev.decision is Decision.RECHAZAR
    assert len(ev.motivos) == 2


def test_sin_limite_asignado_pasa_a_revision(politica):
    ev = evaluar(cliente(limite_credito=Decimal(0)), Decimal("10000"), politica)
    assert ev.decision is Decision.REVISAR
    assert ev.uso_limite_con_pedido is None


def test_pedido_grande_requiere_revision_manual(politica):
    ev = evaluar(cliente(limite_credito=Decimal("100000000")), Decimal("6000000"), politica)
    assert ev.decision is Decision.REVISAR
    assert "$ 5.000.000" in ev.motivos[-1]


def test_politica_rechaza_claves_desconocidas(tmp_path):
    archivo = tmp_path / "p.yaml"
    archivo.write_text(
        "version: 1\nantiguedad_minima_dias: 0\nmax_dias_vencido: 0\ntolerancia_vencido: 0\n"
        "uso_limite_revisar: 1\nuso_limite_rechazar: 1\nimporte_revision_manual: 1\n"
        "aprobar_todo: true\n"
    )
    with pytest.raises(ValidationError):
        cargar_politica(archivo)


def test_politica_valida_el_orden_de_los_umbrales(politica):
    with pytest.raises(ValidationError):
        Politica.model_validate(
            {**politica.model_dump(), "uso_limite_revisar": 1.2, "uso_limite_rechazar": 1.0}
        )


def test_formato_pesos():
    assert pesos(Decimal("1234567.891")) == "$ 1.234.567,89"
    assert pesos(Decimal("5000000"), 0) == "$ 5.000.000"
