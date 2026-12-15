-- Balance de sumas y saldos a la fecha. Saldo = debe - haber
-- (positivo: saldo deudor; negativo: saldo acreedor).
select
    p.cuenta,
    p.descripcion,
    p.tipo,
    coalesce(sum(d.debe), 0)                        as debe,
    coalesce(sum(d.haber), 0)                       as haber,
    coalesce(sum(d.debe), 0) - coalesce(sum(d.haber), 0) as saldo
from {{ ref('stg_plan_cuentas') }} as p
left join {{ ref('fct_libro_diario') }} as d using (cuenta)
where p.imputable
group by p.cuenta, p.descripcion, p.tipo
