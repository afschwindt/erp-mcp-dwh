-- Lo que se le debe a cada proveedor, cuánto está vencido y hace cuánto.
with saldos as (
    select proveedor_id, sum(importe) as saldo, max(fecha) filter (where tipo = 'orden de pago') as ultimo_pago
    from {{ ref('fct_cuenta_corriente_proveedores') }}
    group by proveedor_id
),

abiertos as (
    select
        proveedor_id,
        count(*)                                                as facturas_pendientes,
        sum(pendiente) filter (where dias_vencido > 0)          as deuda_vencida,
        min(fecha_vto) filter (where dias_vencido = 0)          as proximo_vencimiento,
        round(sum(pendiente * dias_desde_emision) / nullif(sum(pendiente), 0), 1)
                                                                as dias_promedio_deuda
    from {{ ref('fct_comprobantes_abiertos_proveedores') }}
    group by proveedor_id
)

select
    p.proveedor_id,
    p.razon_social,
    p.rubro,
    p.plazo_pago_dias,
    coalesce(s.saldo, 0)                as saldo,
    coalesce(a.facturas_pendientes, 0)  as facturas_pendientes,
    coalesce(a.deuda_vencida, 0)        as deuda_vencida,
    a.proximo_vencimiento,
    a.dias_promedio_deuda,
    s.ultimo_pago,
    current_date                        as fecha_calculo
from {{ ref('dim_proveedor') }} as p
left join saldos as s using (proveedor_id)
left join abiertos as a using (proveedor_id)
