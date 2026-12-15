// Controles de entrada. No dependen de Cloudflare, así que se prueban con node --test.

export const MAX_LARGO_SQL = 8000;

const PROHIBIDAS =
  /\b(insert|update|delete|replace|upsert|drop|create|alter|attach|detach|pragma|vacuum|reindex|analyze|savepoint|release|begin|commit|rollback|load_extension)\b/i;

// Tablas internas de SQLite y de D1: no forman parte de los datos de la demo.
const INTERNAS = /\b(sqlite_\w+|_cf_\w+|d1_\w+)\b/i;

/**
 * Valida una consulta libre y la devuelve lista para envolver.
 *
 * La garantía de solo lectura no depende de esta lista: la consulta se ejecuta
 * como subconsulta (`select * from (...) limit n`), y SQLite no admite
 * sentencias que escriban dentro de una subconsulta. Esto es una segunda capa
 * que además devuelve mensajes claros al modelo.
 */
export function validarConsulta(consulta: unknown): string {
  const t = String(consulta ?? "")
    .trim()
    .replace(/;\s*$/, "");
  if (t.length < 10 || t.length > MAX_LARGO_SQL) {
    throw new Error(`La consulta debe tener entre 10 y ${MAX_LARGO_SQL} caracteres.`);
  }
  if (!/^(select|with)\b/i.test(t)) {
    throw new Error("Solo se permiten consultas SELECT (o WITH ... SELECT).");
  }
  // Se ignora lo que está entre comillas simples para no rechazar textos como 'delete'.
  const sinTextos = t.replace(/'(?:[^']|'')*'/g, "''");
  if (sinTextos.includes(";")) throw new Error("Enviá una sola consulta por vez.");
  if (/--|\/\*/.test(sinTextos)) throw new Error("La consulta no puede tener comentarios.");
  const mala = sinTextos.match(PROHIBIDAS);
  if (mala) throw new Error(`La consulta incluye una operación no permitida (${mala[1]}).`);
  const interna = sinTextos.match(INTERNAS);
  if (interna) throw new Error(`La tabla ${interna[1]} no está disponible.`);
  return t;
}

export function envolver(consulta: string, filas: number): string {
  return `select * from (\n${consulta}\n) limit ${filas}`;
}

export function texto(v: unknown, nombre: string): string {
  const t = String(v ?? "").trim();
  if (t.length < 2 || t.length > 60) throw new Error(`'${nombre}' debe tener entre 2 y 60 caracteres.`);
  return t;
}

export function limite(v: unknown, porDefecto: number, max = 100): number {
  const n = v === undefined || v === null ? porDefecto : Math.trunc(Number(v));
  if (!Number.isFinite(n) || n < 1 || n > max) throw new Error(`'limite' debe estar entre 1 y ${max}.`);
  return n;
}

export function fechas(desde: unknown, hasta: unknown): void {
  const ok = (f: unknown) => /^\d{4}-\d{2}-\d{2}$/.test(String(f ?? ""));
  if (!ok(desde) || !ok(hasta)) throw new Error("'desde' y 'hasta' van como AAAA-MM-DD.");
  const d = Date.parse(String(desde));
  const h = Date.parse(String(hasta));
  if (Number.isNaN(d) || Number.isNaN(h)) throw new Error("Fecha inválida.");
  if (d > h) throw new Error("'desde' no puede ser posterior a 'hasta'.");
  if ((h - d) / 864e5 > 3 * 366) throw new Error("El rango máximo es de 3 años.");
}

export function clienteId(v: unknown): string {
  const id = String(v ?? "").toUpperCase();
  if (!/^C\d{5}$/.test(id)) throw new Error("cliente_id va como C00042.");
  return id;
}

/** Patrón LIKE sin acentos, en minúsculas y con los comodines escapados. */
export function patron(t: string): string {
  const limpio = t
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/[\\%_]/g, (c) => `\\${c}`);
  return `%${limpio}%`;
}

/**
 * Expresión SQL que pasa una columna a minúsculas sin acentos. D1 no permite
 * registrar funciones propias, así que se resuelve con replace().
 */
export function sinAcentos(columna: string): string {
  const pares: [string, string][] = [
    ["á", "a"], ["é", "e"], ["í", "i"], ["ó", "o"], ["ú", "u"], ["ü", "u"], ["ñ", "n"],
    ["Á", "a"], ["É", "e"], ["Í", "i"], ["Ó", "o"], ["Ú", "u"], ["Ü", "u"], ["Ñ", "n"],
  ];
  return pares.reduce((exp, [de, a]) => `replace(${exp}, '${de}', '${a}')`, `lower(${columna})`);
}

/** Recorta textos largos para no inflar la respuesta. */
export function recortar(v: unknown, max = 300): unknown {
  return typeof v === "string" && v.length > max ? `${v.slice(0, max)}…` : v;
}
