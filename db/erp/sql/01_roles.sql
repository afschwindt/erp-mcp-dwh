-- erp_app simula la aplicación del ERP (dueña de las tablas).
-- etl_reader es el único usuario que usa el proceso de extracción: solo lectura.

REVOKE ALL ON DATABASE :"DBNAME" FROM PUBLIC;
REVOKE ALL ON SCHEMA public FROM PUBLIC;

CREATE ROLE erp_app LOGIN PASSWORD :'app_password';
CREATE ROLE etl_reader LOGIN PASSWORD :'etl_password' CONNECTION LIMIT 3;

ALTER ROLE erp_app SET search_path = erp;
ALTER ROLE etl_reader SET search_path = erp;
ALTER ROLE etl_reader SET default_transaction_read_only = on;
ALTER ROLE etl_reader SET statement_timeout = '10min';
ALTER ROLE etl_reader SET idle_in_transaction_session_timeout = '1min';

GRANT CONNECT ON DATABASE :"DBNAME" TO erp_app, etl_reader;

CREATE SCHEMA erp AUTHORIZATION erp_app;
GRANT USAGE ON SCHEMA erp TO etl_reader;
ALTER DEFAULT PRIVILEGES FOR ROLE erp_app IN SCHEMA erp GRANT SELECT ON TABLES TO etl_reader;
