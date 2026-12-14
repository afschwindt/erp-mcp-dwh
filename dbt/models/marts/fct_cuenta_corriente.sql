-- Importe positivo: debe del cliente. Negativo: pagos y notas de crédito.
select
    movimiento_id,
    cliente_id,
    fecha,
    tipo,
    comprobante,
    importe,
    fecha_vto
from {{ ref('stg_cc_movimientos') }}
