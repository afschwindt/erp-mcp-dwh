select
    id_mov          as movimiento_id,
    cod_cli         as cliente_id,
    fecha,
    case tipo_mov
        when 'FC' then 'factura'
        when 'NC' then 'nota de crédito'
        when 'RC' then 'recibo'
    end             as tipo,
    nro_comp        as comprobante,
    importe,
    fecha_vto
from {{ source('erp', 'cc_movimientos') }}
