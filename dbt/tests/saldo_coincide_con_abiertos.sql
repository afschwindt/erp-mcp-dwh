-- Para cada cliente con saldo deudor, la suma de lo pendiente por factura
-- tiene que ser igual al saldo de la cuenta corriente.
with abiertos as (
    select cliente_id, sum(pendiente) as pendiente
    from {{ ref('fct_comprobantes_abiertos') }}
    group by cliente_id
)

select e.cliente_id, e.saldo, coalesce(a.pendiente, 0) as pendiente
from {{ ref('cliente_estado_credito') }} as e
left join abiertos as a using (cliente_id)
where e.saldo > 0
  and abs(e.saldo - coalesce(a.pendiente, 0)) > 0.01
