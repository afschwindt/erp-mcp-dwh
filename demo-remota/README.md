# Demo remota en Cloudflare

El mismo servidor MCP del proyecto, preparado para publicarse en Cloudflare
Workers. Así cualquiera lo puede probar desde su propio Claude, sin Docker: lo
agrega como conector con una URL y pregunta.

```
Claude (cuenta del visitante) ──HTTPS──▶ Worker /mcp ──▶ D1 (copia fija del DWH)
```

- **Datos:** una copia fija de los esquemas `staging` y `marts` del DWH en D1, la
  base SQLite de Cloudflare. No hay ETL ni conexión con el ERP.
- **Herramientas:** las mismas 10 del servidor local, incluida `consultar_sql`
  (en dialecto SQLite).
- **Costos:** el uso de Claude corre por cuenta de quien pregunta. El plan
  gratuito de Cloudflare alcanza: si se agota la cuota diaria, las consultas
  fallan hasta el día siguiente y no se genera ningún cargo.

## Seguridad

Es un servidor público y sin login, así que todo está pensado para que no haya
nada que proteger ni nada que romper:

- **Datos ficticios.** No hay información real de ninguna empresa.
- **Solo lectura, por construcción.** Cada consulta libre se ejecuta como
  subconsulta (`select * from (...) limit n`), y SQLite no admite sentencias que
  escriban dentro de una subconsulta. Además, `src/guardia.ts` rechaza antes de
  ejecutar varias sentencias, comentarios, palabras clave de escritura y tablas
  internas, con mensajes que el modelo puede corregir.
- **Límites.**
  - Consultas: hasta 500 filas por consulta y 8000 caracteres de SQL.
  - Pedidos: hasta 64 KB cada uno y 120 por minuto en total.
  - El límite es global y no por IP, porque los pedidos llegan desde los
    servidores de Claude y la IP no identifica a cada visitante.
- **Sin secretos.** El Worker no usa claves ni credenciales.

## Publicarlo

Hace falta Node 22 y una cuenta gratuita de Cloudflare.

```sh
cd demo-remota
npm ci
npx wrangler login
npx wrangler d1 create erp-mcp-demo
```

**Cargar los datos.** Se exportan desde el DWH local, con `make demo` corriendo.
Las redes de Docker son internas, así que primero hay que publicar el puerto del
DWH solo para tu máquina, con un `docker-compose.override.yml` en la raíz (no se
sube al repo):

```yaml
services:
  dwh-db:
    ports: ["127.0.0.1:5433:5432"]
    networks: [dwh, acceso_local]
networks:
  acceso_local: {}
```

Después de `docker compose up -d dwh-db`:

```sh
PGHOST=localhost PGPORT=5433 PGDATABASE=dwh PGUSER=mcp_reader \
PGPASSWORD="$(cat ../secrets/dwh_mcp_password)" \
uv run python scripts/exportar.py datos.sql

npx wrangler d1 execute erp-mcp-demo --remote --file datos.sql
```

El archivo pesa unos 12 MB y la importación tarda un par de minutos. Para
actualizar los datos más adelante, se borra la base (`npx wrangler d1 delete
erp-mcp-demo`), se crea de nuevo y se vuelve a importar.

**Publicar el servidor.**

```sh
npx wrangler deploy
node scripts/probar.mjs https://erp-mcp-demo.<tu-subdominio>.workers.dev/mcp
```

`probar.mjs` llama a cada herramienta y verifica que las consultas que escriben
se rechacen.

## Agregarlo en Claude

En Claude, en la web o en la aplicación de escritorio: **Configuración →
Conectores → Agregar conector personalizado**, con la URL terminada en `/mcp`.
El plan gratuito permite un conector personalizado.

Preguntas para empezar:

- ¿Qué clientes me compraron en diciembre del año pasado y todavía no volvieron?
- ¿Cuántos días de atraso promedio tiene cada cliente en la cobranza?
- Entró un pedido de $1.850.000 de Autoservicio Río Seco SAS. ¿Lo apruebo?

## Desarrollo

```sh
npx wrangler d1 execute erp-mcp-demo --local --file datos.sql
npm run dev                 # http://localhost:8787/mcp
node scripts/probar.mjs http://localhost:8787/mcp
npm run check               # tipos
npm test                    # validación de consultas
```

Las reglas de negocio (política de crédito, relaciones entre tablas) son una
copia de las del servidor Python y están en `src/modelo.ts`. Si cambian allá,
hay que cambiarlas acá.
