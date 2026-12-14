-- Saldo pendiente por factura. Los pagos y notas de crédito se imputan a las
-- facturas más antiguas primero (FIFO por vencimiento), que es como se cobra
-- en la práctica cuando el recibo no indica qué cancela.
with movimientos as (
    select * from {{ ref('stg_cc_movimientos') }}
),

creditos as (
    select cliente_id, -sum(importe) as total_creditos
    from movimientos
    where importe < 0
    group by cliente_id
),

debitos as (
    select
        cliente_id,
        comprobante,
        fecha,
        fecha_vto,
        importe,
        sum(importe) over (
            partition by cliente_id
            order by fecha_vto, fecha, comprobante
            rows between unbounded preceding and current row
        ) - importe as acumulado_previo
    from movimientos
    where importe > 0
),

imputado as (
    select
        d.*,
        least(d.importe, greatest(coalesce(c.total_creditos, 0) - d.acumulado_previo, 0)) as cancelado
    from debitos as d
    left join creditos as c using (cliente_id)
)

select
    cliente_id,
    comprobante,
    fecha                                   as fecha_emision,
    fecha_vto,
    importe,
    importe - cancelado                     as pendiente,
    greatest(current_date - fecha_vto, 0)   as dias_vencido,
    current_date                            as fecha_calculo
from imputado
where importe - cancelado > 0
