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
  (solo lectura en `staging` y `marts`; no ve `raw`).
- `mcp_reader` tiene transacciones de solo lectura por defecto, `statement_timeout`
  de 5 s, límites de memoria (`work_mem`, `temp_file_limit`) y de conexiones.
  Aunque desactive el modo solo lectura, no tiene permiso de escritura sobre
  ninguna tabla.
- `PUBLIC` no tiene permisos sobre las bases ni sobre el esquema `public`.

**Servidor MCP**

- Las herramientas específicas son consultas parametrizadas; los fragmentos
  variables (agrupaciones, orden) salen de listas cerradas.
- `consultar_sql` acepta SQL escrito por el modelo, con tres barreras:
  validación previa (`sqlguard.py`: una sola sentencia, solo SELECT, solo
  `staging` y `marts`, sin funciones del sistema ni de archivos, sin bloqueos ni
  `SELECT INTO`), ejecución como subconsulta con límite de filas, y el rol
  `mcp_reader`, que es la barrera que vale aunque las otras fallen.
- Los argumentos se validan antes de tocar la base (formatos, rangos de fechas,
  máximo de filas).
- Los errores de conexión o permisos no se devuelven al modelo: se registran con
  su SQLSTATE y el modelo recibe un mensaje genérico. Los errores de la propia
  consulta (columna inexistente, sintaxis) sí se devuelven, para que la corrija.
- Cada llamada queda en un registro de auditoría (JSON por línea), incluido el
  texto de cada consulta SQL.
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
