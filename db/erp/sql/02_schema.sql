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

-- Tablas de referencia ------------------------------------------------------

CREATE TABLE cnt_plan_cuentas (
    cod_cuenta    varchar(10)  PRIMARY KEY,
    descripcion   varchar(80)  NOT NULL,
    tipo          varchar(2)   NOT NULL CHECK (tipo IN ('AC', 'PA', 'PN', 'IN', 'EG')),
    imputable     boolean      NOT NULL,
    cuenta_padre  varchar(10)  REFERENCES cnt_plan_cuentas,
    fecha_mod     timestamp    NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE cond_venta (
    cod_cond_vta          varchar(4)    PRIMARY KEY,
    descripcion           varchar(60)   NOT NULL,
    dias_plazo            smallint      NOT NULL CHECK (dias_plazo BETWEEN 0 AND 180),
    desc_pronto_pago_pct  numeric(5,2)  NOT NULL DEFAULT 0,
    dias_pronto_pago      smallint      NOT NULL DEFAULT 0,
    fecha_mod             timestamp     NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE cond_compra (
    cod_cond_cpa  varchar(4)   PRIMARY KEY,
    descripcion   varchar(60)  NOT NULL,
    dias_plazo    smallint     NOT NULL CHECK (dias_plazo BETWEEN 0 AND 180),
    fecha_mod     timestamp    NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE vendedores (
    cod_vendedor  varchar(4)    PRIMARY KEY,
    nombre        varchar(60)   NOT NULL,
    zona          varchar(40)   NOT NULL,
    comision_pct  numeric(5,2)  NOT NULL DEFAULT 0,
    activo        boolean       NOT NULL DEFAULT true,
    fecha_mod     timestamp     NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE tes_cuentas (
    cod_cta_tes  varchar(6)   PRIMARY KEY,
    descripcion  varchar(60)  NOT NULL,
    tipo         varchar(5)   NOT NULL CHECK (tipo IN ('CAJA', 'BANCO', 'VALOR')),
    cod_cuenta   varchar(10)  NOT NULL REFERENCES cnt_plan_cuentas,
    fecha_mod    timestamp    NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE medios_pago (
    cod_medio          varchar(4)   PRIMARY KEY,
    descripcion        varchar(60)  NOT NULL,
    tipo               varchar(3)   NOT NULL CHECK (tipo IN ('EFE', 'TRF', 'CHQ', 'ECH', 'RET')),
    dias_acreditacion  smallint     NOT NULL DEFAULT 0,
    cod_cuenta         varchar(10)  NOT NULL REFERENCES cnt_plan_cuentas,
    fecha_mod          timestamp    NOT NULL DEFAULT clock_timestamp()
);

-- Maestros -----------------------------------------------------------------

CREATE TABLE cli_maestro (
    cod_cli         varchar(6)    PRIMARY KEY,
    razon_social    varchar(80)   NOT NULL,
    cuit            varchar(13)   NOT NULL,
    domicilio       varchar(80)   NOT NULL,
    localidad       varchar(60)   NOT NULL,
    provincia       varchar(40)   NOT NULL,
    email           varchar(80),
    cond_iva        char(2)       NOT NULL CHECK (cond_iva IN ('RI', 'MT', 'EX', 'CF')),
    cod_cond_vta    varchar(4)    NOT NULL REFERENCES cond_venta,
    cod_vendedor    varchar(4)    NOT NULL REFERENCES vendedores,
    categoria       char(1)       NOT NULL CHECK (categoria IN ('A', 'B', 'C')),
    limite_credito  numeric(14,2) NOT NULL DEFAULT 0 CHECK (limite_credito >= 0),
    activo          boolean       NOT NULL DEFAULT true,
    fecha_alta      date          NOT NULL,
    fecha_baja      date,
    fecha_mod       timestamp     NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE prv_maestro (
    cod_prov      varchar(6)   PRIMARY KEY,
    razon_social  varchar(80)  NOT NULL,
    cuit          varchar(13)  NOT NULL,
    provincia     varchar(40)  NOT NULL,
    rubro         varchar(40)  NOT NULL,
    cod_cond_cpa  varchar(4)   NOT NULL REFERENCES cond_compra,
    email         varchar(80),
    activo        boolean      NOT NULL DEFAULT true,
    fecha_alta    date         NOT NULL,
    fecha_mod     timestamp    NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE art_maestro (
    cod_art            varchar(10)   PRIMARY KEY,
    descripcion        varchar(120)  NOT NULL,
    rubro              varchar(40)   NOT NULL,
    unidad             varchar(6)    NOT NULL DEFAULT 'UN',
    alicuota_iva       numeric(4,2)  NOT NULL DEFAULT 21,
    precio_lista       numeric(14,2) NOT NULL CHECK (precio_lista >= 0),
    costo              numeric(14,2) NOT NULL CHECK (costo >= 0),
    cod_prov_habitual  varchar(6)    REFERENCES prv_maestro,
    stock_minimo       numeric(12,2) NOT NULL DEFAULT 0,
    activo             boolean       NOT NULL DEFAULT true,
    fecha_mod          timestamp     NOT NULL DEFAULT clock_timestamp()
);

-- Ventas -------------------------------------------------------------------

-- Comprobantes de venta: FC = factura, NC = nota de crédito.
CREATE TABLE vta_cabecera (
    nro_comp       varchar(16)   PRIMARY KEY,
    tipo_comp      char(2)       NOT NULL CHECK (tipo_comp IN ('FC', 'NC')),
    cod_cli        varchar(6)    NOT NULL REFERENCES cli_maestro,
    cod_vendedor   varchar(4)    NOT NULL REFERENCES vendedores,
    cod_cond_vta   varchar(4)    NOT NULL REFERENCES cond_venta,
    fecha_emision  date          NOT NULL,
    fecha_vto      date          NOT NULL,
    neto           numeric(14,2) NOT NULL CHECK (neto >= 0),
    iva            numeric(14,2) NOT NULL CHECK (iva >= 0),
    total          numeric(14,2) NOT NULL CHECK (total >= 0),
    nro_comp_asoc  varchar(16),
    anulado        boolean       NOT NULL DEFAULT false,
    fecha_mod      timestamp     NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE vta_detalle (
    nro_comp     varchar(16)   NOT NULL REFERENCES vta_cabecera,
    renglon      smallint      NOT NULL,
    cod_art      varchar(10)   NOT NULL REFERENCES art_maestro,
    cod_dep      varchar(4)    NOT NULL,
    cantidad     numeric(12,2) NOT NULL CHECK (cantidad > 0),
    precio_unit  numeric(14,2) NOT NULL CHECK (precio_unit >= 0),
    bonif_pct    numeric(5,2)  NOT NULL DEFAULT 0 CHECK (bonif_pct BETWEEN 0 AND 100),
    costo_unit   numeric(14,2) NOT NULL CHECK (costo_unit >= 0),
    fecha_mod    timestamp     NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (nro_comp, renglon)
);

-- Cuenta corriente de clientes: importe positivo = debe (factura),
-- negativo = haber (nota de crédito, recibo).
CREATE TABLE cc_movimientos (
    id_mov     bigint        GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    cod_cli    varchar(6)    NOT NULL REFERENCES cli_maestro,
    fecha      date          NOT NULL,
    tipo_mov   char(2)       NOT NULL CHECK (tipo_mov IN ('FC', 'NC', 'RC')),
    nro_comp   varchar(16)   NOT NULL,
    importe    numeric(14,2) NOT NULL,
    fecha_vto  date,
    fecha_mod  timestamp     NOT NULL DEFAULT clock_timestamp()
);

-- Compras ------------------------------------------------------------------

CREATE TABLE cpa_cabecera (
    id_cpa         bigint        GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    cod_prov       varchar(6)    NOT NULL REFERENCES prv_maestro,
    tipo_comp      char(2)       NOT NULL CHECK (tipo_comp IN ('FC', 'NC')),
    nro_comp       varchar(16)   NOT NULL,
    cod_cond_cpa   varchar(4)    NOT NULL REFERENCES cond_compra,
    fecha_emision  date          NOT NULL,
    fecha_vto      date          NOT NULL,
    neto           numeric(14,2) NOT NULL CHECK (neto >= 0),
    iva            numeric(14,2) NOT NULL CHECK (iva >= 0),
    total          numeric(14,2) NOT NULL CHECK (total >= 0),
    anulado        boolean       NOT NULL DEFAULT false,
    fecha_mod      timestamp     NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (cod_prov, tipo_comp, nro_comp)
);

CREATE TABLE cpa_detalle (
    id_cpa      bigint        NOT NULL REFERENCES cpa_cabecera,
    renglon     smallint      NOT NULL,
    cod_art     varchar(10)   NOT NULL REFERENCES art_maestro,
    cod_dep     varchar(4)    NOT NULL,
    cantidad    numeric(12,2) NOT NULL CHECK (cantidad > 0),
    costo_unit  numeric(14,2) NOT NULL CHECK (costo_unit >= 0),
    fecha_mod   timestamp     NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (id_cpa, renglon)
);

-- Cuenta corriente de proveedores: importe positivo = lo que se le debe
-- (factura), negativo = pagos y notas de crédito.
CREATE TABLE cc_prv_movimientos (
    id_mov     bigint        GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    cod_prov   varchar(6)    NOT NULL REFERENCES prv_maestro,
    fecha      date          NOT NULL,
    tipo_mov   char(2)       NOT NULL CHECK (tipo_mov IN ('FC', 'NC', 'OP')),
    nro_comp   varchar(16)   NOT NULL,
    importe    numeric(14,2) NOT NULL,
    fecha_vto  date,
    fecha_mod  timestamp     NOT NULL DEFAULT clock_timestamp()
);

-- Tesorería ----------------------------------------------------------------

-- RC = recibo de cobranza, OP = orden de pago, DEP = depósito de valores,
-- TRA = transferencia entre cuentas propias, GAS = pago de gastos, IMP = pago de impuestos.
CREATE TABLE tes_comprobantes (
    id_tes     bigint        GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    tipo       varchar(3)    NOT NULL CHECK (tipo IN ('RC', 'OP', 'DEP', 'TRA', 'GAS', 'IMP')),
    nro_comp   varchar(16)   NOT NULL,
    fecha      date          NOT NULL,
    cod_cli    varchar(6)    REFERENCES cli_maestro,
    cod_prov   varchar(6)    REFERENCES prv_maestro,
    concepto   varchar(80)   NOT NULL,
    importe    numeric(14,2) NOT NULL CHECK (importe > 0),
    anulado    boolean       NOT NULL DEFAULT false,
    fecha_mod  timestamp     NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (tipo, nro_comp),
    CHECK (tipo <> 'RC' OR cod_cli IS NOT NULL),
    CHECK (tipo <> 'OP' OR cod_prov IS NOT NULL)
);

-- Valores de cada comprobante: con qué medio y en qué caja o banco.
CREATE TABLE tes_valores (
    id_tes              bigint        NOT NULL REFERENCES tes_comprobantes,
    renglon             smallint      NOT NULL,
    cod_medio           varchar(4)    NOT NULL REFERENCES medios_pago,
    cod_cta_tes         varchar(6)    NOT NULL REFERENCES tes_cuentas,
    importe             numeric(14,2) NOT NULL CHECK (importe > 0),
    nro_valor           varchar(20),
    fecha_acreditacion  date,
    fecha_mod           timestamp     NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (id_tes, renglon)
);

-- Contabilidad -------------------------------------------------------------

CREATE TABLE cnt_asientos (
    id_asiento   bigint        GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    fecha        date          NOT NULL,
    origen       varchar(3)    NOT NULL CHECK (origen IN ('APE', 'VTA', 'CPA', 'TES')),
    referencia   varchar(30)   NOT NULL,
    descripcion  varchar(120)  NOT NULL,
    fecha_mod    timestamp     NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE cnt_asiento_lineas (
    id_asiento  bigint        NOT NULL REFERENCES cnt_asientos,
    renglon     smallint      NOT NULL,
    cod_cuenta  varchar(10)   NOT NULL REFERENCES cnt_plan_cuentas,
    debe        numeric(14,2) NOT NULL DEFAULT 0 CHECK (debe >= 0),
    haber       numeric(14,2) NOT NULL DEFAULT 0 CHECK (haber >= 0),
    fecha_mod   timestamp     NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (id_asiento, renglon),
    CHECK (debe = 0 OR haber = 0)
);

CREATE TABLE stk_saldos (
    cod_art    varchar(10)   NOT NULL REFERENCES art_maestro,
    cod_dep    varchar(4)    NOT NULL,
    cantidad   numeric(12,2) NOT NULL,
    fecha_mod  timestamp     NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (cod_art, cod_dep)
);

-- Índices y triggers de fecha_mod en todas las tablas ------------------------

CREATE INDEX ON cc_movimientos (cod_cli, fecha);
CREATE INDEX ON cc_prv_movimientos (cod_prov, fecha);
CREATE INDEX ON vta_cabecera (cod_cli, fecha_emision);
CREATE INDEX ON cpa_cabecera (cod_prov, fecha_emision);
CREATE INDEX ON cnt_asientos (fecha);

DO $$
DECLARE t text;
BEGIN
    FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'erp' LOOP
        EXECUTE format('CREATE INDEX ON erp.%I (fecha_mod)', t);
        EXECUTE format(
            'CREATE TRIGGER trg_fecha_mod BEFORE UPDATE ON erp.%I '
            'FOR EACH ROW EXECUTE FUNCTION erp.touch_fecha_mod()', t);
    END LOOP;
END;
$$;

RESET ROLE;
