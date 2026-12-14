-- Copia fiel de las tablas del ERP. Sin transformaciones: eso lo hace dbt.

SET ROLE etl_loader;
SET search_path = raw;

CREATE TABLE cli_maestro (
    cod_cli         varchar(6)    PRIMARY KEY,
    razon_social    varchar(80),
    provincia       varchar(40),
    cond_iva        char(2),
    limite_credito  numeric(14,2),
    cond_pago_dias  smallint,
    activo          boolean,
    fecha_alta      date,
    fecha_mod       timestamp     NOT NULL,
    _cargado_en     timestamptz   NOT NULL DEFAULT now()
);

CREATE TABLE art_maestro (
    cod_art       varchar(10)   PRIMARY KEY,
    descripcion   varchar(120),
    rubro         varchar(40),
    precio_lista  numeric(14,2),
    costo         numeric(14,2),
    activo        boolean,
    fecha_mod     timestamp     NOT NULL,
    _cargado_en   timestamptz   NOT NULL DEFAULT now()
);

CREATE TABLE vta_cabecera (
    nro_comp       varchar(16)   PRIMARY KEY,
    tipo_comp      char(2),
    cod_cli        varchar(6),
    fecha_emision  date,
    fecha_vto      date,
    total          numeric(14,2),
    anulado        boolean,
    fecha_mod      timestamp     NOT NULL,
    _cargado_en    timestamptz   NOT NULL DEFAULT now()
);

CREATE TABLE vta_detalle (
    nro_comp     varchar(16),
    renglon      smallint,
    cod_art      varchar(10),
    cantidad     numeric(12,2),
    precio_unit  numeric(14,2),
    bonif_pct    numeric(5,2),
    costo_unit   numeric(14,2),
    fecha_mod    timestamp     NOT NULL,
    _cargado_en  timestamptz   NOT NULL DEFAULT now(),
    PRIMARY KEY (nro_comp, renglon)
);

CREATE TABLE cc_movimientos (
    id_mov       bigint        PRIMARY KEY,
    cod_cli      varchar(6),
    fecha        date,
    tipo_mov     char(2),
    nro_comp     varchar(16),
    importe      numeric(14,2),
    fecha_vto    date,
    fecha_mod    timestamp     NOT NULL,
    _cargado_en  timestamptz   NOT NULL DEFAULT now()
);

CREATE TABLE stk_saldos (
    cod_art      varchar(10),
    cod_dep      varchar(4),
    cantidad     numeric(12,2),
    fecha_mod    timestamp     NOT NULL,
    _cargado_en  timestamptz   NOT NULL DEFAULT now(),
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
