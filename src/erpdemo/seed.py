"""Genera datos ficticios en la base del ERP.

Todo es inventado: nombres, importes y comportamiento de pago. El generador es
determinístico (misma semilla y misma fecha, mismos datos).

    erp-seed                 carga inicial: dos años de historia
    erp-seed --simular-dia   agrega la actividad de un día, para probar la carga incremental
"""

from __future__ import annotations

import argparse
import math
import random
import sys
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

import psycopg
from psycopg import sql

from erpdemo.config import ConfigError, db_from_env

IVA = Decimal("1.21")
CENT = Decimal("0.01")

PREFIJOS = [
    "Distribuidora",
    "Ferretería",
    "Corralón",
    "Comercial",
    "Agropecuaria",
    "Maderera",
    "Sanitarios",
    "Pinturería",
    "Materiales",
    "Electricidad",
    "Bazar",
    "Autoservicio",
]
NOMBRES = [
    "Norte",
    "del Sur",
    "Los Álamos",
    "El Puente",
    "La Esperanza",
    "Del Valle",
    "Centro",
    "Patagonia",
    "Litoral",
    "San Cayetano",
    "Las Lomas",
    "El Molino",
    "Tres Hermanos",
    "La Unión",
    "Del Parque",
    "Los Robles",
    "Río Seco",
    "La Cumbre",
    "El Trébol",
    "Santa Rita",
]
SUFIJOS = [" SRL", " SA", " SAS", ""]
PROVINCIAS = [
    ("Buenos Aires", 30),
    ("Córdoba", 14),
    ("Santa Fe", 14),
    ("Mendoza", 8),
    ("Entre Ríos", 6),
    ("Tucumán", 5),
    ("Neuquén", 5),
    ("Salta", 4),
    ("La Pampa", 4),
    ("Chubut", 3),
]

ARTICULOS = {
    "Ferretería": [
        ("Tornillo autoperforante", ['8x1/2"', '8x1"', '10x1 1/2"'], 900),
        ("Tarugo nylon", ["6 mm", "8 mm", "10 mm"], 600),
        ("Bisagra pomela", ['3"', '4"'], 2800),
        ("Candado bronce", ["40 mm", "50 mm"], 9500),
        ("Cerradura de seguridad", ["doble paleta", "multipunto"], 38000),
    ],
    "Construcción": [
        ("Cemento portland", ["bolsa 50 kg"], 11500),
        ("Cal hidratada", ["bolsa 25 kg"], 6200),
        ("Hierro nervado", ["6 mm x 12 m", "8 mm x 12 m", "10 mm x 12 m"], 8900),
        ("Malla sima", ["15x15 4,2 mm"], 52000),
        ("Ladrillo hueco", ["12x18x33"], 820),
    ],
    "Electricidad": [
        ("Cable unipolar", ["1,5 mm² x 100 m", "2,5 mm² x 100 m", "4 mm² x 100 m"], 46000),
        ("Térmica bipolar", ["16 A", "20 A", "32 A"], 14500),
        ("Disyuntor diferencial", ["25 A", "40 A"], 39000),
        ("Lámpara LED", ["9 W", "12 W", "18 W"], 2100),
        ("Tomacorriente doble", ["10 A"], 3400),
    ],
    "Plomería": [
        ("Caño termofusión", ['1/2"', '3/4"', '1"'], 7800),
        ("Codo termofusión", ['1/2"', '3/4"'], 650),
        ("Llave de paso", ['1/2"', '3/4"'], 11200),
        ("Tanque de agua", ["500 l", "1000 l"], 185000),
        ("Flexible mallado", ["30 cm", "40 cm"], 3900),
    ],
    "Pinturas": [
        ("Látex interior", ["4 l", "10 l", "20 l"], 34000),
        ("Esmalte sintético", ["1 l", "4 l"], 21000),
        ("Membrana líquida", ["10 kg", "20 kg"], 58000),
        ("Rodillo lana", ["17 cm", "22 cm"], 6900),
        ("Diluyente", ["1 l", "4 l"], 5200),
    ],
    "Herramientas": [
        ("Taladro percutor", ["650 W", "850 W"], 98000),
        ("Amoladora angular", ['4 1/2"', '7"'], 87000),
        ("Disco de corte", ['4 1/2"', '7"'], 1900),
        ("Nivel de aluminio", ["40 cm", "60 cm", "100 cm"], 15500),
        ("Juego de llaves combinadas", ["12 piezas", "18 piezas"], 42000),
    ],
    "Agro": [
        ("Alambre liso", ["17/15 x 1000 m"], 240000),
        ("Varilla de quebracho", ["1,2 m"], 4100),
        ("Manguera de riego", ['1/2" x 25 m', '3/4" x 50 m'], 29000),
        ("Bebedero plástico", ["200 l"], 145000),
        ("Tranquera galvanizada", ["3 m", "4 m"], 390000),
    ],
}
DEPOSITOS = ["CENT", "NORT", "SUR"]

# Perfil de pago: (probabilidad, atraso mínimo, atraso máximo) en días respecto del vencimiento.
PERFILES = {
    "puntual": (0.60, -5, 6),
    "lento": (0.27, 15, 45),
    "moroso": (0.13, 30, 75),
}


def _money(value: float | Decimal) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass
class Cliente:
    cod: str
    razon_social: str
    provincia: str
    cond_iva: str
    cond_pago: int
    fecha_alta: date
    perfil: str
    peso: float
    deja_de_pagar: date | None = None
    compras: Decimal = Decimal(0)
    limite: Decimal = Decimal(0)


@dataclass
class Articulo:
    cod: str
    descripcion: str
    rubro: str
    precio: Decimal
    costo: Decimal
    peso: float


class Generador:
    def __init__(self, hoy: date, semilla: int) -> None:
        self.hoy = hoy
        # Datos de prueba reproducibles: no se usa para nada criptográfico.
        self.rng = random.Random(semilla)  # noqa: S311  # nosec B311
        self.desde = hoy - timedelta(days=730)

    def clientes(self, cantidad: int = 140) -> list[Cliente]:
        r = self.rng
        usados: set[str] = set()
        provincias, pesos = zip(*PROVINCIAS, strict=True)
        perfiles = list(PERFILES)
        prob = [PERFILES[p][0] for p in perfiles]
        out = []
        for i in range(1, cantidad + 1):
            while True:
                nombre = f"{r.choice(PREFIJOS)} {r.choice(NOMBRES)}{r.choice(SUFIJOS)}"
                if nombre not in usados:
                    usados.add(nombre)
                    break
            antiguedad = int(r.triangular(20, 3000, 1200))
            perfil = r.choices(perfiles, prob)[0]
            cli = Cliente(
                cod=f"C{i:05d}",
                razon_social=nombre,
                provincia=r.choices(provincias, pesos)[0],
                cond_iva=r.choices(["RI", "MT", "EX"], [80, 17, 3])[0],
                cond_pago=r.choice([15, 30, 30, 30, 45, 60]),
                fecha_alta=self.hoy - timedelta(days=antiguedad),
                perfil=perfil,
                peso=r.paretovariate(1.6),
            )
            if perfil == "moroso":
                cli.deja_de_pagar = self.hoy - timedelta(days=r.randint(70, 160))
            out.append(cli)
        return out

    def articulos(self) -> list[Articulo]:
        r = self.rng
        out = []
        n = 0
        for rubro, items in ARTICULOS.items():
            for base, variantes, precio_ref in items:
                for j, variante in enumerate(variantes):
                    n += 1
                    precio = _money(precio_ref * (1 + 0.35 * j) * r.uniform(0.9, 1.1))
                    out.append(
                        Articulo(
                            cod=f"{rubro[:3].upper()}{n:05d}",
                            descripcion=f"{base} {variante}",
                            rubro=rubro,
                            precio=precio,
                            costo=_money(precio * Decimal(str(r.uniform(0.55, 0.74)))),
                            peso=r.paretovariate(1.3),
                        )
                    )
        return out


def _copy(cur: psycopg.Cursor, tabla: str, columnas: list[str], filas: list[tuple]) -> None:
    query = sql.SQL("COPY {} ({}) FROM STDIN").format(
        sql.Identifier(tabla), sql.SQL(", ").join(map(sql.Identifier, columnas))
    )
    with cur.copy(query) as copy:
        for fila in filas:
            copy.write_row(fila)


def carga_inicial(conn: psycopg.Connection, hoy: date, semilla: int) -> None:
    g = Generador(hoy, semilla)
    r = g.rng
    clientes = g.clientes()
    articulos = g.articulos()
    art_pesos = [a.peso for a in articulos]

    tope = datetime.now() - timedelta(hours=1)

    def ts(d: date) -> datetime:
        # fecha_mod con hora de oficina, como si el ERP lo hubiera grabado ese día
        return min(datetime.combine(d, time(9)) + timedelta(minutes=r.randint(0, 540)), tope)

    cabeceras, detalles, movimientos = [], [], []
    nro_fc = nro_nc = nro_rc = 0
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
                neto = Decimal(0)
                for renglon, art in enumerate(
                    r.choices(articulos, art_pesos, k=r.randint(1, 5)), start=1
                ):
                    max_cant = max(1, int(60_000 / float(art.precio) * r.uniform(0.5, 3)))
                    cant = Decimal(r.randint(1, min(max_cant, 80)))
                    bonif = Decimal(r.choice([0, 0, 0, 5, 10]))
                    neto += cant * art.precio * (1 - bonif / 100)
                    detalles.append(
                        (nro, renglon, art.cod, cant, art.precio, bonif, art.costo, grabado)
                    )
                total = _money(neto * IVA)
                vto = dia + timedelta(days=cli.cond_pago)
                cabeceras.append((nro, "FC", cli.cod, dia, vto, total, grabado))
                movimientos.append((cli.cod, dia, "FC", nro, total, vto, grabado))
                cli.compras += total

                if r.random() < 0.03:
                    nro_nc += 1
                    nc = f"N-0001-{nro_nc:08d}"
                    fecha_nc = dia + timedelta(days=r.randint(1, 10))
                    if fecha_nc <= hoy:
                        importe_nc = _money(total * Decimal(str(r.uniform(0.1, 0.3))))
                        g_nc = ts(fecha_nc)
                        cabeceras.append((nc, "NC", cli.cod, fecha_nc, fecha_nc, importe_nc, g_nc))
                        movimientos.append((cli.cod, fecha_nc, "NC", nc, -importe_nc, None, g_nc))
                        total -= importe_nc

                _, atraso_min, atraso_max = PERFILES[cli.perfil]
                pago = vto + timedelta(days=r.randint(atraso_min, atraso_max))
                pago = max(pago, dia)
                no_paga = cli.deja_de_pagar is not None and vto >= cli.deja_de_pagar
                if pago <= hoy and not no_paga:
                    nro_rc += 1
                    movimientos.append(
                        (cli.cod, pago, "RC", f"R-0001-{nro_rc:08d}", -total, None, ts(pago))
                    )
        dia += timedelta(days=1)

    for cli in clientes:
        meses = max(1, min(24, (hoy - cli.fecha_alta).days // 30))
        mensual = float(cli.compras) / meses
        cli.limite = Decimal(
            max(500_000, math.ceil(mensual * r.uniform(2.2, 4.0) / 100_000) * 100_000)
        )

    stock = [
        (a.cod, dep, Decimal(max(0, int(r.gauss(120, 90)))), ts(hoy - timedelta(days=1)))
        for a in articulos
        for dep in DEPOSITOS
    ]

    with conn.cursor() as cur:
        _copy(
            cur,
            "cli_maestro",
            [
                "cod_cli",
                "razon_social",
                "provincia",
                "cond_iva",
                "limite_credito",
                "cond_pago_dias",
                "fecha_alta",
                "fecha_mod",
            ],
            [
                (
                    c.cod,
                    c.razon_social,
                    c.provincia,
                    c.cond_iva,
                    c.limite,
                    c.cond_pago,
                    c.fecha_alta,
                    ts(max(c.fecha_alta, g.desde)),
                )
                for c in clientes
            ],
        )
        _copy(
            cur,
            "art_maestro",
            ["cod_art", "descripcion", "rubro", "precio_lista", "costo", "fecha_mod"],
            [(a.cod, a.descripcion, a.rubro, a.precio, a.costo, ts(g.desde)) for a in articulos],
        )
        _copy(
            cur,
            "vta_cabecera",
            [
                "nro_comp",
                "tipo_comp",
                "cod_cli",
                "fecha_emision",
                "fecha_vto",
                "total",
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
                "cantidad",
                "precio_unit",
                "bonif_pct",
                "costo_unit",
                "fecha_mod",
            ],
            detalles,
        )
        movimientos.sort(key=lambda m: m[1])
        _copy(
            cur,
            "cc_movimientos",
            ["cod_cli", "fecha", "tipo_mov", "nro_comp", "importe", "fecha_vto", "fecha_mod"],
            movimientos,
        )
        _copy(cur, "stk_saldos", ["cod_art", "cod_dep", "cantidad", "fecha_mod"], stock)

    print(
        f"Clientes: {len(clientes)}  Artículos: {len(articulos)}  "
        f"Comprobantes: {len(cabeceras)}  Renglones: {len(detalles)}  "
        f"Movimientos de cuenta corriente: {len(movimientos)}",
        file=sys.stderr,
    )


def simular_dia(conn: psycopg.Connection, hoy: date, semilla: int) -> None:
    """Agrega facturas y cobranzas del día, y modifica algunos maestros."""
    r = random.Random(semilla + hoy.toordinal())  # noqa: S311  # nosec B311
    with conn.cursor() as cur:
        cur.execute("SELECT cod_cli, cond_pago_dias FROM cli_maestro WHERE activo ORDER BY cod_cli")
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
            cod_cli, cond_pago = r.choice(clientes)
            nro_fc += 1
            nro = f"A-0001-{nro_fc:08d}"
            neto = Decimal(0)
            renglones = []
            for renglon, (cod_art, precio, costo) in enumerate(
                r.sample(articulos, r.randint(1, 4)), start=1
            ):
                cant = Decimal(r.randint(1, 20))
                neto += cant * precio
                renglones.append((nro, renglon, cod_art, cant, precio, 0, costo))
            total = _money(neto * IVA)
            vto = hoy + timedelta(days=cond_pago)
            cur.execute(
                "INSERT INTO vta_cabecera (nro_comp, tipo_comp, cod_cli, fecha_emision, fecha_vto,"
                " total) VALUES (%s, 'FC', %s, %s, %s, %s)",
                (nro, cod_cli, hoy, vto, total),
            )
            cur.executemany(
                "INSERT INTO vta_detalle (nro_comp, renglon, cod_art, cantidad, precio_unit,"
                " bonif_pct, costo_unit) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                renglones,
            )
            cur.execute(
                "INSERT INTO cc_movimientos (cod_cli, fecha, tipo_mov, nro_comp, importe,"
                " fecha_vto) VALUES (%s, %s, 'FC', %s, %s, %s)",
                (cod_cli, hoy, nro, total, vto),
            )
            nuevas += 1

        cod_cli, _ = r.choice(clientes)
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
