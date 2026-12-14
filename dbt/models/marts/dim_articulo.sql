select
    articulo_id,
    descripcion,
    rubro,
    precio_lista,
    costo,
    case when precio_lista > 0
        then round((precio_lista - costo) / precio_lista, 4)
    end as margen_lista_pct,
    activo
from {{ ref('stg_articulos') }}
