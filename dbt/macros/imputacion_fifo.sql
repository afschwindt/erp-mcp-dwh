{#
  Saldo pendiente por factura en una cuenta corriente. Los pagos y notas de
  crédito se imputan a las facturas más antiguas primero (FIFO por vencimiento),
  que es como se cancela en la práctica cuando el recibo no indica qué paga.
  Espera una relación con: <entidad>, comprobante, fecha, fecha_vto, importe
  (positivo = deuda, negativo = cancelación).
#}
{% macro imputacion_fifo(movimientos, entidad) %}
with creditos as (
    select {{ entidad }}, -sum(importe) as total_creditos
    from {{ movimientos }}
    where importe < 0
    group by {{ entidad }}
),

debitos as (
    select
        {{ entidad }},
        comprobante,
        fecha,
        fecha_vto,
        importe,
        sum(importe) over (
            partition by {{ entidad }}
            order by fecha_vto, fecha, comprobante
            rows between unbounded preceding and current row
        ) - importe as acumulado_previo
    from {{ movimientos }}
    where importe > 0
),

imputado as (
    select
        d.*,
        least(d.importe, greatest(coalesce(c.total_creditos, 0) - d.acumulado_previo, 0)) as cancelado
    from debitos as d
    left join creditos as c using ({{ entidad }})
)

select
    {{ entidad }},
    comprobante,
    fecha                                   as fecha_emision,
    fecha_vto,
    importe,
    importe - cancelado                     as pendiente,
    current_date - fecha                    as dias_desde_emision,
    greatest(current_date - fecha_vto, 0)   as dias_vencido,
    current_date                            as fecha_calculo
from imputado
where importe - cancelado > 0
{% endmacro %}
