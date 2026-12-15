-- Copia fiel de las tablas del ERP. Sin transformaciones: eso lo hace dbt.

SET ROLE etl_loader;
SET search_path = raw;

CREATE TABLE cnt_plan_cuentas (
    cod_cuenta    varchar(10) NOT NULL,
    descripcion   varchar(80),
    tipo          varchar(2),
    imputable     boolean,
    cuenta_padre  varchar(10),
    fecha_mod     timestamp NOT NULL,
    _cargado_en   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (cod_cuenta)
);

CREATE TABLE cond_venta (
    cod_cond_vta          varchar(4) NOT NULL,
    descripcion           varchar(60),
    dias_plazo            smallint,
    desc_pronto_pago_pct  numeric(5,2),
    dias_pronto_pago      smallint,
    fecha_mod             timestamp NOT NULL,
    _cargado_en           timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (cod_cond_vta)
);

CREATE TABLE cond_compra (
    cod_cond_cpa  varchar(4) NOT NULL,
    descripcion   varchar(60),
    dias_plazo    smallint,
    fecha_mod     timestamp NOT NULL,
    _cargado_en   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (cod_cond_cpa)
);

CREATE TABLE vendedores (
    cod_vendedor  varchar(4) NOT NULL,
    nombre        varchar(60),
    zona          varchar(40),
    comision_pct  numeric(5,2),
    activo        boolean,
    fecha_mod     timestamp NOT NULL,
    _cargado_en   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (cod_vendedor)
);

CREATE TABLE tes_cuentas (
    cod_cta_tes  varchar(6) NOT NULL,
    descripcion  varchar(60),
    tipo         varchar(5),
    cod_cuenta   varchar(10),
    fecha_mod    timestamp NOT NULL,
    _cargado_en  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (cod_cta_tes)
);

CREATE TABLE medios_pago (
    cod_medio          varchar(4) NOT NULL,
    descripcion        varchar(60),
    tipo               varchar(3),
    dias_acreditacion  smallint,
    cod_cuenta         varchar(10),
    fecha_mod          timestamp NOT NULL,
    _cargado_en        timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (cod_medio)
);

CREATE TABLE cli_maestro (
    cod_cli         varchar(6) NOT NULL,
    razon_social    varchar(80),
    cuit            varchar(13),
    domicilio       varchar(80),
    localidad       varchar(60),
    provincia       varchar(40),
    email           varchar(80),
    cond_iva        char(2),
    cod_cond_vta    varchar(4),
    cod_vendedor    varchar(4),
    categoria       char(1),
    limite_credito  numeric(14,2),
    activo          boolean,
    fecha_alta      date,
    fecha_baja      date,
    fecha_mod       timestamp NOT NULL,
    _cargado_en     timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (cod_cli)
);

CREATE TABLE prv_maestro (
    cod_prov      varchar(6) NOT NULL,
    razon_social  varchar(80),
    cuit          varchar(13),
    provincia     varchar(40),
    rubro         varchar(40),
    cod_cond_cpa  varchar(4),
    email         varchar(80),
    activo        boolean,
    fecha_alta    date,
    fecha_mod     timestamp NOT NULL,
    _cargado_en   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (cod_prov)
);

CREATE TABLE art_maestro (
    cod_art            varchar(10) NOT NULL,
    descripcion        varchar(120),
    rubro              varchar(40),
    unidad             varchar(6),
    alicuota_iva       numeric(4,2),
    precio_lista       numeric(14,2),
    costo              numeric(14,2),
    cod_prov_habitual  varchar(6),
    stock_minimo       numeric(12,2),
    activo             boolean,
    fecha_mod          timestamp NOT NULL,
    _cargado_en        timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (cod_art)
);

CREATE TABLE vta_cabecera (
    nro_comp       varchar(16) NOT NULL,
    tipo_comp      char(2),
    cod_cli        varchar(6),
    cod_vendedor   varchar(4),
    cod_cond_vta   varchar(4),
    fecha_emision  date,
    fecha_vto      date,
    neto           numeric(14,2),
    iva            numeric(14,2),
    total          numeric(14,2),
    nro_comp_asoc  varchar(16),
    anulado        boolean,
    fecha_mod      timestamp NOT NULL,
    _cargado_en    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (nro_comp)
);

CREATE TABLE vta_detalle (
    nro_comp     varchar(16) NOT NULL,
    renglon      smallint NOT NULL,
    cod_art      varchar(10),
    cod_dep      varchar(4),
    cantidad     numeric(12,2),
    precio_unit  numeric(14,2),
    bonif_pct    numeric(5,2),
    costo_unit   numeric(14,2),
    fecha_mod    timestamp NOT NULL,
    _cargado_en  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (nro_comp, renglon)
);

CREATE TABLE cc_movimientos (
    id_mov       bigint NOT NULL,
    cod_cli      varchar(6),
    fecha        date,
    tipo_mov     char(2),
    nro_comp     varchar(16),
    importe      numeric(14,2),
    fecha_vto    date,
    fecha_mod    timestamp NOT NULL,
    _cargado_en  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (id_mov)
);

CREATE TABLE cpa_cabecera (
    id_cpa         bigint NOT NULL,
    cod_prov       varchar(6),
    tipo_comp      char(2),
    nro_comp       varchar(16),
    cod_cond_cpa   varchar(4),
    fecha_emision  date,
    fecha_vto      date,
    neto           numeric(14,2),
    iva            numeric(14,2),
    total          numeric(14,2),
    anulado        boolean,
    fecha_mod      timestamp NOT NULL,
    _cargado_en    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (id_cpa)
);

CREATE TABLE cpa_detalle (
    id_cpa       bigint NOT NULL,
    renglon      smallint NOT NULL,
    cod_art      varchar(10),
    cod_dep      varchar(4),
    cantidad     numeric(12,2),
    costo_unit   numeric(14,2),
    fecha_mod    timestamp NOT NULL,
    _cargado_en  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (id_cpa, renglon)
);

CREATE TABLE cc_prv_movimientos (
    id_mov       bigint NOT NULL,
    cod_prov     varchar(6),
    fecha        date,
    tipo_mov     char(2),
    nro_comp     varchar(16),
    importe      numeric(14,2),
    fecha_vto    date,
    fecha_mod    timestamp NOT NULL,
    _cargado_en  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (id_mov)
);

CREATE TABLE tes_comprobantes (
    id_tes       bigint NOT NULL,
    tipo         varchar(3),
    nro_comp     varchar(16),
    fecha        date,
    cod_cli      varchar(6),
    cod_prov     varchar(6),
    concepto     varchar(80),
    importe      numeric(14,2),
    anulado      boolean,
    fecha_mod    timestamp NOT NULL,
    _cargado_en  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (id_tes)
);

CREATE TABLE tes_valores (
    id_tes              bigint NOT NULL,
    renglon             smallint NOT NULL,
    cod_medio           varchar(4),
    cod_cta_tes         varchar(6),
    importe             numeric(14,2),
    nro_valor           varchar(20),
    fecha_acreditacion  date,
    fecha_mod           timestamp NOT NULL,
    _cargado_en         timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (id_tes, renglon)
);

CREATE TABLE cnt_asientos (
    id_asiento   bigint NOT NULL,
    fecha        date,
    origen       varchar(3),
    referencia   varchar(30),
    descripcion  varchar(120),
    fecha_mod    timestamp NOT NULL,
    _cargado_en  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (id_asiento)
);

CREATE TABLE cnt_asiento_lineas (
    id_asiento   bigint NOT NULL,
    renglon      smallint NOT NULL,
    cod_cuenta   varchar(10),
    debe         numeric(14,2),
    haber        numeric(14,2),
    fecha_mod    timestamp NOT NULL,
    _cargado_en  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (id_asiento, renglon)
);

CREATE TABLE stk_saldos (
    cod_art      varchar(10) NOT NULL,
    cod_dep      varchar(4) NOT NULL,
    cantidad     numeric(12,2),
    fecha_mod    timestamp NOT NULL,
    _cargado_en  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (cod_art, cod_dep)
);

-- Último fecha_mod procesado por tabla.
CREATE TABLE _watermarks (
    tabla            text        PRIMARY KEY,
    ultimo_fecha_mod timestamp   NOT NULL,
    filas_ultima     integer     NOT NULL,
    actualizado_en   timestamptz NOT NULL DEFAULT now()
);

RESET ROLE;
