-- Un renglón por ítem facturado. Importes netos de IVA.
-- Las notas de crédito no tienen detalle: impactan en cuenta corriente y contabilidad.
with items as (
    select * from {{ ref('stg_ventas_items') }}
),

comprobantes as (
    select * from {{ ref('stg_ventas_comprobantes') }}
    where tipo = 'factura' and not anulado
)

select
    i.comprobante,
    i.renglon,
    c.fecha_emision                                                        as fecha,
    date_trunc('month', c.fecha_emision)::date                             as mes,
    c.cliente_id,
    c.vendedor_id,
    i.articulo_id,
    i.deposito,
    i.cantidad,
    round(i.cantidad * i.precio_unitario * (1 - i.bonificacion_pct / 100), 2) as importe_neto,
    round(i.cantidad * i.costo_unitario, 2)                                as costo,
    round(i.cantidad * i.precio_unitario * (1 - i.bonificacion_pct / 100)
          - i.cantidad * i.costo_unitario, 2)                              as margen
from items as i
inner join comprobantes as c using (comprobante)
