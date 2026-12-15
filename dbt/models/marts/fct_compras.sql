-- Un renglón por ítem comprado. Importes netos de IVA.
select
    i.compra_id,
    i.renglon,
    c.proveedor_id,
    c.comprobante,
    c.fecha_emision                                 as fecha,
    date_trunc('month', c.fecha_emision)::date      as mes,
    i.articulo_id,
    i.deposito,
    i.cantidad,
    i.costo_unitario,
    round(i.cantidad * i.costo_unitario, 2)         as importe_neto
from {{ ref('stg_compras_items') }} as i
inner join {{ ref('stg_compras_comprobantes') }} as c using (compra_id)
where c.tipo = 'factura' and not c.anulado
