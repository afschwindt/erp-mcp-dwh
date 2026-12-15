select
    cod_cond_cpa  as condicion_compra_id,
    descripcion,
    dias_plazo
from {{ source('erp', 'cond_compra') }}
