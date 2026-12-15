-- Libro diario: una fila por línea de asiento, con la cuenta y el asiento.
select
    a.asiento_id,
    l.renglon,
    a.fecha,
    date_trunc('month', a.fecha)::date  as mes,
    a.origen,
    a.referencia,
    a.descripcion,
    l.cuenta,
    p.descripcion                       as cuenta_descripcion,
    p.tipo                              as cuenta_tipo,
    l.debe,
    l.haber
from {{ ref('stg_asiento_lineas') }} as l
inner join {{ ref('stg_asientos') }} as a using (asiento_id)
inner join {{ ref('stg_plan_cuentas') }} as p using (cuenta)
