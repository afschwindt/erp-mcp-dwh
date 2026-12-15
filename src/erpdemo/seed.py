"""Genera datos ficticios en la base del ERP.

Todo es inventado: nombres, CUIT (con dígito verificador inválido a propósito),
importes y comportamiento de pago. El generador es determinístico: con la misma
semilla y la misma fecha produce los mismos datos.

Simula dos años de una distribuidora: ventas y cobranzas con distintos medios de
pago, compras a proveedores y sus pagos, depósitos de cheques, gastos, la
liquidación mensual de IVA, y el asiento contable de cada operación.

    erp-seed                 carga inicial
    erp-seed --simular-dia   agrega la actividad de un día, para probar la carga incremental
"""

from __future__ import annotations

import argparse
import math
import random
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import psycopg
from psycopg import sql

from erpdemo import seed_ref as R
from erpdemo.config import ConfigError, db_from_env

IVA = Decimal("0.21")
CENT = Decimal("0.01")
CERO = Decimal(0)


def _money(value: float | Decimal) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def _habil(d: date) -> date:
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def _cuit_ficticio(rng: random.Random, prefijo: int) -> str:
    """CUIT con formato válido y dígito verificador incorrecto: no puede ser real."""
    cuerpo = f"{prefijo}{rng.randint(10_000_000, 99_999_999)}"
    pesos = [5, 4, 3, 2, 7, 6, 5, 4, 3, 2]
    resto = 11 - sum(int(c) * p for c, p in zip(cuerpo, pesos, strict=True)) % 11
    dv = {11: 0, 10: 9}.get(resto, resto)
    return f"{cuerpo[:2]}-{cuerpo[2:]}-{(dv + 1) % 10}"


def _slug(texto: str) -> str:
    base = texto.lower().replace(" ", "")
    for a, b in zip("áéíóúñ", "aeioun", strict=True):
        base = base.replace(a, b)
    return "".join(c for c in base if c.isalnum())[:24]


class Comp:
    """Comprobante de tesorería: el número se asigna al final, en orden de fecha."""

    __slots__ = (
        "cod_cli",
        "cod_prov",
        "concepto",
        "fecha",
        "id",
        "importe",
        "nro",
        "tipo",
        "valores",
    )

    def __init__(self, tipo: str, fecha: date, concepto: str, *, cod_cli=None, cod_prov=None):
        self.tipo, self.fecha, self.concepto = tipo, fecha, concepto
        self.cod_cli, self.cod_prov = cod_cli, cod_prov
        self.valores: list[tuple] = []
        self.importe = CERO
        self.nro = ""
        self.id = 0

    def valor(self, medio: str, cta: str, importe: Decimal, nro_valor=None, acredita=None) -> None:
        self.valores.append((medio, cta, importe, nro_valor, acredita))
        self.importe += importe


@dataclass
class Cliente:
    cod: str
    razon_social: str
    provincia: str
    localidad: str
    cond_iva: str
    cond_vta: str
    plazo: int
    vendedor: str
    fecha_alta: date
    perfil: str
    peso: float
    deja_de_pagar: date | None = None
    compras: Decimal = CERO
    limite: Decimal = CERO


@dataclass
class Proveedor:
    cod: str
    razon_social: str
    rubro: str
    cond_cpa: str
    plazo: int
    provincia: str
    pv: int
    numero: int = 0


@dataclass
class Articulo:
    cod: str
    descripcion: str
    rubro: str
    unidad: str
    precio: Decimal
    costo: Decimal
    peso: float
    proveedor: str = ""


@dataclass
class Libro:
    """Acumula asientos y verifica que cada uno balancee."""

    asientos: list[tuple] = field(default_factory=list)

    def asiento(self, fecha: date, origen: str, ref: Any, desc: str, lineas: list[tuple]) -> None:
        lineas = [(c, _money(d), _money(h)) for c, d, h in lineas if d or h]
        debe = sum(d for _, d, _ in lineas)
        haber = sum(h for _, _, h in lineas)
        if debe != haber:
            raise AssertionError(f"Asiento desbalanceado ({ref}): {debe} != {haber}")
        self.asientos.append((fecha, origen, ref, desc, lineas))


class Generador:
    def __init__(self, hoy: date, semilla: int) -> None:
        self.hoy = hoy
        # Datos de prueba reproducibles: no se usa para nada criptográfico.
        self.rng = random.Random(semilla)  # noqa: S311  # nosec B311
        self.desde = hoy - timedelta(days=730)
        self.tope = datetime.now() - timedelta(hours=1)
        self.libro = Libro()
        self.tes: list[Comp] = []

    def ts(self, d: date) -> datetime:
        # fecha_mod con hora de oficina, como si el ERP lo hubiera grabado ese día
        hora = datetime.combine(d, time(9)) + timedelta(minutes=self.rng.randint(0, 540))
        return min(hora, self.tope)

    # Maestros --------------------------------------------------------------

    def clientes(self, cantidad: int = 140) -> list[Cliente]:
        r = self.rng
        usados: set[str] = set()
        provincias, pesos = zip(*R.PROVINCIAS, strict=True)
        perfiles = list(R.PERFILES)
        prob = [R.PERFILES[p][0] for p in perfiles]
        vendedor_de = {p: v[0] for v in R.VENDEDORES for p in v[4]}
        plazos = {c[0]: c[2] for c in R.COND_VENTA}
        out = []
        for i in range(1, cantidad + 1):
            while True:
                nombre = f"{r.choice(R.PREFIJOS)} {r.choice(R.NOMBRES)}{r.choice(R.SUFIJOS)}"
                if nombre not in usados:
                    usados.add(nombre)
                    break
            provincia = r.choices(provincias, pesos)[0]
            cond = r.choices(["CTD", "C15", "C30", "C45", "C60"], [6, 14, 50, 18, 12])[0]
            perfil = "puntual" if cond == "CTD" else r.choices(perfiles, prob)[0]
            cli = Cliente(
                cod=f"C{i:05d}",
                razon_social=nombre,
                provincia=provincia,
                localidad=r.choice(R.LOCALIDADES[provincia]),
                cond_iva=r.choices(["RI", "MT", "EX"], [80, 17, 3])[0],
                cond_vta=cond,
                plazo=plazos[cond],
                vendedor=vendedor_de[provincia],
                fecha_alta=self.hoy - timedelta(days=int(r.triangular(20, 3000, 1200))),
                perfil=perfil,
                peso=r.paretovariate(1.6),
            )
            if perfil == "moroso":
                cli.deja_de_pagar = self.hoy - timedelta(days=r.randint(70, 160))
            out.append(cli)
        return out

    def proveedores(self) -> list[Proveedor]:
        r = self.rng
        conds = {c[0]: c[2] for c in R.COND_COMPRA}
        out, n = [], 0
        for rubro in R.ARTICULOS:
            for _ in range(r.randint(2, 4)):
                n += 1
                cond = r.choices(["CTD", "C30", "C60", "C90"], [5, 50, 35, 10])[0]
                nombre = f"{r.choice(R.PROVEEDORES_NOMBRES)} {r.choice(R.NOMBRES_PRV)}"
                out.append(
                    Proveedor(
                        cod=f"P{n:05d}",
                        razon_social=f"{nombre}{r.choice([' SA', ' SRL'])}",
                        rubro=rubro,
                        cond_cpa=cond,
                        plazo=conds[cond],
                        provincia=r.choice(["Buenos Aires", "Buenos Aires", "Córdoba", "Santa Fe"]),
                        pv=r.randint(1, 30),
                    )
                )
        return out

    def articulos(self, proveedores: list[Proveedor]) -> list[Articulo]:
        r = self.rng
        out, n = [], 0
        for rubro, items in R.ARTICULOS.items():
            del_rubro = [p.cod for p in proveedores if p.rubro == rubro]
            for base, variantes, precio_ref, unidad in items:
                for j, variante in enumerate(variantes):
                    n += 1
                    precio = _money(precio_ref * (1 + 0.35 * j) * r.uniform(0.9, 1.1))
                    out.append(
                        Articulo(
                            cod=f"{rubro[:3].upper()}{n:05d}",
                            descripcion=f"{base} {variante}",
                            rubro=rubro,
                            unidad=unidad,
                            precio=precio,
                            costo=_money(precio * Decimal(str(r.uniform(0.55, 0.74)))),
                            peso=r.paretovariate(1.3),
                            proveedor=r.choice(del_rubro),
                        )
                    )
        return out

    # Tesorería -------------------------------------------------------------

    def cobranza(self, cli: Cliente, fecha: date, total: Decimal) -> Comp:
        r = self.rng
        rc = Comp("RC", fecha, f"Cobranza {cli.razon_social}"[:80], cod_cli=cli.cod)
        resto = total
        if cli.cond_iva == "RI" and r.random() < 0.3:
            ret = _money(total * Decimal(str(r.uniform(0.015, 0.025))))
            rc.valor("RET", "RETEN", ret, f"{r.randint(10**7, 10**8 - 1)}")
            resto -= ret
        medios = ["TRF", "CHQ", "ECH"] + (["EFE"] if total < 1_000_000 else [])
        pesos = [55, 20, 17] + ([8] if total < 1_000_000 else [])
        partes = 2 if resto > 2_000_000 and r.random() < 0.4 else 1
        for k in range(partes):
            imp = resto if k == partes - 1 else _money(resto * Decimal(str(r.uniform(0.3, 0.7))))
            resto -= imp
            medio = r.choices(medios, pesos)[0]
            if medio == "TRF":
                rc.valor("TRF", r.choice(["BCO1", "BCO2"]), imp)
            elif medio == "EFE":
                rc.valor("EFE", "CAJA", imp)
            else:
                acredita = _habil(fecha + timedelta(days=r.randint(10, 45)))
                rc.valor(medio, "CART", imp, f"{r.randint(10**7, 10**8 - 1)}", acredita)
        self.tes.append(rc)
        self.libro.asiento(
            fecha,
            "TES",
            rc,
            rc.concepto,
            [(R.CUENTA_TES[cta], imp, 0) for _, cta, imp, _, _ in rc.valores]
            + [(R.DEUDORES, 0, total)],
        )
        return rc

    def pago(
        self,
        tipo: str,
        fecha: date,
        concepto: str,
        cuenta: str,
        importe: Decimal,
        cta_tes: str = "BCO1",
        cod_prov: str | None = None,
    ) -> Comp:
        c = Comp(tipo, fecha, concepto[:80], cod_prov=cod_prov)
        c.valor("TRF", cta_tes, _money(importe))
        self.tes.append(c)
        self.libro.asiento(
            fecha, "TES", c, c.concepto, [(cuenta, importe, 0), (R.CUENTA_TES[cta_tes], 0, importe)]
        )
        return c


def _copy(cur: psycopg.Cursor, tabla: str, columnas: list[str], filas: list[tuple]) -> None:
    query = sql.SQL("COPY {} ({}) FROM STDIN").format(
        sql.Identifier(tabla), sql.SQL(", ").join(map(sql.Identifier, columnas))
    )
    with cur.copy(query) as copy:
        for fila in filas:
            copy.write_row(fila)


def carga_inicial(conn: psycopg.Connection, hoy: date, semilla: int) -> None:
    g = Generador(hoy, semilla)
    r, ts, libro = g.rng, g.ts, g.libro
    clientes = g.clientes()
    proveedores = g.proveedores()
    articulos = g.articulos(proveedores)
    art_pesos = [a.peso for a in articulos]
    apertura = g.desde - timedelta(days=1)

    saldos_iniciales = [
        (R.CAJA, 3_000_000),
        (R.BANCO_1, 180_000_000),
        (R.BANCO_2, 40_000_000),
        (R.MERCADERIAS, 150_000_000),
    ]
    libro.asiento(
        apertura,
        "APE",
        "APERTURA",
        "Asiento de apertura",
        [(c, v, 0) for c, v in saldos_iniciales]
        + [(R.CAPITAL, 0, sum(v for _, v in saldos_iniciales))],
    )

    cabeceras, detalles, mov_cli = [], [], []
    costo_mes_rubro: dict[tuple[date, str], Decimal] = defaultdict(lambda: CERO)
    iva_df_mes: dict[date, Decimal] = defaultdict(lambda: CERO)
    neto_vendedor_mes: dict[tuple[date, str], Decimal] = defaultdict(lambda: CERO)
    nro_fc = nro_nc = 0
    dia = g.desde
    while dia <= hoy:
        if dia.weekday() < 5:
            activos = [c for c in clientes if c.fecha_alta <= dia]
            pesos = [c.peso for c in activos]
            for _ in range(max(0, int(r.gauss(13, 4)))):
                cli = r.choices(activos, pesos)[0]
                nro_fc += 1
                nro = f"A-0001-{nro_fc:08d}"
                grabado = ts(dia)
                dep = r.choices(R.DEPOSITOS, [60, 25, 15])[0]
                neto = costo = CERO
                for renglon, art in enumerate(
                    r.choices(articulos, art_pesos, k=r.randint(1, 5)), start=1
                ):
                    max_cant = max(1, int(60_000 / float(art.precio) * r.uniform(0.5, 3)))
                    cant = Decimal(r.randint(1, min(max_cant, 80)))
                    bonif = Decimal(r.choice([0, 0, 0, 5, 10]))
                    neto += cant * art.precio * (1 - bonif / 100)
                    costo += cant * art.costo
                    costo_mes_rubro[(dia.replace(day=1), art.rubro)] += cant * art.costo
                    detalles.append(
                        (nro, renglon, art.cod, dep, cant, art.precio, bonif, art.costo, grabado)
                    )
                neto = _money(neto)
                iva = _money(neto * IVA)
                total = neto + iva
                vto = dia + timedelta(days=cli.plazo)
                cabeceras.append(
                    (
                        nro,
                        "FC",
                        cli.cod,
                        cli.vendedor,
                        cli.cond_vta,
                        dia,
                        vto,
                        neto,
                        iva,
                        total,
                        None,
                        grabado,
                    )
                )
                mov_cli.append((cli.cod, dia, "FC", nro, total, vto, grabado))
                libro.asiento(
                    dia,
                    "VTA",
                    nro,
                    f"Factura {nro} {cli.razon_social}"[:120],
                    [
                        (R.DEUDORES, total, 0),
                        (R.VENTAS, 0, neto),
                        (R.IVA_DF, 0, iva),
                        (R.CMV, costo, 0),
                        (R.MERCADERIAS, 0, costo),
                    ],
                )
                iva_df_mes[dia.replace(day=1)] += iva
                neto_vendedor_mes[(dia.replace(day=1), cli.vendedor)] += neto
                cli.compras += total

                if r.random() < 0.03:
                    fecha_nc = dia + timedelta(days=r.randint(1, 10))
                    if fecha_nc <= hoy:
                        nro_nc += 1
                        nc = f"N-0001-{nro_nc:08d}"
                        neto_nc = _money(neto * Decimal(str(r.uniform(0.1, 0.3))))
                        iva_nc = _money(neto_nc * IVA)
                        g_nc = ts(fecha_nc)
                        cabeceras.append(
                            (
                                nc,
                                "NC",
                                cli.cod,
                                cli.vendedor,
                                cli.cond_vta,
                                fecha_nc,
                                fecha_nc,
                                neto_nc,
                                iva_nc,
                                neto_nc + iva_nc,
                                nro,
                                g_nc,
                            )
                        )
                        mov_cli.append(
                            (cli.cod, fecha_nc, "NC", nc, -(neto_nc + iva_nc), None, g_nc)
                        )
                        libro.asiento(
                            fecha_nc,
                            "VTA",
                            nc,
                            f"Nota de crédito {nc}",
                            [
                                (R.DEVOLUCIONES, neto_nc, 0),
                                (R.IVA_DF, iva_nc, 0),
                                (R.DEUDORES, 0, neto_nc + iva_nc),
                            ],
                        )
                        iva_df_mes[fecha_nc.replace(day=1)] -= iva_nc
                        total -= neto_nc + iva_nc

                _, atraso_min, atraso_max = R.PERFILES[cli.perfil]
                pago = (
                    dia
                    if cli.plazo == 0
                    else _habil(max(vto + timedelta(days=r.randint(atraso_min, atraso_max)), dia))
                )
                no_paga = cli.deja_de_pagar is not None and vto >= cli.deja_de_pagar
                if pago <= hoy and not no_paga:
                    rc = g.cobranza(cli, pago, total)
                    mov_cli.append((cli.cod, pago, "RC", rc, -total, None, ts(pago)))
        dia += timedelta(days=1)

    # Depósito de cheques y echeqs: un comprobante por día de acreditación.
    a_depositar: dict[date, list[tuple]] = defaultdict(list)
    for c in list(g.tes):
        for medio, cta, imp, nro_valor, acredita in c.valores:
            if cta == "CART" and acredita <= hoy:
                a_depositar[acredita].append((medio, imp, nro_valor))
    for fecha in sorted(a_depositar):
        dep = Comp("DEP", fecha, "Depósito de valores en Banco cuenta corriente 1")
        for medio, imp, nro_valor in a_depositar[fecha]:
            dep.valor(medio, "BCO1", imp, nro_valor, fecha)
        g.tes.append(dep)
        libro.asiento(
            fecha,
            "TES",
            dep,
            dep.concepto,
            [(R.BANCO_1, dep.importe, 0), (R.VALORES, 0, dep.importe)],
        )

    # El efectivo cobrado en la semana se deposita el viernes.
    efectivo: dict[date, Decimal] = defaultdict(lambda: CERO)
    for c in list(g.tes):
        for medio, _, imp, _, _ in c.valores:
            if medio == "EFE":
                efectivo[_habil(c.fecha + timedelta(days=(4 - c.fecha.weekday()) % 7))] += imp
    for fecha in sorted(efectivo):
        if fecha <= hoy:
            dep = Comp("DEP", fecha, "Depósito de efectivo en Banco cuenta corriente 1")
            dep.valor("EFE", "BCO1", efectivo[fecha])
            g.tes.append(dep)
            libro.asiento(
                fecha,
                "TES",
                dep,
                dep.concepto,
                [(R.BANCO_1, dep.importe, 0), (R.CAJA, 0, dep.importe)],
            )

    # Compras: cada mes se repone lo vendido por rubro, repartido entre sus proveedores.
    cpa_cab, cpa_det, mov_prv = [], [], []
    iva_cf_mes: dict[date, Decimal] = defaultdict(lambda: CERO)
    por_rubro = defaultdict(list)
    for a in articulos:
        por_rubro[a.rubro].append(a)
    id_cpa = 0
    for (mes, rubro), costo in sorted(costo_mes_rubro.items()):
        objetivo = costo * Decimal(str(r.uniform(0.9, 1.08)))
        candidatos = [p for p in proveedores if p.rubro == rubro]
        facturas = r.randint(1, 3)
        for _ in range(facturas):
            prv = r.choice(candidatos)
            fecha = _habil(mes + timedelta(days=r.randint(0, 25)))
            if fecha > hoy:
                continue
            arts = [a for a in por_rubro[rubro] if a.proveedor == prv.cod] or por_rubro[rubro]
            elegidos = r.sample(arts, min(len(arts), r.randint(2, 5)))
            parte = objetivo / facturas / len(elegidos)
            id_cpa += 1
            prv.numero += 1
            nro = f"A-{prv.pv:04d}-{prv.numero:08d}"
            grabado = ts(fecha)
            neto = CERO
            for renglon, art in enumerate(elegidos, start=1):
                costo_u = _money(art.costo * Decimal(str(r.uniform(0.97, 1.03))))
                cant = Decimal(max(1, round(parte / costo_u)))
                neto += cant * costo_u
                cpa_det.append((id_cpa, renglon, art.cod, "CENT", cant, costo_u, grabado))
            neto = _money(neto)
            iva = _money(neto * IVA)
            total = neto + iva
            vto = fecha + timedelta(days=prv.plazo)
            cpa_cab.append(
                (id_cpa, prv.cod, "FC", nro, prv.cond_cpa, fecha, vto, neto, iva, total, grabado)
            )
            mov_prv.append((prv.cod, fecha, "FC", nro, total, vto, grabado))
            libro.asiento(
                fecha,
                "CPA",
                nro,
                f"Factura {nro} {prv.razon_social}"[:120],
                [
                    (R.MERCADERIAS, neto, 0),
                    (R.IVA_CF, iva, 0),
                    (R.PROVEEDORES, 0, total),
                ],
            )
            iva_cf_mes[fecha.replace(day=1)] += iva
            a_pagar = total

            if r.random() < 0.04:
                id_cpa += 1
                fecha_nc = _habil(fecha + timedelta(days=r.randint(3, 20)))
                if fecha_nc <= hoy:
                    neto_nc = _money(neto * Decimal(str(r.uniform(0.05, 0.15))))
                    iva_nc = _money(neto_nc * IVA)
                    nro_nc = f"B-{prv.pv:04d}-{prv.numero:08d}"
                    g_nc = ts(fecha_nc)
                    cpa_cab.append(
                        (
                            id_cpa,
                            prv.cod,
                            "NC",
                            nro_nc,
                            prv.cond_cpa,
                            fecha_nc,
                            fecha_nc,
                            neto_nc,
                            iva_nc,
                            neto_nc + iva_nc,
                            g_nc,
                        )
                    )
                    mov_prv.append(
                        (prv.cod, fecha_nc, "NC", nro_nc, -(neto_nc + iva_nc), None, g_nc)
                    )
                    libro.asiento(
                        fecha_nc,
                        "CPA",
                        nro_nc,
                        f"Nota de crédito {nro_nc}",
                        [
                            (R.PROVEEDORES, neto_nc + iva_nc, 0),
                            (R.MERCADERIAS, 0, neto_nc),
                            (R.IVA_CF, 0, iva_nc),
                        ],
                    )
                    iva_cf_mes[fecha_nc.replace(day=1)] -= iva_nc
                    a_pagar -= neto_nc + iva_nc

            fecha_pago = _habil(vto + timedelta(days=r.randint(-5, 12)))
            fecha_pago = max(fecha_pago, fecha)
            if fecha_pago <= hoy:
                op = g.pago(
                    "OP",
                    fecha_pago,
                    f"Pago a {prv.razon_social}",
                    R.PROVEEDORES,
                    a_pagar,
                    r.choice(["BCO1", "BCO2"]),
                    cod_prov=prv.cod,
                )
                mov_prv.append((prv.cod, fecha_pago, "OP", op, -a_pagar, None, ts(fecha_pago)))

    # Gastos, comisiones e IVA, mes a mes.
    nombres_vend = {v[0]: (v[1], Decimal(str(v[3]))) for v in R.VENDEDORES}
    mes = g.desde.replace(day=1)
    while mes <= hoy:
        for concepto, cuenta, importe, dia_mes, cta in R.GASTOS_FIJOS:
            fecha = _habil(mes.replace(day=dia_mes))
            if g.desde <= fecha <= hoy:
                g.pago("GAS", fecha, concepto, cuenta, _money(importe * r.uniform(0.97, 1.03)), cta)
        viernes = mes + timedelta(days=(4 - mes.weekday()) % 7)
        while viernes.month == mes.month and viernes <= hoy:
            if viernes >= g.desde:
                g.pago(
                    "GAS",
                    viernes,
                    "Fletes de la semana",
                    R.FLETES,
                    _money(r.uniform(280_000, 420_000)),
                    "BCO2",
                )
            viernes += timedelta(days=7)
        anterior = (mes - timedelta(days=1)).replace(day=1)
        fecha = _habil(mes.replace(day=10))
        if fecha <= hoy:
            for cod, (nombre, pct) in nombres_vend.items():
                base = neto_vendedor_mes.get((anterior, cod), CERO)
                if base:
                    g.pago(
                        "GAS", fecha, f"Comisiones {nombre}", R.COMISIONES, _money(base * pct / 100)
                    )
            df, cf = iva_df_mes.get(anterior, CERO), iva_cf_mes.get(anterior, CERO)
            fecha_iva = _habil(mes.replace(day=20))
            if df and fecha_iva <= hoy:
                compensa = min(df, cf)
                libro.asiento(
                    fecha_iva,
                    "TES",
                    "IVA-" + anterior.strftime("%Y%m"),
                    f"Liquidación de IVA {anterior:%m/%Y}",
                    [(R.IVA_DF, compensa, 0), (R.IVA_CF, 0, compensa)],
                )
                if df > cf:
                    g.pago("IMP", fecha_iva, f"Pago de IVA {anterior:%m/%Y}", R.IVA_DF, df - cf)
        fin_mes = (mes + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        fecha = fin_mes - timedelta(days=max(0, fin_mes.weekday() - 4))
        if g.desde <= fecha <= hoy:
            g.pago(
                "GAS",
                fecha,
                "Comisiones y mantenimiento de cuenta",
                R.GASTOS_BANCARIOS,
                _money(r.uniform(120_000, 220_000)),
            )
        mes = (mes + timedelta(days=32)).replace(day=1)

    # Tesorería: cuando un banco baja de 15 millones al cierre del día, se le
    # transfiere desde el otro, como haría el tesorero.
    bancos = (R.BANCO_1, R.BANCO_2)
    neto_dia: dict[date, dict[str, Decimal]] = defaultdict(lambda: defaultdict(lambda: CERO))
    for fecha, _, _, _, lineas in libro.asientos:
        for cuenta, debe, haber in lineas:
            if cuenta in bancos:
                neto_dia[fecha][cuenta] += debe - haber
    saldo = dict.fromkeys(bancos, CERO)
    for fecha in sorted(neto_dia):
        for b in bancos:
            saldo[b] += neto_dia[fecha][b]
        for destino, origen in (bancos, bancos[::-1]):
            if saldo[destino] < 15_000_000 and saldo[origen] > 60_000_000 and fecha >= g.desde:
                monto = _money(min(saldo[origen] - 40_000_000, 40_000_000 - saldo[destino]))
                cta = {R.BANCO_1: "BCO1", R.BANCO_2: "BCO2"}
                tra = Comp("TRA", fecha, f"Transferencia de {cta[origen]} a {cta[destino]}")
                tra.valor("TRF", cta[destino], monto)
                g.tes.append(tra)
                libro.asiento(
                    fecha, "TES", tra, tra.concepto, [(destino, monto, 0), (origen, 0, monto)]
                )
                saldo[destino] += monto
                saldo[origen] -= monto

    # Números e ids en orden de fecha, como los asignaría el sistema.
    orden_tipo = {"RC": 0, "DEP": 1, "TRA": 2, "OP": 3, "GAS": 4, "IMP": 5}
    g.tes.sort(key=lambda c: (c.fecha, orden_tipo[c.tipo]))
    contador: dict[str, int] = defaultdict(int)
    prefijo = {"RC": "R", "OP": "O", "DEP": "D", "TRA": "T", "GAS": "G", "IMP": "I"}
    for i, c in enumerate(g.tes, start=1):
        contador[c.tipo] += 1
        c.id = i
        c.nro = f"{prefijo[c.tipo]}-0001-{contador[c.tipo]:08d}"
    ref = lambda x: x.nro if isinstance(x, Comp) else x  # noqa: E731

    libro.asientos.sort(key=lambda a: (a[0], ["APE", "VTA", "CPA", "TES"].index(a[1])))

    for cli in clientes:
        meses = max(1, min(24, (hoy - cli.fecha_alta).days // 30))
        mensual = float(cli.compras) / meses
        cli.limite = Decimal(
            max(500_000, math.ceil(mensual * r.uniform(2.2, 4.0) / 100_000) * 100_000)
        )

    stock = [
        (a.cod, dep, Decimal(max(0, int(r.gauss(120, 90)))), ts(hoy - timedelta(days=1)))
        for a in articulos
        for dep in R.DEPOSITOS
    ]

    with conn.cursor() as cur:
        t0 = ts(g.desde)
        _copy(
            cur,
            "cnt_plan_cuentas",
            ["cod_cuenta", "descripcion", "tipo", "imputable", "cuenta_padre", "fecha_mod"],
            [(*c, t0) for c in R.PLAN_CUENTAS],
        )
        _copy(
            cur,
            "cond_venta",
            [
                "cod_cond_vta",
                "descripcion",
                "dias_plazo",
                "desc_pronto_pago_pct",
                "dias_pronto_pago",
                "fecha_mod",
            ],
            [(*c, t0) for c in R.COND_VENTA],
        )
        _copy(
            cur,
            "cond_compra",
            ["cod_cond_cpa", "descripcion", "dias_plazo", "fecha_mod"],
            [(*c, t0) for c in R.COND_COMPRA],
        )
        _copy(
            cur,
            "vendedores",
            ["cod_vendedor", "nombre", "zona", "comision_pct", "fecha_mod"],
            [(*v[:4], t0) for v in R.VENDEDORES],
        )
        _copy(
            cur,
            "tes_cuentas",
            ["cod_cta_tes", "descripcion", "tipo", "cod_cuenta", "fecha_mod"],
            [(*c, t0) for c in R.TES_CUENTAS],
        )
        _copy(
            cur,
            "medios_pago",
            ["cod_medio", "descripcion", "tipo", "dias_acreditacion", "cod_cuenta", "fecha_mod"],
            [(*m, t0) for m in R.MEDIOS_PAGO],
        )
        _copy(
            cur,
            "cli_maestro",
            [
                "cod_cli",
                "razon_social",
                "cuit",
                "domicilio",
                "localidad",
                "provincia",
                "email",
                "cond_iva",
                "cod_cond_vta",
                "cod_vendedor",
                "categoria",
                "limite_credito",
                "fecha_alta",
                "fecha_mod",
            ],
            [
                (
                    c.cod,
                    c.razon_social,
                    _cuit_ficticio(r, 30),
                    f"{r.choice(R.CALLES)} {r.randint(100, 4800)}",
                    c.localidad,
                    c.provincia,
                    f"administracion@{_slug(c.razon_social)}.example",
                    c.cond_iva,
                    c.cond_vta,
                    c.vendedor,
                    "A" if c.compras > 60_000_000 else "B" if c.compras > 15_000_000 else "C",
                    c.limite,
                    c.fecha_alta,
                    ts(max(c.fecha_alta, g.desde)),
                )
                for c in clientes
            ],
        )
        _copy(
            cur,
            "prv_maestro",
            [
                "cod_prov",
                "razon_social",
                "cuit",
                "provincia",
                "rubro",
                "cod_cond_cpa",
                "email",
                "fecha_alta",
                "fecha_mod",
            ],
            [
                (
                    p.cod,
                    p.razon_social,
                    _cuit_ficticio(r, 30),
                    p.provincia,
                    p.rubro,
                    p.cond_cpa,
                    f"ventas@{_slug(p.razon_social)}.example",
                    g.desde - timedelta(days=400),
                    t0,
                )
                for p in proveedores
            ],
        )
        _copy(
            cur,
            "art_maestro",
            [
                "cod_art",
                "descripcion",
                "rubro",
                "unidad",
                "precio_lista",
                "costo",
                "cod_prov_habitual",
                "stock_minimo",
                "fecha_mod",
            ],
            [
                (
                    a.cod,
                    a.descripcion,
                    a.rubro,
                    a.unidad,
                    a.precio,
                    a.costo,
                    a.proveedor,
                    Decimal(r.choice([10, 20, 30, 50])),
                    t0,
                )
                for a in articulos
            ],
        )
        _copy(
            cur,
            "vta_cabecera",
            [
                "nro_comp",
                "tipo_comp",
                "cod_cli",
                "cod_vendedor",
                "cod_cond_vta",
                "fecha_emision",
                "fecha_vto",
                "neto",
                "iva",
                "total",
                "nro_comp_asoc",
                "fecha_mod",
            ],
            cabeceras,
        )
        _copy(
            cur,
            "vta_detalle",
            [
                "nro_comp",
                "renglon",
                "cod_art",
                "cod_dep",
                "cantidad",
                "precio_unit",
                "bonif_pct",
                "costo_unit",
                "fecha_mod",
            ],
            detalles,
        )
        _copy(
            cur,
            "cpa_cabecera",
            [
                "id_cpa",
                "cod_prov",
                "tipo_comp",
                "nro_comp",
                "cod_cond_cpa",
                "fecha_emision",
                "fecha_vto",
                "neto",
                "iva",
                "total",
                "fecha_mod",
            ],
            cpa_cab,
        )
        _copy(
            cur,
            "cpa_detalle",
            ["id_cpa", "renglon", "cod_art", "cod_dep", "cantidad", "costo_unit", "fecha_mod"],
            cpa_det,
        )
        _copy(
            cur,
            "tes_comprobantes",
            [
                "id_tes",
                "tipo",
                "nro_comp",
                "fecha",
                "cod_cli",
                "cod_prov",
                "concepto",
                "importe",
                "fecha_mod",
            ],
            [
                (
                    c.id,
                    c.tipo,
                    c.nro,
                    c.fecha,
                    c.cod_cli,
                    c.cod_prov,
                    c.concepto,
                    c.importe,
                    ts(c.fecha),
                )
                for c in g.tes
            ],
        )
        _copy(
            cur,
            "tes_valores",
            [
                "id_tes",
                "renglon",
                "cod_medio",
                "cod_cta_tes",
                "importe",
                "nro_valor",
                "fecha_acreditacion",
                "fecha_mod",
            ],
            [(c.id, k, *v, ts(c.fecha)) for c in g.tes for k, v in enumerate(c.valores, 1)],
        )
        mov_cli.sort(key=lambda m: m[1])
        _copy(
            cur,
            "cc_movimientos",
            ["cod_cli", "fecha", "tipo_mov", "nro_comp", "importe", "fecha_vto", "fecha_mod"],
            [(m[0], m[1], m[2], ref(m[3]), *m[4:]) for m in mov_cli],
        )
        mov_prv.sort(key=lambda m: m[1])
        _copy(
            cur,
            "cc_prv_movimientos",
            ["cod_prov", "fecha", "tipo_mov", "nro_comp", "importe", "fecha_vto", "fecha_mod"],
            [(m[0], m[1], m[2], ref(m[3]), *m[4:]) for m in mov_prv],
        )
        _copy(
            cur,
            "cnt_asientos",
            ["id_asiento", "fecha", "origen", "referencia", "descripcion", "fecha_mod"],
            [
                (i, a[0], a[1], ref(a[2]), a[3], ts(a[0]))
                for i, a in enumerate(libro.asientos, start=1)
            ],
        )
        _copy(
            cur,
            "cnt_asiento_lineas",
            ["id_asiento", "renglon", "cod_cuenta", "debe", "haber", "fecha_mod"],
            [
                (i, k, *linea, ts(a[0]))
                for i, a in enumerate(libro.asientos, start=1)
                for k, linea in enumerate(a[4], start=1)
            ],
        )
        _copy(cur, "stk_saldos", ["cod_art", "cod_dep", "cantidad", "fecha_mod"], stock)
        for tabla, columna in [
            ("cc_movimientos", "id_mov"),
            ("cc_prv_movimientos", "id_mov"),
            ("cpa_cabecera", "id_cpa"),
            ("tes_comprobantes", "id_tes"),
            ("cnt_asientos", "id_asiento"),
        ]:
            cur.execute(
                sql.SQL("SELECT setval(pg_get_serial_sequence(%s, %s), max({c})) FROM {t}").format(
                    c=sql.Identifier(columna), t=sql.Identifier(tabla)
                ),
                (f"erp.{tabla}", columna),
            )

    print(
        f"Clientes: {len(clientes)}  Proveedores: {len(proveedores)}  Artículos: {len(articulos)}\n"
        f"Comprobantes de venta: {len(cabeceras)}  de compra: {len(cpa_cab)}  "
        f"de tesorería: {len(g.tes)}  Asientos: {len(libro.asientos)}",
        file=sys.stderr,
    )


def simular_dia(conn: psycopg.Connection, hoy: date, semilla: int) -> None:
    """Agrega facturas del día con su asiento, y modifica algunos maestros."""
    r = random.Random(semilla + hoy.toordinal())  # noqa: S311  # nosec B311
    with conn.cursor() as cur:
        cur.execute(
            "SELECT c.cod_cli, c.razon_social, c.cod_vendedor, c.cod_cond_vta, v.dias_plazo "
            "FROM cli_maestro c JOIN cond_venta v USING (cod_cond_vta) "
            "WHERE c.activo ORDER BY c.cod_cli"
        )
        clientes = cur.fetchall()
        cur.execute("SELECT cod_art, precio_lista, costo FROM art_maestro ORDER BY cod_art")
        articulos = cur.fetchall()
        cur.execute(
            "SELECT coalesce(max(substr(nro_comp, 8)::int), 0) FROM vta_cabecera "
            "WHERE tipo_comp = 'FC'"
        )
        nro_fc = cur.fetchone()[0]

        nuevas = 0
        for _ in range(r.randint(8, 16)):
            cod_cli, razon, vendedor, cond, plazo = r.choice(clientes)
            nro_fc += 1
            nro = f"A-0001-{nro_fc:08d}"
            neto = costo = CERO
            renglones = []
            for renglon, (cod_art, precio, costo_u) in enumerate(
                r.sample(articulos, r.randint(1, 4)), start=1
            ):
                cant = Decimal(r.randint(1, 20))
                neto += cant * precio
                costo += cant * costo_u
                renglones.append((nro, renglon, cod_art, "CENT", cant, precio, 0, costo_u))
            neto, costo = _money(neto), _money(costo)
            iva = _money(neto * IVA)
            total = neto + iva
            vto = hoy + timedelta(days=plazo)
            cur.execute(
                "INSERT INTO vta_cabecera (nro_comp, tipo_comp, cod_cli, cod_vendedor,"
                " cod_cond_vta, fecha_emision, fecha_vto, neto, iva, total)"
                " VALUES (%s, 'FC', %s, %s, %s, %s, %s, %s, %s, %s)",
                (nro, cod_cli, vendedor, cond, hoy, vto, neto, iva, total),
            )
            cur.executemany(
                "INSERT INTO vta_detalle (nro_comp, renglon, cod_art, cod_dep, cantidad,"
                " precio_unit, bonif_pct, costo_unit) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                renglones,
            )
            cur.execute(
                "INSERT INTO cc_movimientos (cod_cli, fecha, tipo_mov, nro_comp, importe,"
                " fecha_vto) VALUES (%s, %s, 'FC', %s, %s, %s)",
                (cod_cli, hoy, nro, total, vto),
            )
            cur.execute(
                "INSERT INTO cnt_asientos (fecha, origen, referencia, descripcion)"
                " VALUES (%s, 'VTA', %s, %s) RETURNING id_asiento",
                (hoy, nro, f"Factura {nro} {razon}"[:120]),
            )
            id_asiento = cur.fetchone()[0]
            lineas = [
                (R.DEUDORES, total, 0),
                (R.VENTAS, 0, neto),
                (R.IVA_DF, 0, iva),
                (R.CMV, costo, 0),
                (R.MERCADERIAS, 0, costo),
            ]
            cur.executemany(
                "INSERT INTO cnt_asiento_lineas (id_asiento, renglon, cod_cuenta, debe, haber)"
                " VALUES (%s, %s, %s, %s, %s)",
                [(id_asiento, k, *ln) for k, ln in enumerate(lineas, start=1)],
            )
            nuevas += 1

        cod_cli = r.choice(clientes)[0]
        cur.execute(
            "UPDATE cli_maestro SET limite_credito = limite_credito + 500000 WHERE cod_cli = %s",
            (cod_cli,),
        )
        cur.execute(
            "UPDATE stk_saldos SET cantidad = greatest(cantidad - %s, 0) "
            "WHERE cod_art = %s AND cod_dep = 'CENT'",
            (r.randint(1, 15), r.choice(articulos)[0]),
        )
    print(f"Facturas nuevas: {nuevas}. Límite actualizado: {cod_cli}.", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--simular-dia", action="store_true")
    parser.add_argument("--hoy", type=date.fromisoformat, default=date.today())
    parser.add_argument("--semilla", type=int, default=2026)
    args = parser.parse_args(argv)

    try:
        cfg = db_from_env("ERP", default_db="erp", default_user="erp_app")
    except ConfigError as exc:
        print(f"Error de configuración: {exc}", file=sys.stderr)
        return 2

    with psycopg.connect(**cfg.connect_kwargs("erp-seed")) as conn:
        conn.execute("SET search_path = erp")
        if args.simular_dia:
            simular_dia(conn, args.hoy, args.semilla)
            return 0
        if conn.execute("SELECT count(*) FROM cli_maestro").fetchone()[0]:
            print("La base del ERP ya tiene datos; no se vuelve a cargar.", file=sys.stderr)
            return 0
        carga_inicial(conn, args.hoy, args.semilla)
    return 0


if __name__ == "__main__":
    sys.exit(main())
