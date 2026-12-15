select
    cod_vendedor  as vendedor_id,
    nombre,
    zona,
    comision_pct,
    activo
from {{ source('erp', 'vendedores') }}
