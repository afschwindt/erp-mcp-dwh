-- Foto de crédito por cliente. Es la tabla que consulta el agente de crédito.
with saldos as (
    select cliente_id, sum(importe) as saldo, max(fecha) filter (where tipo = 'recibo') as ultimo_pago
    from {{ ref('fct_cuenta_corriente') }}
    group by cliente_id
),

abiertos as (
    select
        cliente_id,
        count(*)                                                as comprobantes_abiertos,
        sum(pendiente) filter (where dias_vencido > 0)          as deuda_vencida,
        sum(pendiente) filter (where dias_vencido > 30)         as deuda_vencida_30,
        sum(pendiente) filter (where dias_vencido > 60)         as deuda_vencida_60,
        sum(pendiente) filter (where dias_vencido > 90)         as deuda_vencida_90,
        max(dias_vencido)                                       as max_dias_vencido,
        round(sum(pendiente * dias_desde_emision) / nullif(sum(pendiente), 0), 1)
                                                                as dias_promedio_deuda,
        round(sum(pendiente * dias_vencido) / nullif(sum(pendiente), 0), 1)
                                                                as dias_promedio_vencido
    from {{ ref('fct_comprobantes_abiertos') }}
    group by cliente_id
),

compras as (
    select cliente_id, sum(importe_neto) as compras_12m
    from {{ ref('fct_ventas') }}
    where fecha > current_date - 365
    group by cliente_id
)

select
    c.cliente_id,
    c.razon_social,
    c.activo,
    c.antiguedad_dias,
    c.plazo_pago_dias,
    c.limite_credito,
    coalesce(s.saldo, 0)                                     as saldo,
    c.limite_credito - coalesce(s.saldo, 0)                  as disponible,
    case when c.limite_credito > 0
        then round(coalesce(s.saldo, 0) / c.limite_credito, 4)
    end                                                      as uso_limite,
    coalesce(a.comprobantes_abiertos, 0)                     as comprobantes_abiertos,
    coalesce(a.deuda_vencida, 0)                             as deuda_vencida,
    coalesce(a.deuda_vencida_30, 0)                          as deuda_vencida_30,
    coalesce(a.deuda_vencida_60, 0)                          as deuda_vencida_60,
    coalesce(a.deuda_vencida_90, 0)                          as deuda_vencida_90,
    coalesce(a.max_dias_vencido, 0)                          as max_dias_vencido,
    a.dias_promedio_deuda,
    a.dias_promedio_vencido,
    s.ultimo_pago,
    coalesce(v.compras_12m, 0)                               as compras_12m,
    current_date                                             as fecha_calculo
from {{ ref('dim_cliente') }} as c
left join saldos as s using (cliente_id)
left join abiertos as a using (cliente_id)
left join compras as v using (cliente_id)
