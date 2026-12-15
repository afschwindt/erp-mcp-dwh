import { McpServer } from "@modelcontextprotocol/server";
import { createMcpHandler } from "agents/mcp/server";
import { registrarHerramientas } from "./herramientas";
import { INSTRUCCIONES } from "./modelo";

export interface Env {
  DB: D1Database;
  LIMITE: RateLimit;
}

const RUTA = "/mcp";
const MAX_CUERPO = 64 * 1024;

const SEGURIDAD = {
  "x-content-type-options": "nosniff",
  "referrer-policy": "no-referrer",
  "cache-control": "no-store",
};

function respuesta(texto: string, status: number): Response {
  return new Response(texto, { status, headers: { "content-type": "text/plain; charset=utf-8", ...SEGURIDAD } });
}

function crearServidor(db: D1Database): McpServer {
  const server = new McpServer(
    { name: "erp-demo", title: "Preguntale a tu ERP (demo)", version: "1.0.0" },
    { instructions: INSTRUCCIONES },
  );
  registrarHerramientas(server, db);
  return server;
}

export default {
  async fetch(request: Request, env: Env, ctx: ExecutionContext): Promise<Response> {
    const { pathname } = new URL(request.url);

    if (pathname === "/" && request.method === "GET") {
      return respuesta(
        "Servidor MCP de demostración (datos ficticios, solo lectura).\n" +
          `Agregalo en Claude como conector con esta dirección: ${new URL(RUTA, request.url)}\n` +
          "Código: https://github.com/afschwindt/erp-mcp-dwh\n",
        200,
      );
    }
    if (pathname !== RUTA) return respuesta("No encontrado.", 404);

    const largo = Number(request.headers.get("content-length") ?? 0);
    if (largo > MAX_CUERPO) return respuesta("Pedido demasiado grande.", 413);

    // Límite global y no por IP: los pedidos llegan desde los servidores de Claude,
    // así que la IP no identifica a cada visitante.
    const { success } = await env.LIMITE.limit({ key: "global" });
    if (!success) return respuesta("Demasiados pedidos. Probá de nuevo en un minuto.", 429);

    const handler = createMcpHandler(() => crearServidor(env.DB), { route: RUTA });
    return handler(request, env, ctx);
  },
} satisfies ExportedHandler<Env>;
