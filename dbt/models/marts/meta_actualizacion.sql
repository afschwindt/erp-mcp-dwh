-- Cuándo se cargaron los datos por última vez. Lo expone el servidor MCP
-- para que las respuestas digan a qué fecha corresponden.
select
    (select max(_cargado_en) from {{ source('erp', 'cc_movimientos') }}) as ultima_carga_erp,
    (select max(fecha_emision) from {{ source('erp', 'vta_cabecera') }})  as ultimo_comprobante,
    now()                                                                  as modelos_construidos_en
