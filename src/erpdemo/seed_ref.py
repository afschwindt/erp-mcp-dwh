"""Datos de referencia del ERP ficticio: plan de cuentas, condiciones, medios de pago,
nombres y artículos de ejemplo."""

from __future__ import annotations

# (código, descripción, tipo, imputable, cuenta padre)
PLAN_CUENTAS = [
    ("1", "Activo", "AC", False, None),
    ("1.1", "Activo corriente", "AC", False, "1"),
    ("1.1.01", "Caja", "AC", True, "1.1"),
    ("1.1.02", "Banco cuenta corriente 1", "AC", True, "1.1"),
    ("1.1.03", "Banco cuenta corriente 2", "AC", True, "1.1"),
    ("1.1.04", "Valores a depositar", "AC", True, "1.1"),
    ("1.1.10", "Deudores por ventas", "AC", True, "1.1"),
    ("1.1.20", "IVA crédito fiscal", "AC", True, "1.1"),
    ("1.1.21", "Retenciones sufridas", "AC", True, "1.1"),
    ("1.1.30", "Mercaderías", "AC", True, "1.1"),
    ("2", "Pasivo", "PA", False, None),
    ("2.1", "Pasivo corriente", "PA", False, "2"),
    ("2.1.01", "Proveedores", "PA", True, "2.1"),
    ("2.1.10", "IVA débito fiscal", "PA", True, "2.1"),
    ("3", "Patrimonio neto", "PN", False, None),
    ("3.1.01", "Capital", "PN", True, "3"),
    ("3.1.02", "Resultados no asignados", "PN", True, "3"),
    ("4", "Ingresos", "IN", False, None),
    ("4.1.01", "Ventas", "IN", True, "4"),
    ("4.1.02", "Devoluciones y bonificaciones sobre ventas", "IN", True, "4"),
    ("5", "Egresos", "EG", False, None),
    ("5.1.01", "Costo de mercaderías vendidas", "EG", True, "5"),
    ("5.2", "Gastos operativos", "EG", False, "5"),
    ("5.2.01", "Sueldos y cargas sociales", "EG", True, "5.2"),
    ("5.2.02", "Alquileres", "EG", True, "5.2"),
    ("5.2.03", "Fletes", "EG", True, "5.2"),
    ("5.2.04", "Servicios", "EG", True, "5.2"),
    ("5.2.05", "Gastos bancarios", "EG", True, "5.2"),
    ("5.2.06", "Comisiones de vendedores", "EG", True, "5.2"),
]

CAJA, BANCO_1, BANCO_2, VALORES = "1.1.01", "1.1.02", "1.1.03", "1.1.04"
DEUDORES, IVA_CF, RETENCIONES, MERCADERIAS = "1.1.10", "1.1.20", "1.1.21", "1.1.30"
PROVEEDORES, IVA_DF, CAPITAL = "2.1.01", "2.1.10", "3.1.01"
VENTAS, DEVOLUCIONES, CMV = "4.1.01", "4.1.02", "5.1.01"
SUELDOS, ALQUILERES, FLETES, SERVICIOS, GASTOS_BANCARIOS, COMISIONES = (
    "5.2.01",
    "5.2.02",
    "5.2.03",
    "5.2.04",
    "5.2.05",
    "5.2.06",
)

# (código, descripción, días de plazo, % descuento pronto pago, días pronto pago)
COND_VENTA = [
    ("CTD", "Contado", 0, 0, 0),
    ("C15", "Cuenta corriente 15 días", 15, 0, 0),
    ("C30", "Cuenta corriente 30 días", 30, 2, 10),
    ("C45", "Cuenta corriente 45 días", 45, 0, 0),
    ("C60", "Cuenta corriente 60 días", 60, 0, 0),
]
# (código, descripción, días de plazo)
COND_COMPRA = [
    ("CTD", "Contado", 0),
    ("C30", "30 días fecha factura", 30),
    ("C60", "60 días fecha factura", 60),
    ("C90", "90 días fecha factura", 90),
]

# (código, nombre, zona, % comisión, provincias que atiende)
VENDEDORES = [
    ("V01", "Laura Méndez", "AMBA", 3, ["Buenos Aires"]),
    ("V02", "Martín Ruiz", "Centro", 3, ["Córdoba", "La Pampa"]),
    ("V03", "Sofía Acosta", "Litoral", 3, ["Santa Fe", "Entre Ríos"]),
    ("V04", "Diego Ferreyra", "Cuyo y NOA", 2.5, ["Mendoza", "Tucumán", "Salta"]),
    ("V05", "Paula Giménez", "Patagonia", 2.5, ["Neuquén", "Chubut"]),
]

# (código, descripción, tipo, cuenta contable)
TES_CUENTAS = [
    ("CAJA", "Caja pesos", "CAJA", CAJA),
    ("BCO1", "Banco cuenta corriente 1", "BANCO", BANCO_1),
    ("BCO2", "Banco cuenta corriente 2", "BANCO", BANCO_2),
    ("CART", "Cartera de cheques y echeqs", "VALOR", VALORES),
    ("RETEN", "Retenciones a computar", "VALOR", RETENCIONES),
]
CUENTA_TES = {c[0]: c[3] for c in TES_CUENTAS}

# (código, descripción, tipo, días de acreditación, cuenta contable)
MEDIOS_PAGO = [
    ("EFE", "Efectivo", "EFE", 0, CAJA),
    ("TRF", "Transferencia bancaria", "TRF", 0, BANCO_1),
    ("CHQ", "Cheque de terceros", "CHQ", 30, VALORES),
    ("ECH", "Echeq", "ECH", 30, VALORES),
    ("RET", "Retención de ingresos brutos", "RET", 0, RETENCIONES),
]

LOCALIDADES = {
    "Buenos Aires": ["La Plata", "Mar del Plata", "Bahía Blanca", "Tandil", "Pilar", "Quilmes"],
    "Córdoba": ["Córdoba", "Río Cuarto", "Villa María", "San Francisco"],
    "Santa Fe": ["Rosario", "Santa Fe", "Rafaela", "Venado Tuerto"],
    "Mendoza": ["Mendoza", "San Rafael", "Godoy Cruz"],
    "Entre Ríos": ["Paraná", "Concordia", "Gualeguaychú"],
    "Tucumán": ["San Miguel de Tucumán", "Tafí Viejo"],
    "Neuquén": ["Neuquén", "Cutral Có", "Zapala"],
    "Salta": ["Salta", "Orán"],
    "La Pampa": ["Santa Rosa", "General Pico"],
    "Chubut": ["Trelew", "Comodoro Rivadavia", "Puerto Madryn"],
}
CALLES = [
    "San Martín",
    "Belgrano",
    "Rivadavia",
    "Mitre",
    "Sarmiento",
    "Moreno",
    "Urquiza",
    "Alem",
    "Colón",
    "Independencia",
    "9 de Julio",
    "25 de Mayo",
    "Lavalle",
    "Pellegrini",
]
PROVEEDORES_NOMBRES = [
    "Industrias",
    "Metalúrgica",
    "Laboratorios",
    "Fábrica",
    "Importadora",
    "Distribuidora Mayorista",
]


# fmt: off
PREFIJOS = [
    "Distribuidora", "Ferretería", "Corralón", "Comercial", "Agropecuaria", "Maderera",
    "Sanitarios", "Pinturería", "Materiales", "Electricidad", "Bazar", "Autoservicio",
]
NOMBRES = [
    "Norte", "del Sur", "Los Álamos", "El Puente", "La Esperanza", "Del Valle", "Centro",
    "Patagonia", "Litoral", "San Cayetano", "Las Lomas", "El Molino", "Tres Hermanos",
    "La Unión", "Del Parque", "Los Robles", "Río Seco", "La Cumbre", "El Trébol", "Santa Rita",
]
NOMBRES_PRV = [
    "Andina", "del Plata", "Pampeana", "Austral", "Rioplatense", "Cordillera", "Mediterránea",
    "del Centro", "Los Pinos", "Del Oeste", "Sudamericana", "La Ribera",
]
SUFIJOS = [" SRL", " SA", " SAS", ""]
PROVINCIAS = [
    ("Buenos Aires", 30), ("Córdoba", 14), ("Santa Fe", 14), ("Mendoza", 8), ("Entre Ríos", 6),
    ("Tucumán", 5), ("Neuquén", 5), ("Salta", 4), ("La Pampa", 4), ("Chubut", 3),
]

# rubro: [(artículo, variantes, precio de referencia, unidad)]
ARTICULOS = {
    "Ferretería": [
        ("Tornillo autoperforante", ['8x1/2"', '8x1"', '10x1 1/2"'], 900, "CJ"),
        ("Tarugo nylon", ["6 mm", "8 mm", "10 mm"], 600, "CJ"),
        ("Bisagra pomela", ['3"', '4"'], 2800, "UN"),
        ("Candado bronce", ["40 mm", "50 mm"], 9500, "UN"),
        ("Cerradura de seguridad", ["doble paleta", "multipunto"], 38000, "UN"),
    ],
    "Construcción": [
        ("Cemento portland", ["bolsa 50 kg"], 11500, "BL"),
        ("Cal hidratada", ["bolsa 25 kg"], 6200, "BL"),
        ("Hierro nervado", ["6 mm x 12 m", "8 mm x 12 m", "10 mm x 12 m"], 8900, "UN"),
        ("Malla sima", ["15x15 4,2 mm"], 52000, "UN"),
        ("Ladrillo hueco", ["12x18x33"], 820, "UN"),
    ],
    "Electricidad": [
        ("Cable unipolar", ["1,5 mm² x 100 m", "2,5 mm² x 100 m", "4 mm² x 100 m"], 46000, "RL"),
        ("Térmica bipolar", ["16 A", "20 A", "32 A"], 14500, "UN"),
        ("Disyuntor diferencial", ["25 A", "40 A"], 39000, "UN"),
        ("Lámpara LED", ["9 W", "12 W", "18 W"], 2100, "UN"),
        ("Tomacorriente doble", ["10 A"], 3400, "UN"),
    ],
    "Plomería": [
        ("Caño termofusión", ['1/2"', '3/4"', '1"'], 7800, "UN"),
        ("Codo termofusión", ['1/2"', '3/4"'], 650, "UN"),
        ("Llave de paso", ['1/2"', '3/4"'], 11200, "UN"),
        ("Tanque de agua", ["500 l", "1000 l"], 185000, "UN"),
        ("Flexible mallado", ["30 cm", "40 cm"], 3900, "UN"),
    ],
    "Pinturas": [
        ("Látex interior", ["4 l", "10 l", "20 l"], 34000, "UN"),
        ("Esmalte sintético", ["1 l", "4 l"], 21000, "UN"),
        ("Membrana líquida", ["10 kg", "20 kg"], 58000, "UN"),
        ("Rodillo lana", ["17 cm", "22 cm"], 6900, "UN"),
        ("Diluyente", ["1 l", "4 l"], 5200, "UN"),
    ],
    "Herramientas": [
        ("Taladro percutor", ["650 W", "850 W"], 98000, "UN"),
        ("Amoladora angular", ['4 1/2"', '7"'], 87000, "UN"),
        ("Disco de corte", ['4 1/2"', '7"'], 1900, "UN"),
        ("Nivel de aluminio", ["40 cm", "60 cm", "100 cm"], 15500, "UN"),
        ("Juego de llaves combinadas", ["12 piezas", "18 piezas"], 42000, "UN"),
    ],
    "Agro": [
        ("Alambre liso", ["17/15 x 1000 m"], 240000, "RL"),
        ("Varilla de quebracho", ["1,2 m"], 4100, "UN"),
        ("Manguera de riego", ['1/2" x 25 m', '3/4" x 50 m'], 29000, "UN"),
        ("Bebedero plástico", ["200 l"], 145000, "UN"),
        ("Tranquera galvanizada", ["3 m", "4 m"], 390000, "UN"),
    ],
}
DEPOSITOS = ["CENT", "NORT", "SUR"]

# Perfil de pago: (probabilidad, atraso mínimo, atraso máximo) en días respecto del vencimiento.
PERFILES = {
    "puntual": (0.60, -5, 6),
    "lento": (0.27, 15, 45),
    "moroso": (0.13, 30, 75),
}

# Gastos mensuales fijos: (concepto, cuenta, importe, día del mes, cuenta de tesorería)
GASTOS_FIJOS = [
    ("Sueldos y cargas sociales", SUELDOS, 9_000_000, 4, "BCO1"),
    ("Alquiler depósito central", ALQUILERES, 1_800_000, 5, "BCO1"),
    ("Servicios: energía, gas e internet", SERVICIOS, 900_000, 12, "BCO2"),
]
# fmt: on
