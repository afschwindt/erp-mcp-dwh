"""Política de crédito como código: reglas en YAML, evaluación pura y testeable."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from importlib import resources
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Politica(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: int = Field(ge=1)
    antiguedad_minima_dias: int = Field(ge=0, le=3650)
    max_dias_vencido: int = Field(ge=0, le=365)
    tolerancia_vencido: Decimal = Field(ge=0)
    uso_limite_revisar: Decimal = Field(gt=0, le=5)
    uso_limite_rechazar: Decimal = Field(gt=0, le=5)
    importe_revision_manual: Decimal = Field(gt=0)

    @model_validator(mode="after")
    def _umbrales(self) -> Politica:
        if self.uso_limite_rechazar < self.uso_limite_revisar:
            raise ValueError("uso_limite_rechazar no puede ser menor que uso_limite_revisar")
        return self


def cargar_politica(path: str | Path | None = None) -> Politica:
    path = path or os.environ.get("CREDIT_POLICY_FILE")
    if path:
        texto = Path(path).read_text(encoding="utf-8")
    else:
        texto = resources.files("erpdemo").joinpath("politica_credito.yaml").read_text("utf-8")
    return Politica.model_validate(yaml.safe_load(texto))


class Decision(StrEnum):
    APROBAR = "aprobar"
    REVISAR = "revisar"
    RECHAZAR = "rechazar"


_PESO = {Decision.APROBAR: 0, Decision.REVISAR: 1, Decision.RECHAZAR: 2}


def pesos(valor: Decimal, decimales: int = 2) -> str:
    """Formato argentino: $ 1.234.567,89"""
    texto = f"{valor:,.{decimales}f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"$ {texto}"


@dataclass(frozen=True)
class EstadoCliente:
    activo: bool
    antiguedad_dias: int
    limite_credito: Decimal
    saldo: Decimal
    vencido_fuera_de_plazo: Decimal
    max_dias_vencido: int


@dataclass
class Evaluacion:
    decision: Decision = Decision.APROBAR
    motivos: list[str] = field(default_factory=list)
    uso_limite_con_pedido: Decimal | None = None

    def marcar(self, decision: Decision, motivo: str) -> None:
        self.motivos.append(motivo)
        if _PESO[decision] > _PESO[self.decision]:
            self.decision = decision


def evaluar(estado: EstadoCliente, importe: Decimal, p: Politica) -> Evaluacion:
    ev = Evaluacion()

    if not estado.activo:
        ev.marcar(Decision.RECHAZAR, "El cliente está inactivo.")

    if estado.vencido_fuera_de_plazo > p.tolerancia_vencido:
        ev.marcar(
            Decision.RECHAZAR,
            f"Tiene {pesos(estado.vencido_fuera_de_plazo)} vencidos hace más de "
            f"{p.max_dias_vencido} días (máximo atraso: {estado.max_dias_vencido} días).",
        )

    if estado.limite_credito <= 0:
        ev.marcar(Decision.REVISAR, "El cliente no tiene límite de crédito asignado.")
    else:
        uso = (estado.saldo + importe) / estado.limite_credito
        ev.uso_limite_con_pedido = uso.quantize(Decimal("0.0001"))
        if uso > p.uso_limite_rechazar:
            ev.marcar(Decision.RECHAZAR, f"Con este pedido usaría el {uso:.0%} del límite.")
        elif uso > p.uso_limite_revisar:
            ev.marcar(Decision.REVISAR, f"Con este pedido usaría el {uso:.0%} del límite.")

    if estado.antiguedad_dias < p.antiguedad_minima_dias:
        ev.marcar(Decision.REVISAR, f"Cliente con {estado.antiguedad_dias} días de antigüedad.")

    if importe > p.importe_revision_manual:
        ev.marcar(
            Decision.REVISAR,
            f"El importe supera {pesos(p.importe_revision_manual, 0)}: requiere revisión manual.",
        )

    if not ev.motivos:
        ev.motivos.append("Cumple todas las condiciones de la política.")
    return ev
