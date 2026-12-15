select
    cod_cond_vta          as condicion_venta_id,
    descripcion,
    dias_plazo,
    desc_pronto_pago_pct  as descuento_pronto_pago_pct,
    dias_pronto_pago
from {{ source('erp', 'cond_venta') }}
