select
    nro_comp        as comprobante,
    case tipo_comp when 'FC' then 'factura' when 'NC' then 'nota de crédito' end as tipo,
    cod_cli         as cliente_id,
    cod_vendedor    as vendedor_id,
    cod_cond_vta    as condicion_venta_id,
    fecha_emision,
    fecha_vto,
    neto,
    iva,
    total,
    nro_comp_asoc   as comprobante_asociado,
    anulado
from {{ source('erp', 'vta_cabecera') }}
