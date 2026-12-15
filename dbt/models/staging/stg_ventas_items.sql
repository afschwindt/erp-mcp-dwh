select
    nro_comp        as comprobante,
    renglon,
    cod_art         as articulo_id,
    cod_dep         as deposito,
    cantidad,
    precio_unit     as precio_unitario,
    bonif_pct       as bonificacion_pct,
    costo_unit      as costo_unitario
from {{ source('erp', 'vta_detalle') }}
