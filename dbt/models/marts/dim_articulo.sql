select
    a.articulo_id,
    a.descripcion,
    a.rubro,
    a.unidad,
    a.precio_lista,
    a.costo,
    case when a.precio_lista > 0
        then round((a.precio_lista - a.costo) / a.precio_lista, 4)
    end                 as margen_lista_pct,
    a.proveedor_habitual_id,
    p.razon_social      as proveedor_habitual,
    a.stock_minimo,
    a.activo
from {{ ref('stg_articulos') }} as a
left join {{ ref('stg_proveedores') }} as p on p.proveedor_id = a.proveedor_habitual_id
