-- Un rol por responsabilidad:
--   etl_loader  escribe solo en raw
--   dbt_runner  lee raw y construye staging y marts
--   mcp_reader  lee staging y marts, en transacciones de solo lectura y con límites

REVOKE ALL ON DATABASE :"DBNAME" FROM PUBLIC;
REVOKE ALL ON SCHEMA public FROM PUBLIC;

CREATE ROLE etl_loader LOGIN PASSWORD :'loader_password' CONNECTION LIMIT 3;
CREATE ROLE dbt_runner LOGIN PASSWORD :'dbt_password' CONNECTION LIMIT 4;
CREATE ROLE mcp_reader LOGIN PASSWORD :'mcp_password' CONNECTION LIMIT 5;

ALTER ROLE etl_loader SET search_path = raw;
ALTER ROLE mcp_reader SET search_path = marts, staging;
ALTER ROLE mcp_reader SET default_transaction_read_only = on;
ALTER ROLE mcp_reader SET statement_timeout = '5s';
ALTER ROLE mcp_reader SET lock_timeout = '2s';
ALTER ROLE mcp_reader SET idle_in_transaction_session_timeout = '10s';
ALTER ROLE mcp_reader SET work_mem = '32MB';
ALTER ROLE mcp_reader SET temp_file_limit = '256MB';

GRANT CONNECT ON DATABASE :"DBNAME" TO etl_loader, dbt_runner, mcp_reader;
-- dbt ejecuta "create schema if not exists", que exige este permiso aunque el esquema exista.
GRANT CREATE ON DATABASE :"DBNAME" TO dbt_runner;

CREATE SCHEMA raw     AUTHORIZATION etl_loader;
CREATE SCHEMA staging AUTHORIZATION dbt_runner;
CREATE SCHEMA marts   AUTHORIZATION dbt_runner;

GRANT USAGE ON SCHEMA raw TO dbt_runner;
ALTER DEFAULT PRIVILEGES FOR ROLE etl_loader IN SCHEMA raw GRANT SELECT ON TABLES TO dbt_runner;

GRANT USAGE ON SCHEMA staging, marts TO mcp_reader;
ALTER DEFAULT PRIVILEGES FOR ROLE dbt_runner IN SCHEMA staging GRANT SELECT ON TABLES TO mcp_reader;
ALTER DEFAULT PRIVILEGES FOR ROLE dbt_runner IN SCHEMA marts GRANT SELECT ON TABLES TO mcp_reader;
