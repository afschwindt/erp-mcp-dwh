# erp-mcp-dwh

Cómo conectar los datos de un ERP a Claude sin darle acceso directo a la base:
extracción incremental a un data warehouse, modelado con dbt y un servidor MCP
de solo lectura.

Todo corre en local con Docker. Los datos son ficticios: una distribuidora de
materiales con 140 clientes, 19 proveedores y dos años de operaciones completas:
ventas, compras, cobranzas y pagos con distintos medios, depósitos de cheques,
gastos, liquidación de IVA y la contabilidad que generan.

```
ERP (PostgreSQL, esquema "legacy", 20 tablas)
  │   etl_reader · solo lectura · incremental por fecha_mod
  ▼
DWH  raw ──dbt──▶ staging ──▶ marts
                    │           │   mcp_reader · solo lectura · timeout 5 s
                    └─────┬─────┘
                          ▼
                 servidor MCP (stdio) ──▶ Claude
```

## Qué tiene el ERP de ejemplo

| Área | Tablas |
|---|---|
| Maestros | clientes, proveedores, artículos, vendedores |
| Condiciones | condiciones de venta (plazo, pronto pago), condiciones de compra |
| Ventas | facturas y notas de crédito con detalle, cuenta corriente de clientes |
| Compras | facturas y notas de crédito de proveedores con detalle, cuenta corriente de proveedores |
| Tesorería | recibos, órdenes de pago, depósitos, transferencias, gastos e impuestos; sus valores por medio de pago (efectivo, transferencia, cheque, echeq, retenciones); cajas y bancos |
| Contabilidad | plan de cuentas y un asiento por cada operación |
| Stock | saldo por artículo y depósito |

Los asientos se generan solos y balancean, y los saldos de Deudores por ventas y
de Proveedores coinciden con las cuentas corrientes: dbt lo verifica en cada corrida.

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

### En Windows

Usá Git Bash (o WSL). `make` no viene incluido: se instala con
`winget install ezwinports.make`. Sin `make`, los mismos pasos son:

```sh
sh scripts/generar-secretos.sh
docker compose up -d --wait erp-db dwh-db
docker compose --profile jobs build
docker compose --profile jobs run --rm seed
docker compose --profile jobs run --rm etl
docker compose --profile jobs run --rm dbt
```

Las contraseñas tienen que existir antes del primer `docker compose up`: si no,
Docker crea carpetas vacías en su lugar y el script avisa cómo arreglarlo.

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
- Entró un pedido de $1.850.000 de Autoservicio Río Seco SAS. ¿Lo apruebo?
- ¿Cuántos días promedio tiene la deuda de cada cliente?
- ¿Cómo se repartieron las cobranzas del último trimestre por medio de pago?
- ¿Qué cheques se acreditan la semana que viene?
- ¿A qué proveedores les debemos facturas vencidas?
- Armame el estado de resultados de este año por mes.

## Probarlo sin instalar nada

En [`demo-remota/`](demo-remota) hay una versión del servidor MCP pensada para
publicarse en Cloudflare Workers, con una copia fija de los datos en D1 (SQLite).
Tiene las mismas herramientas, también de solo lectura, y se agrega en Claude como
conector con una URL. El consumo de Claude corre por cuenta de quien pregunta.
El README de esa carpeta explica cómo publicarla.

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
| `describir_datos` | Lista tablas y columnas disponibles, con su descripción |
| `consultar_sql` | Consulta SELECT de solo lectura sobre `staging` y `marts` |

## Decisiones de diseño

**Dos niveles de acceso.** Lo que se pregunta todos los días, y lo que tiene reglas
de negocio (crédito, deuda vencida), tiene una herramienta propia: una consulta
escrita y probada por alguien que conoce el negocio. Para todo lo demás está
`consultar_sql`: Claude ve qué hay con `describir_datos` y arma la consulta. Así
puede responder cosas que nadie anticipó sin esperar a que se programe una
herramienta nueva.

**SQL libre, pero acotado.** `consultar_sql` tiene tres barreras, de afuera hacia
adentro:

1. El servidor valida la consulta antes de enviarla: una sola sentencia, solo
   SELECT, solo los esquemas `staging` y `marts`, sin funciones del sistema.
2. La ejecuta como subconsulta con límite de filas.
3. La base la corre con un rol que solo puede leer esos dos esquemas, en
   transacciones de solo lectura, con timeout de 5 s y límite de memoria. Aunque
   las dos barreras anteriores fallaran, ese rol no puede escribir ni ver `raw`.

**Los datos se explican solos.** Las descripciones de tablas y columnas de dbt se
guardan como comentarios en PostgreSQL. `describir_datos` las lee: Claude sabe que
en la cuenta corriente un importe negativo es un pago, o que las ventas son netas
de IVA, sin que nadie se lo aclare en cada pregunta.

**El ERP no se toca.** La extracción usa un usuario de solo lectura y trae solo lo
que cambió desde la última corrida (`fecha_mod` con un margen de 5 minutos para
transacciones que confirman tarde). En producción apunta a una réplica.

**Un rol por proceso.** Quien extrae no puede leer los modelos, dbt no puede tocar
el ERP y el servidor MCP solo lee `staging` y `marts`. El detalle está en
[SECURITY.md](SECURITY.md).

**Imputación FIFO.** Los recibos de muchos ERPs no indican qué facturas cancelan.
Los saldos por factura imputan pagos y notas de crédito a las más antiguas, y un
test verifica que lo pendiente coincide con el saldo de cada cliente y proveedor.

**La política de crédito es un archivo.** Las reglas están en
[`politica_credito.yaml`](src/erpdemo/politica_credito.yaml), validadas al cargar y
cubiertas por tests. Cambiar un umbral no requiere tocar código.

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
- El stock es una foto por depósito: el ERP de ejemplo no registra movimientos de
  stock, así que no se puede reconstruir el stock a una fecha pasada.
- Las notas de crédito de venta no tienen detalle por artículo: impactan en cuenta
  corriente y contabilidad, pero no en las ventas por artículo.
- Los CUIT son ficticios, con dígito verificador inválido a propósito.
- Los modelos se reconstruyen completos en cada corrida. Con volúmenes grandes,
  los hechos pasan a ser incrementales.

## Licencia

[MIT](LICENSE)
