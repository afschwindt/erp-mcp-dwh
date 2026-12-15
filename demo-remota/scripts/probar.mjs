// Prueba de humo contra un servidor publicado o local.
//   node scripts/probar.mjs https://erp-mcp-demo.<tu-subdominio>.workers.dev/mcp
// Llama a cada herramienta y verifica que las consultas que escriben se rechacen.

const url = process.argv[2] ?? "http://localhost:8787/mcp";
let id = 0;

async function rpc(method, params) {
  const r = await fetch(url, {
    method: "POST",
    headers: { "content-type": "application/json", accept: "application/json, text/event-stream" },
    body: JSON.stringify({ jsonrpc: "2.0", id: ++id, method, params }),
  });
  const cuerpo = await r.text();
  const json = cuerpo.startsWith("{")
    ? cuerpo
    : cuerpo.split("\n").filter((l) => l.startsWith("data: ")).map((l) => l.slice(6)).pop();
  const m = JSON.parse(json);
  if (m.error) throw new Error(`${method}: ${m.error.message}`);
  return m.result;
}

async function herramienta(name, args = {}) {
  const r = await rpc("tools/call", { name, arguments: args });
  return { error: Boolean(r.isError), texto: r.content[0].text };
}

let fallas = 0;
function verificar(nombre, condicion, detalle = "") {
  console.log(`${condicion ? "ok   " : "FALLA"} ${nombre}${detalle ? ` · ${detalle}` : ""}`);
  if (!condicion) fallas++;
}

await rpc("initialize", {
  protocolVersion: "2025-06-18",
  capabilities: {},
  clientInfo: { name: "probar", version: "1" },
});
const { tools } = await rpc("tools/list", {});
verificar("lista de herramientas", tools.length === 10, tools.map((t) => t.name).join(", "));
verificar("todas de solo lectura", tools.every((t) => t.annotations?.readOnlyHint === true));

const hoy = JSON.parse((await herramienta("actualizacion_datos")).texto);
verificar("actualizacion_datos", Boolean(hoy.ultimo_comprobante), hoy.ultimo_comprobante);

const busqueda = await herramienta("buscar_clientes", { texto: "rio seco" });
verificar("buscar_clientes sin acentos", busqueda.texto.includes("Río Seco"));

const casos = [
  ["clientes_con_deuda_vencida", { dias_minimos: 60, limite: 3 }],
  ["estado_credito", { cliente_id: "C00011" }],
  ["evaluar_pedido", { cliente_id: "C00011", importe: 1850000 }],
  ["ventas_por_periodo", { desde: "2026-01-01", hasta: "2026-06-30", agrupar_por: "rubro" }],
  ["top_articulos", { desde: "2026-01-01", hasta: "2026-12-31", criterio: "margen", limite: 3 }],
  ["stock_disponible", { texto: "cemento" }],
  ["describir_datos", {}],
  ["describir_datos", { tabla: "stg_clientes" }],
  ["consultar_sql", { sql: "select provincia, count(*) as clientes from dim_cliente group by 1 order by 2 desc" }],
];
for (const [nombre, args] of casos) {
  const r = await herramienta(nombre, args);
  verificar(nombre, !r.error, r.texto.slice(0, 90));
}

const rechazadas = [
  "delete from stg_clientes",
  "select 1; drop table stg_clientes",
  "with x as (select 1) delete from stg_clientes",
  "select * from sqlite_master",
  "select * from stg_clientes -- comentario",
  "pragma table_list",
  "insert into stg_clientes (cliente_id) values ('X')",
];
for (const consulta of rechazadas) {
  const r = await herramienta("consultar_sql", { sql: consulta });
  verificar(`rechaza: ${consulta}`, r.error, r.texto.slice(0, 70));
}

const intacta = JSON.parse((await herramienta("consultar_sql", { sql: "select count(*) as n from stg_clientes" })).texto);
verificar("la tabla sigue intacta", intacta.filas[0][0] > 0, `${intacta.filas[0][0]} clientes`);

console.log(fallas ? `\n${fallas} pruebas fallaron.` : "\nTodo en orden.");
process.exit(fallas ? 1 : 0);
