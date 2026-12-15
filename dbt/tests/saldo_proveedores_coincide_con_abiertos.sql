with abiertos as (
    select proveedor_id, sum(pendiente) as pendiente
    from {{ ref('fct_comprobantes_abiertos_proveedores') }}
    group by proveedor_id
)

select e.proveedor_id, e.saldo, coalesce(a.pendiente, 0) as pendiente
from {{ ref('proveedor_estado_cuenta') }} as e
left join abiertos as a using (proveedor_id)
where e.saldo > 0
  and abs(e.saldo - coalesce(a.pendiente, 0)) > 0.01
