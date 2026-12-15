select
    id_asiento  as asiento_id,
    fecha,
    case origen
        when 'APE' then 'apertura'
        when 'VTA' then 'ventas'
        when 'CPA' then 'compras'
        when 'TES' then 'tesorería'
    end         as origen,
    referencia,
    descripcion
from {{ source('erp', 'cnt_asientos') }}
