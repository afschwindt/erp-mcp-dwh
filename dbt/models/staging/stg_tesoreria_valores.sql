select
    id_tes              as tesoreria_id,
    renglon,
    cod_medio           as medio_pago_id,
    cod_cta_tes         as cuenta_tesoreria_id,
    importe,
    nro_valor,
    fecha_acreditacion
from {{ source('erp', 'tes_valores') }}
