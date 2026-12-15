import type { McpServer } from "@modelcontextprotocol/server";
import { z } from "zod";
import {
  clienteId,
  envolver,
  fechas,
  limite,
  patron,
  recortar,
  sinAcentos,
  texto,
  validarConsulta,
} from "./guardia";
import { CLAVE, POLITICA, RELACIONES } from "./modelo";

type Fila = Record<string, unknown>;

const SOLO_LECTURA = { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false };
const MAX_FILAS_SQL = 500;

const pesos = (n: number) =>
  new Intl.NumberFormat("es-AR", { style: "currency", currency: "ARS", maximumFractionDigits: 0 }).format(n);

async function filas(db: D1Database, sql: string, params: unknown[] = []): Promise<Fila[]> {
  const r = await db.prepare(sql).bind(...params).all<Fila>();
  return r.results;
}

function corta(lista: Fila[], lim: number) {
  return { filas: lista.slice(0, lim), truncado: lista.length > lim };
}

function ok(datos: unknown) {
  return { content: [{ type: "text" as const, text: JSON.stringify(datos) }] };
}

function error(mensaje: string) {
  return { content: [{ type: "text" as const, text: mensaje }], isError: true };
}

/** Ejecuta la herramienta y convierte cualquier error en un mensaje para el modelo. */
function seguro<A>(fn: (args: A) => Promise<unknown>) {
  return async (args: A) => {
    try {
      return ok(await fn(args));
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      return error(msg.replace(/^D1_ERROR:\s*/, "").slice(0, 500));
    }
  };
}

const GRUPOS: Record<string, [string, string]> = {
  mes: ["v.mes", ""],
  rubro: ["a.rubro", "join dim_articulo a using (articulo_id)"],
  cliente: ["c.razon_social", "join dim_cliente c using (cliente_id)"],
  provincia: ["c.provincia", "join dim_cliente c using (cliente_id)"],
  vendedor: ["c.vendedor", "join dim_cliente c using (cliente_id)"],
};
const CRITERIOS: Record<string, string> = { importe: "ventas_netas", margen: "margen", cantidad: "unidades" };

export function registrarHerramientas(server: McpServer, db: D1Database): void {
  server.registerTool(
    "buscar_clientes",
    {
      description:
        "Busca clientes por parte de la razón social, con o sin acentos. Devuelve cliente_id, nombre, provincia y si está activo.",
      inputSchema: z.object({ texto: z.string(), limite: z.number().int().optional() }),
      annotations: SOLO_LECTURA,
    },
    seguro(async ({ texto: t, limite: l }) => {
      const lim = limite(l, 10);
      const sql = `select cliente_id, razon_social, provincia, activo from stg_clientes
        where ${sinAcentos("razon_social")} like ? escape '\\' order by razon_social limit ?`;
      return corta(await filas(db, sql, [patron(texto(t, "texto")), lim + 1]), lim);
    }),
  );

  server.registerTool(
    "clientes_con_deuda_vencida",
    {
      description:
        "Clientes con facturas vencidas hace más de dias_minimos días (por defecto 60), de mayor a menor deuda, con el total general. Importes en ARS.",
      inputSchema: z.object({ dias_minimos: z.number().int().optional(), limite: z.number().int().optional() }),
      annotations: SOLO_LECTURA,
    },
    seguro(async ({ dias_minimos: d = 60, limite: l }) => {
      const dias = Math.trunc(Number(d));
      const lim = limite(l, 20);
      if (!(dias >= 0 && dias <= 365)) throw new Error("'dias_minimos' debe estar entre 0 y 365.");
      const lista = await filas(
        db,
        `select a.cliente_id, c.razon_social, round(sum(a.pendiente), 2) as deuda_vencida,
          max(a.dias_vencido) as max_dias_vencido, count(*) as facturas
        from fct_comprobantes_abiertos a join stg_clientes c using (cliente_id)
        where a.dias_vencido > ? group by 1, 2 order by 3 desc`,
        [dias],
      );
      const total = lista.reduce((s, f) => s + Number(f.deuda_vencida), 0);
      return { dias_minimos: dias, clientes_total: lista.length, deuda_total: Math.round(total), moneda: "ARS", ...corta(lista, lim) };
    }),
  );

  server.registerTool(
    "estado_credito",
    {
      description:
        "Saldo, límite, disponible, deuda vencida a 30/60/90 días, días promedio de deuda, último pago, compras de 12 meses y facturas abiertas de un cliente (cliente_id, ej. C00042).",
      inputSchema: z.object({ cliente_id: z.string() }),
      annotations: SOLO_LECTURA,
    },
    seguro(async ({ cliente_id }) => {
      const id = clienteId(cliente_id);
      const [c] = await filas(db, "select * from cliente_estado_credito where cliente_id = ?", [id]);
      if (!c) throw new Error(`No existe el cliente ${id}.`);
      const abiertas = await filas(
        db,
        `select comprobante, fecha_emision, fecha_vto, importe, pendiente, dias_vencido
        from fct_comprobantes_abiertos where cliente_id = ? order by fecha_vto limit 16`,
        [id],
      );
      return { cliente: c, moneda: "ARS", ...corta(abiertas, 15) };
    }),
  );

  server.registerTool(
    "evaluar_pedido",
    {
      description:
        "Recomienda aprobar, revisar o rechazar un pedido en cuenta corriente según la política de crédito, con los motivos. Es solo una recomendación: no aprueba ni graba nada.",
      inputSchema: z.object({ cliente_id: z.string(), importe: z.number() }),
      annotations: SOLO_LECTURA,
    },
    seguro(async ({ cliente_id, importe }) => {
      const id = clienteId(cliente_id);
      const imp = Number(importe);
      const p = POLITICA;
      if (!(imp > 0 && imp <= 1e10)) throw new Error("'importe' debe ser mayor a 0.");
      const [c] = await filas(
        db,
        `select e.*, (select coalesce(sum(a.pendiente), 0) from fct_comprobantes_abiertos a
          where a.cliente_id = e.cliente_id and a.dias_vencido > ?) as fuera
        from cliente_estado_credito e where e.cliente_id = ?`,
        [p.max_dias_vencido, id],
      );
      if (!c) throw new Error(`No existe el cliente ${id}.`);
      const peso = { aprobar: 0, revisar: 1, rechazar: 2 } as const;
      let decision: keyof typeof peso = "aprobar";
      const motivos: string[] = [];
      const marcar = (d: keyof typeof peso, m: string) => {
        motivos.push(m);
        if (peso[d] > peso[decision]) decision = d;
      };
      const saldo = Number(c.saldo);
      const limiteCredito = Number(c.limite_credito);
      if (!c.activo) marcar("rechazar", "El cliente está inactivo.");
      if (Number(c.fuera) > p.tolerancia_vencido) {
        marcar(
          "rechazar",
          `Tiene ${pesos(Number(c.fuera))} vencidos hace más de ${p.max_dias_vencido} días (máximo atraso: ${c.max_dias_vencido} días).`,
        );
      }
      let uso: number | null = null;
      if (limiteCredito <= 0) marcar("revisar", "El cliente no tiene límite de crédito asignado.");
      else {
        uso = (saldo + imp) / limiteCredito;
        const texto = `Con este pedido usaría el ${Math.round(uso * 100)}% del límite.`;
        if (uso > p.uso_limite_rechazar) marcar("rechazar", texto);
        else if (uso > p.uso_limite_revisar) marcar("revisar", texto);
      }
      if (Number(c.antiguedad_dias) < p.antiguedad_minima_dias) {
        marcar("revisar", `Cliente con ${c.antiguedad_dias} días de antigüedad.`);
      }
      if (imp > p.importe_revision_manual) {
        marcar("revisar", `El importe supera ${pesos(p.importe_revision_manual)}: requiere revisión manual.`);
      }
      if (!motivos.length) motivos.push("Cumple todas las condiciones de la política.");
      return {
        cliente_id: id,
        razon_social: c.razon_social,
        importe_pedido: imp,
        recomendacion: decision,
        motivos,
        uso_limite_con_pedido: uso === null ? null : Number(uso.toFixed(3)),
        saldo_actual: saldo,
        limite_credito: limiteCredito,
      };
    }),
  );

  server.registerTool(
    "ventas_por_periodo",
    {
      description:
        "Ventas netas de IVA (ARS), margen y facturas entre dos fechas inclusive (AAAA-MM-DD), agrupadas por mes, rubro, cliente, provincia o vendedor. Por mes ordena cronológico; el resto de mayor a menor.",
      inputSchema: z.object({
        desde: z.string(),
        hasta: z.string(),
        agrupar_por: z.enum(["mes", "rubro", "cliente", "provincia", "vendedor"]).optional(),
        limite: z.number().int().optional(),
      }),
      annotations: SOLO_LECTURA,
    },
    seguro(async ({ desde, hasta, agrupar_por: g = "mes", limite: l }) => {
      fechas(desde, hasta);
      const lim = limite(l, 36);
      const grupo = GRUPOS[g];
      if (!grupo) throw new Error(`'agrupar_por' debe ser ${Object.keys(GRUPOS).join(", ")}.`);
      const [campo, join] = grupo;
      const lista = await filas(
        db,
        `select ${campo} as ${g}, round(sum(v.importe_neto), 2) as ventas_netas, round(sum(v.margen), 2) as margen,
          round(sum(v.margen) / sum(v.importe_neto), 4) as margen_pct, count(distinct v.comprobante) as facturas
        from fct_ventas v ${join} where v.fecha between ? and ?
        group by 1 order by ${g === "mes" ? "1" : "2 desc"} limit ?`,
        [desde, hasta, lim + 1],
      );
      return { desde, hasta, moneda: "ARS, neto de IVA", ...corta(lista, lim) };
    }),
  );

  server.registerTool(
    "top_articulos",
    {
      description:
        "Artículos más vendidos entre dos fechas (AAAA-MM-DD), por importe, margen o cantidad. Importes netos de IVA en ARS.",
      inputSchema: z.object({
        desde: z.string(),
        hasta: z.string(),
        criterio: z.enum(["importe", "margen", "cantidad"]).optional(),
        limite: z.number().int().optional(),
      }),
      annotations: SOLO_LECTURA,
    },
    seguro(async ({ desde, hasta, criterio = "importe", limite: l }) => {
      fechas(desde, hasta);
      const lim = limite(l, 10);
      const campo = CRITERIOS[criterio];
      if (!campo) throw new Error("'criterio' debe ser importe, margen o cantidad.");
      const lista = await filas(
        db,
        `select a.articulo_id, a.descripcion, a.rubro, sum(v.cantidad) as unidades,
          round(sum(v.importe_neto), 2) as ventas_netas, round(sum(v.margen), 2) as margen
        from fct_ventas v join dim_articulo a using (articulo_id)
        where v.fecha between ? and ? group by 1, 2, 3 order by ${campo} desc limit ?`,
        [desde, hasta, lim + 1],
      );
      return { moneda: "ARS, neto de IVA", ...corta(lista, lim) };
    }),
  );

  server.registerTool(
    "stock_disponible",
    {
      description:
        "Stock por depósito (CENT = central, NORT = norte, SUR = sur) de los artículos cuya descripción contiene texto, o cuyo código es texto. deposito es opcional.",
      inputSchema: z.object({ texto: z.string(), deposito: z.enum(["CENT", "NORT", "SUR"]).optional() }),
      annotations: SOLO_LECTURA,
    },
    seguro(async ({ texto: t, deposito }) => {
      const s = texto(t, "texto");
      const dep = deposito ?? null;
      const lista = await filas(
        db,
        `select articulo_id, descripcion, rubro, deposito, cantidad from fct_stock
        where (${sinAcentos("descripcion")} like ? escape '\\' or articulo_id = upper(?))
          and (? is null or deposito = ?)
        order by descripcion, deposito limit 31`,
        [patron(s), s, dep, dep],
      );
      return corta(lista, 30);
    }),
  );

  server.registerTool(
    "actualizacion_datos",
    {
      description:
        "Fecha del último comprobante disponible. La demo es una foto fija de los datos: usá esta fecha como 'hoy'.",
      annotations: SOLO_LECTURA,
    },
    seguro(async () => (await filas(db, "select ultimo_comprobante, ultima_carga_erp from meta_actualizacion"))[0]),
  );

  server.registerTool(
    "describir_datos",
    {
      description:
        "Sin argumentos, lista las tablas disponibles para consultar_sql con su descripción. Con tabla, devuelve sus columnas, tipos, descripciones y relaciones. stg_* son los datos del ERP con nombres claros; dim_*, fct_* y el resto son modelos calculados.",
      inputSchema: z.object({ tabla: z.string().optional() }),
      annotations: SOLO_LECTURA,
    },
    seguro(async ({ tabla }) => {
      if (!tabla) {
        return { filas: await filas(db, "select nombre, esquema as capa, descripcion from _tablas order by esquema, nombre") };
      }
      const nombre = String(tabla).split(".").pop() ?? "";
      const columnas = await filas(
        db,
        "select columna, tipo, descripcion from _columnas where tabla = ? order by posicion",
        [nombre],
      );
      if (!columnas.length) throw new Error(`No existe la tabla ${tabla}. Llamá a describir_datos sin argumentos.`);
      const relaciones = RELACIONES.filter(([t, , d]) => t === nombre || d === nombre).map(
        ([t, c, d]) => `${t}.${c} = ${d}.${CLAVE[d]}`,
      );
      return { tabla: nombre, filas: columnas, relaciones };
    }),
  );

  server.registerTool(
    "consultar_sql",
    {
      description: `Ejecuta una consulta SELECT de solo lectura (dialecto SQLite) sobre las tablas que lista describir_datos. Usala cuando ninguna otra herramienta responde. Una sola consulta, sin comentarios; máximo ${MAX_FILAS_SQL} filas.`,
      inputSchema: z.object({ sql: z.string(), limite: z.number().int().optional() }),
      annotations: SOLO_LECTURA,
    },
    seguro(async ({ sql: consulta, limite: l }) => {
      const t = validarConsulta(consulta);
      const lim = limite(l, 200, MAX_FILAS_SQL);
      let crudo: unknown[][];
      try {
        crudo = await db.prepare(envolver(t, lim + 1)).raw({ columnNames: true });
      } catch (e) {
        const msg = e instanceof Error ? e.message : String(e);
        throw new Error(`Error en la consulta: ${msg.replace(/^D1_ERROR:\s*/, "")}`);
      }
      const [columnas = [], ...resto] = crudo;
      return {
        columnas,
        filas: resto.slice(0, lim).map((f) => f.map((v) => recortar(v))),
        truncado: resto.length > lim,
      };
    }),
  );
}
