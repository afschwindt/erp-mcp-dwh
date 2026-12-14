# Seguridad

## Reportar un problema

No abras un issue público. Usá **Report a vulnerability** en la pestaña Security
del repositorio (reporte privado de GitHub). Respondo dentro de los 7 días.

## Alcance

Este repositorio es una demo con datos ficticios. Aun así está armado con las
mismas reglas que uso en implementaciones reales, y cualquier desvío de ellas
se considera un problema de seguridad:

**Acceso a datos**

- Un rol de base de datos por proceso, con el mínimo permiso necesario:
  `etl_reader` (solo lectura en el ERP), `etl_loader` (escribe solo en `raw`),
  `dbt_runner` (lee `raw`, construye `staging` y `marts`) y `mcp_reader`
  (solo lectura en `marts`).
- `mcp_reader` tiene transacciones de solo lectura por defecto, `statement_timeout`
  de 5 s y límite de conexiones. Aunque desactive el modo solo lectura, no tiene
  permiso de escritura sobre ninguna tabla.
- `PUBLIC` no tiene permisos sobre las bases ni sobre el esquema `public`.

**Servidor MCP**

- No existe una herramienta de SQL libre. Cada herramienta es una consulta
  parametrizada; los fragmentos variables (agrupaciones, orden) salen de listas
  cerradas.
- Los argumentos se validan antes de tocar la base (formatos, rangos de fechas,
  máximo de filas).
- Los errores de base de datos no se devuelven al modelo: se registran con su
  código SQLSTATE y el modelo recibe un mensaje genérico.
- Cada llamada queda en un registro de auditoría (JSON por línea).
- `evaluar_pedido` solo recomienda. No hay ninguna herramienta que escriba.

**Infraestructura**

- Contraseñas aleatorias por rol en `secrets/` (fuera del repo), entregadas a los
  contenedores como Docker secrets, nunca como variables de entorno.
- Las bases no publican puertos. Las redes de Compose son internas (sin salida a
  internet) y el servidor MCP no tiene ruta hacia la base del ERP.
- Contenedores con sistema de archivos de solo lectura, `no-new-privileges`,
  sin capabilities (Postgres solo con las que necesita para arrancar), límites de
  memoria y procesos, y usuario sin privilegios en las imágenes propias.

**Cadena de suministro**

- Dependencias de Python fijadas con hashes en `uv.lock`; las imágenes se
  construyen con `uv sync --frozen`.
- GitHub Actions fijadas por SHA de commit, con permisos de solo lectura y sin
  persistir credenciales en el checkout.
- CI con ruff, bandit, pip-audit y gitleaks. Dependabot para Python, Actions e
  imágenes.
- `scripts/fijar-digests.sh` fija las imágenes de contenedor por digest.

## Fuera de alcance

TLS entre contenedores (viajan por una red interna de Docker en la misma máquina)
y el endurecimiento del host. En una instalación real la conexión al ERP va contra
una réplica y con `sslmode=verify-full`, que se configura con `ERP_SSLMODE` y
`DWH_SSLMODE`.
