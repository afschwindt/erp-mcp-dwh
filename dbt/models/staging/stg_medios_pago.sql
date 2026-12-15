select
    cod_medio  as medio_pago_id,
    descripcion,
    case tipo
        when 'EFE' then 'efectivo'
        when 'TRF' then 'transferencia'
        when 'CHQ' then 'cheque'
        when 'ECH' then 'echeq'
        when 'RET' then 'retención'
    end        as tipo,
    dias_acreditacion,
    cod_cuenta as cuenta_contable
from {{ source('erp', 'medios_pago') }}
