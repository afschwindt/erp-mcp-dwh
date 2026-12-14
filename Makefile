COMPOSE ?= docker compose
RUN     := $(COMPOSE) --profile jobs run --rm

.PHONY: help secretos up build demo seed etl dbt simular mcp test test-integracion lint auditoria down limpiar

help:
	@echo "make demo       levanta las bases, genera datos, corre el ETL y dbt"
	@echo "make simular    agrega un día de movimientos y vuelve a cargar"
	@echo "make mcp        corre el servidor MCP por stdio (lo usa Claude Desktop)"
	@echo "make test       pruebas unitarias"
	@echo "make lint       ruff + bandit"
	@echo "make auditoria  busca vulnerabilidades conocidas en las dependencias"
	@echo "make limpiar    baja todo y borra los volúmenes"

secretos:
	@sh scripts/generar-secretos.sh

up: secretos
	$(COMPOSE) up -d --wait erp-db dwh-db

build:
	$(COMPOSE) --profile jobs build

demo: up build seed etl dbt

seed:
	$(RUN) seed

etl:
	$(RUN) etl

dbt:
	$(RUN) dbt

simular:
	$(RUN) seed erp-seed --simular-dia
	$(MAKE) etl dbt

mcp:
	@$(RUN) -T mcp

test:
	uv run pytest

test-integracion:
	uv run pytest -m integration

lint:
	uv run ruff check .
	uv run ruff format --check .
	uv run bandit -q -c pyproject.toml -r src

auditoria:
	uv export --frozen --all-groups --no-emit-project --format requirements-txt \
	  | uv run pip-audit --strict --require-hashes --disable-pip -r /dev/stdin

down:
	$(COMPOSE) down

limpiar:
	$(COMPOSE) --profile jobs down -v --remove-orphans
