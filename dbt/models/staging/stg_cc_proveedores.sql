select
    id_mov          as movimiento_id,
    cod_prov        as proveedor_id,
    fecha,
    case tipo_mov
        when 'FC' then 'factura'
        when 'NC' then 'nota de crédito'
        when 'OP' then 'orden de pago'
    end             as tipo,
    nro_comp        as comprobante,
    importe,
    fecha_vto
from {{ source('erp', 'cc_prv_movimientos') }}
