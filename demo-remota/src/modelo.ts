// Datos fijos del modelo. Copia de src/erpdemo/politica_credito.yaml y de las
// relaciones documentadas en dbt: si cambian allá, hay que cambiarlas acá.

export const POLITICA = {
  antiguedad_minima_dias: 90,
  max_dias_vencido: 30,
  tolerancia_vencido: 50000,
  uso_limite_revisar: 0.85,
  uso_limite_rechazar: 1.1,
  importe_revision_manual: 5000000,
} as const;

/** [tabla, columna, tabla referenciada] */
export const RELACIONES: [string, string, string][] = [
  ["stg_clientes", "condicion_venta_id", "stg_condiciones_venta"],
  ["stg_clientes", "vendedor_id", "stg_vendedores"],
  ["stg_proveedores", "condicion_compra_id", "stg_condiciones_compra"],
  ["stg_articulos", "proveedor_habitual_id", "stg_proveedores"],
  ["stg_ventas_comprobantes", "cliente_id", "stg_clientes"],
  ["stg_ventas_comprobantes", "vendedor_id", "stg_vendedores"],
  ["stg_ventas_comprobantes", "condicion_venta_id", "stg_condiciones_venta"],
  ["stg_ventas_items", "comprobante", "stg_ventas_comprobantes"],
  ["stg_ventas_items", "articulo_id", "stg_articulos"],
  ["stg_cc_clientes", "cliente_id", "stg_clientes"],
  ["stg_compras_comprobantes", "proveedor_id", "stg_proveedores"],
  ["stg_compras_comprobantes", "condicion_compra_id", "stg_condiciones_compra"],
  ["stg_compras_items", "compra_id", "stg_compras_comprobantes"],
  ["stg_compras_items", "articulo_id", "stg_articulos"],
  ["stg_cc_proveedores", "proveedor_id", "stg_proveedores"],
  ["stg_tesoreria_comprobantes", "cliente_id", "stg_clientes"],
  ["stg_tesoreria_comprobantes", "proveedor_id", "stg_proveedores"],
  ["stg_tesoreria_valores", "tesoreria_id", "stg_tesoreria_comprobantes"],
  ["stg_tesoreria_valores", "medio_pago_id", "stg_medios_pago"],
  ["stg_tesoreria_valores", "cuenta_tesoreria_id", "stg_cuentas_tesoreria"],
  ["stg_cuentas_tesoreria", "cuenta_contable", "stg_plan_cuentas"],
  ["stg_medios_pago", "cuenta_contable", "stg_plan_cuentas"],
  ["stg_asiento_lineas", "asiento_id", "stg_asientos"],
  ["stg_asiento_lineas", "cuenta", "stg_plan_cuentas"],
  ["stg_plan_cuentas", "cuenta_padre", "stg_plan_cuentas"],
  ["stg_stock", "articulo_id", "stg_articulos"],
];

export const CLAVE: Record<string, string> = {
  stg_clientes: "cliente_id",
  stg_proveedores: "proveedor_id",
  stg_articulos: "articulo_id",
  stg_vendedores: "vendedor_id",
  stg_condiciones_venta: "condicion_venta_id",
  stg_condiciones_compra: "condicion_compra_id",
  stg_ventas_comprobantes: "comprobante",
  stg_compras_comprobantes: "compra_id",
  stg_tesoreria_comprobantes: "tesoreria_id",
  stg_medios_pago: "medio_pago_id",
  stg_cuentas_tesoreria: "cuenta_tesoreria_id",
  stg_asientos: "asiento_id",
  stg_plan_cuentas: "cuenta",
};

export const INSTRUCCIONES = `Datos de una distribuidora de materiales de construcción. La empresa y los datos son ficticios: es una demostración.
- Los datos son una foto fija. Llamá a actualizacion_datos y tomá esa fecha como "hoy" (por ejemplo, para "este mes" o "el año pasado").
- Para cualquier cifra usá las herramientas. Nunca estimes ni inventes datos.
- Usá primero las herramientas específicas. Para otras preguntas, mirá las tablas con describir_datos (con una tabla, te da sus columnas y con qué se une) y consultá con consultar_sql.
- consultar_sql usa SQLite: fechas como texto 'AAAA-MM-DD' (usá date() y strftime()), booleanos 0/1, sin esquemas ni ILIKE. LIKE no distingue mayúsculas, pero sí acentos.
- Si te nombran un cliente, primero usá buscar_clientes para obtener su código.
- Importes en pesos argentinos. Ventas y compras son netas de IVA.
- evaluar_pedido es una recomendación según la política de crédito de la empresa: presentala así, con sus motivos, y aclarando que decide una persona.
- Todo es de solo lectura: si piden modificar datos o emitir comprobantes, explicá que la demo no lo permite.`;
