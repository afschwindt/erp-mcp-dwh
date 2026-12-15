-- Un renglón por valor de tesorería, con su comprobante, medio y cuenta.
-- signo: +1 entra a la cuenta de tesorería, -1 sale.
select
    c.tesoreria_id,
    v.renglon,
    c.fecha,
    date_trunc('month', c.fecha)::date  as mes,
    c.tipo,
    c.comprobante,
    c.cliente_id,
    c.proveedor_id,
    c.concepto,
    v.medio_pago_id,
    m.descripcion                       as medio_pago,
    v.cuenta_tesoreria_id,
    t.descripcion                       as cuenta_tesoreria,
    case when c.tipo in ('orden de pago', 'gasto', 'impuesto') then -1 else 1 end as signo,
    v.importe,
    v.nro_valor,
    v.fecha_acreditacion
from {{ ref('stg_tesoreria_valores') }} as v
inner join {{ ref('stg_tesoreria_comprobantes') }} as c using (tesoreria_id)
inner join {{ ref('stg_medios_pago') }} as m using (medio_pago_id)
inner join {{ ref('stg_cuentas_tesoreria') }} as t using (cuenta_tesoreria_id)
where not c.anulado
