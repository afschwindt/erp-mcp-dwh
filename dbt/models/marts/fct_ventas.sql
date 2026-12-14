-- Un renglón por ítem facturado. Importes netos de IVA.
-- Las notas de crédito del ERP no tienen detalle: impactan solo en cuenta corriente.
with items as (
    select * from {{ ref('stg_comprobante_items') }}
),

comprobantes as (
    select * from {{ ref('stg_comprobantes') }}
    where tipo = 'factura' and not anulado
)

select
    i.comprobante,
    i.renglon,
    c.fecha_emision                                                        as fecha,
    date_trunc('month', c.fecha_emision)::date                             as mes,
    c.cliente_id,
    i.articulo_id,
    i.cantidad,
    round(i.cantidad * i.precio_unitario * (1 - i.bonificacion_pct / 100), 2) as importe_neto,
    round(i.cantidad * i.costo_unitario, 2)                                as costo,
    round(i.cantidad * i.precio_unitario * (1 - i.bonificacion_pct / 100)
          - i.cantidad * i.costo_unitario, 2)                              as margen
from items as i
inner join comprobantes as c using (comprobante)
