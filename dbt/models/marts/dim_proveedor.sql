select
    p.proveedor_id,
    p.razon_social,
    p.cuit,
    p.provincia,
    p.rubro,
    p.condicion_compra_id,
    cc.descripcion  as condicion_compra,
    cc.dias_plazo   as plazo_pago_dias,
    p.activo,
    p.fecha_alta
from {{ ref('stg_proveedores') }} as p
left join {{ ref('stg_condiciones_compra') }} as cc using (condicion_compra_id)
