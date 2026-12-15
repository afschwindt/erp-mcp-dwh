select
    id_cpa          as compra_id,
    renglon,
    cod_art         as articulo_id,
    cod_dep         as deposito,
    cantidad,
    costo_unit      as costo_unitario
from {{ source('erp', 'cpa_detalle') }}
