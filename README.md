# erp-mcp-dwh

Cómo conectar los datos de un ERP a Claude sin darle acceso directo a la base:
extracción incremental a un data warehouse, modelado con dbt y un servidor MCP
de solo lectura con herramientas pensadas para el negocio.

Todo corre en local con Docker. Los datos son ficticios: una distribuidora de
materiales con 140 clientes y dos años de facturación, cobranzas y stock.

```
ERP (PostgreSQL, esquema "legacy")
  │   etl_reader · solo lectura · incremental por fecha_mod
  ▼
DWH  raw ──dbt──▶ staging ──▶ marts
                               │   mcp_reader · solo lectura · timeout 5 s
                               ▼
                        servidor MCP (stdio) ──▶ Claude
```

## Levantarlo

Requisitos: Docker con Compose v2 y `make`.

```sh
git clone https://github.com/afschwindt/erp-mcp-dwh.git
cd erp-mcp-dwh
make demo
```

`make demo` genera una contraseña aleatoria por rol en `secrets/`, levanta las dos
bases, carga los datos de ejemplo, corre la extracción y construye los modelos con
sus tests.

Para ver la carga incremental en acción:

```sh
make simular   # agrega un día de facturas y cambios en maestros, y vuelve a cargar
```

## Conectarlo a Claude Desktop

En `claude_desktop_config.json` (Configuración → Desarrollador → Editar configuración):

```json
{
  "mcpServers": {
    "erp-dwh": {
      "command": "docker",
      "args": [
        "compose", "-f", "/ruta/absoluta/a/erp-mcp-dwh/docker-compose.yml",
        "--profile", "jobs", "run", "--rm", "-T", "mcp"
      ]
    }
  }
}
```

Reiniciá Claude Desktop y probá con preguntas como:

- ¿Qué clientes me deben hace más de 60 días?
- ¿Cómo vienen las ventas por rubro este semestre contra el anterior?
- Entró un pedido de $1.850.000 de Maderera Las Lomas. ¿Lo apruebo?
- ¿Cuánto stock hay de látex en el depósito norte?

## Herramientas

| Herramienta | Qué hace |
|---|---|
| `buscar_clientes` | Busca por razón social y devuelve el código |
| `ventas_por_periodo` | Ventas netas, margen y facturas por mes, rubro, cliente o provincia |
| `top_articulos` | Ranking por importe, margen o unidades |
| `clientes_con_deuda_vencida` | Deuda vencida por cliente a partir de N días |
| `estado_credito` | Saldo, límite, deuda por antigüedad y facturas abiertas |
| `evaluar_pedido` | Recomienda aprobar, revisar o rechazar según la política de crédito |
| `stock_disponible` | Stock por depósito |
| `actualizacion_datos` | A qué fecha corresponden los datos |

## Decisiones de diseño

**Herramientas en lugar de SQL libre.** Darle a un modelo una herramienta que
ejecuta SQL es rápido de armar, pero deja la seguridad y la exactitud librada a
cada consulta que escriba. Acá el modelo solo puede usar consultas que alguien que
conoce el negocio escribió y probó: qué es "deuda vencida", cómo se imputa un pago,
qué importes van con o sin IVA. Si falta una pregunta, se agrega una herramienta.

**El ERP no se toca.** La extracción usa un usuario de solo lectura y trae solo lo
que cambió desde la última corrida (`fecha_mod` con un margen de 5 minutos para
transacciones que confirman tarde). En producción apunta a una réplica.

**Un rol por proceso.** Quien extrae no puede leer los modelos finales, dbt no
puede tocar el ERP y el servidor MCP solo ve el esquema `marts`, en transacciones
de solo lectura y con timeout. El detalle está en [SECURITY.md](SECURITY.md).

**Imputación FIFO.** Los recibos de muchos ERPs no indican qué facturas cancelan.
`fct_comprobantes_abiertos` imputa pagos y notas de crédito a las facturas más
antiguas, y un test de dbt verifica que la suma de lo pendiente coincide con el
saldo de cada cliente.

**La política de crédito es un archivo.** Las reglas están en
[`politica_credito.yaml`](src/erpdemo/politica_credito.yaml), validadas al cargar y
cubiertas por tests. Cambiar un umbral no requiere tocar código, y el agente
siempre explica qué regla aplicó.

## Desarrollo

Con [uv](https://docs.astral.sh/uv/):

```sh
uv sync --all-groups
make test        # unitarias, sin base de datos
make lint        # ruff y bandit
make auditoria   # vulnerabilidades conocidas en dependencias
```

Las pruebas de integración corren contra el DWH cargado (en CI se levanta un
Postgres efímero):

```sh
DWH_HOST=localhost DWH_PASSWORD_FILE=secrets/dwh_mcp_password make test-integracion
```

Antes de publicar un cambio de imágenes, `scripts/fijar-digests.sh` las fija por digest.

## Limitaciones

- Las bajas físicas en el ERP no se detectan: el modelo asume que el ERP anula en
  lugar de borrar, que es lo habitual. Si no fuera así, hace falta una
  reconciliación periódica por clave.
- Las notas de crédito del ERP de ejemplo no tienen detalle por artículo: impactan
  en cuenta corriente pero no en las ventas por artículo.
- Los modelos se reconstruyen completos en cada corrida. Con volúmenes grandes,
  `fct_ventas` pasa a ser incremental.

## Licencia

[MIT](LICENSE)
