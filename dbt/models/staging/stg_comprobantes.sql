select
    nro_comp        as comprobante,
    case tipo_comp when 'FC' then 'factura' when 'NC' then 'nota de crédito' end as tipo,
    cod_cli         as cliente_id,
    fecha_emision,
    fecha_vto,
    total,
    anulado
from {{ source('erp', 'vta_cabecera') }}
