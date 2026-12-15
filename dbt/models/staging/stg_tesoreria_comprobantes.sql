select
    id_tes      as tesoreria_id,
    case tipo
        when 'RC' then 'recibo'
        when 'OP' then 'orden de pago'
        when 'DEP' then 'depósito'
        when 'TRA' then 'transferencia entre cuentas'
        when 'GAS' then 'gasto'
        when 'IMP' then 'impuesto'
    end         as tipo,
    nro_comp    as comprobante,
    fecha,
    cod_cli     as cliente_id,
    cod_prov    as proveedor_id,
    concepto,
    importe,
    anulado
from {{ source('erp', 'tes_comprobantes') }}
