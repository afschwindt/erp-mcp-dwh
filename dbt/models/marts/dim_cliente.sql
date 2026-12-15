select
    c.cliente_id,
    c.razon_social,
    c.cuit,
    c.localidad,
    c.provincia,
    c.condicion_iva,
    c.categoria,
    c.condicion_venta_id,
    cv.descripcion              as condicion_venta,
    cv.dias_plazo               as plazo_pago_dias,
    c.vendedor_id,
    v.nombre                    as vendedor,
    c.limite_credito,
    c.activo,
    c.fecha_alta,
    current_date - c.fecha_alta as antiguedad_dias
from {{ ref('stg_clientes') }} as c
left join {{ ref('stg_condiciones_venta') }} as cv using (condicion_venta_id)
left join {{ ref('stg_vendedores') }} as v using (vendedor_id)
