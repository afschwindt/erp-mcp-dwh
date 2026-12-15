select
    id_cpa          as compra_id,
    cod_prov        as proveedor_id,
    case tipo_comp when 'FC' then 'factura' when 'NC' then 'nota de crédito' end as tipo,
    nro_comp        as comprobante,
    cod_cond_cpa    as condicion_compra_id,
    fecha_emision,
    fecha_vto,
    neto,
    iva,
    total,
    anulado
from {{ source('erp', 'cpa_cabecera') }}
