-- Esquema de un ERP "legacy" típico: nombres abreviados, importes en pesos,
-- y una columna fecha_mod en cada tabla que el ERP actualiza en cada cambio.

SET ROLE erp_app;
SET search_path = erp;

CREATE FUNCTION touch_fecha_mod() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    NEW.fecha_mod := clock_timestamp();
    RETURN NEW;
END;
$$;

CREATE TABLE cli_maestro (
    cod_cli         varchar(6)    PRIMARY KEY,
    razon_social    varchar(80)   NOT NULL,
    provincia       varchar(40)   NOT NULL,
    cond_iva        char(2)       NOT NULL CHECK (cond_iva IN ('RI', 'MT', 'EX', 'CF')),
    limite_credito  numeric(14,2) NOT NULL DEFAULT 0 CHECK (limite_credito >= 0),
    cond_pago_dias  smallint      NOT NULL DEFAULT 30 CHECK (cond_pago_dias BETWEEN 0 AND 180),
    activo          boolean       NOT NULL DEFAULT true,
    fecha_alta      date          NOT NULL,
    fecha_mod       timestamp     NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE art_maestro (
    cod_art       varchar(10)   PRIMARY KEY,
    descripcion   varchar(120)  NOT NULL,
    rubro         varchar(40)   NOT NULL,
    precio_lista  numeric(14,2) NOT NULL CHECK (precio_lista >= 0),
    costo         numeric(14,2) NOT NULL CHECK (costo >= 0),
    activo        boolean       NOT NULL DEFAULT true,
    fecha_mod     timestamp     NOT NULL DEFAULT clock_timestamp()
);

-- Comprobantes de venta: FC = factura, NC = nota de crédito.
CREATE TABLE vta_cabecera (
    nro_comp       varchar(16)   PRIMARY KEY,
    tipo_comp      char(2)       NOT NULL CHECK (tipo_comp IN ('FC', 'NC')),
    cod_cli        varchar(6)    NOT NULL REFERENCES cli_maestro,
    fecha_emision  date          NOT NULL,
    fecha_vto      date          NOT NULL,
    total          numeric(14,2) NOT NULL CHECK (total >= 0),
    anulado        boolean       NOT NULL DEFAULT false,
    fecha_mod      timestamp     NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE vta_detalle (
    nro_comp     varchar(16)   NOT NULL REFERENCES vta_cabecera,
    renglon      smallint      NOT NULL,
    cod_art      varchar(10)   NOT NULL REFERENCES art_maestro,
    cantidad     numeric(12,2) NOT NULL CHECK (cantidad > 0),
    precio_unit  numeric(14,2) NOT NULL CHECK (precio_unit >= 0),
    bonif_pct    numeric(5,2)  NOT NULL DEFAULT 0 CHECK (bonif_pct BETWEEN 0 AND 100),
    costo_unit   numeric(14,2) NOT NULL CHECK (costo_unit >= 0),
    fecha_mod    timestamp     NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (nro_comp, renglon)
);

-- Cuenta corriente: importe positivo = debe (factura), negativo = haber (NC, recibo).
CREATE TABLE cc_movimientos (
    id_mov     bigint        GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    cod_cli    varchar(6)    NOT NULL REFERENCES cli_maestro,
    fecha      date          NOT NULL,
    tipo_mov   char(2)       NOT NULL CHECK (tipo_mov IN ('FC', 'NC', 'RC')),
    nro_comp   varchar(16)   NOT NULL,
    importe    numeric(14,2) NOT NULL,
    fecha_vto  date,
    fecha_mod  timestamp     NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE stk_saldos (
    cod_art    varchar(10)   NOT NULL REFERENCES art_maestro,
    cod_dep    varchar(4)    NOT NULL,
    cantidad   numeric(12,2) NOT NULL,
    fecha_mod  timestamp     NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (cod_art, cod_dep)
);

CREATE INDEX ON cli_maestro (fecha_mod);
CREATE INDEX ON art_maestro (fecha_mod);
CREATE INDEX ON vta_cabecera (fecha_mod);
CREATE INDEX ON vta_detalle (fecha_mod);
CREATE INDEX ON cc_movimientos (fecha_mod);
CREATE INDEX ON cc_movimientos (cod_cli, fecha);
CREATE INDEX ON stk_saldos (fecha_mod);

CREATE TRIGGER trg_fecha_mod BEFORE UPDATE ON cli_maestro    FOR EACH ROW EXECUTE FUNCTION touch_fecha_mod();
CREATE TRIGGER trg_fecha_mod BEFORE UPDATE ON art_maestro    FOR EACH ROW EXECUTE FUNCTION touch_fecha_mod();
CREATE TRIGGER trg_fecha_mod BEFORE UPDATE ON vta_cabecera   FOR EACH ROW EXECUTE FUNCTION touch_fecha_mod();
CREATE TRIGGER trg_fecha_mod BEFORE UPDATE ON vta_detalle    FOR EACH ROW EXECUTE FUNCTION touch_fecha_mod();
CREATE TRIGGER trg_fecha_mod BEFORE UPDATE ON cc_movimientos FOR EACH ROW EXECUTE FUNCTION touch_fecha_mod();
CREATE TRIGGER trg_fecha_mod BEFORE UPDATE ON stk_saldos     FOR EACH ROW EXECUTE FUNCTION touch_fecha_mod();

RESET ROLE;
