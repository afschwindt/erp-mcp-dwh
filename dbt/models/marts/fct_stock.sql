select
    s.articulo_id,
    a.descripcion,
    a.rubro,
    s.deposito,
    s.cantidad
from {{ ref('stg_stock') }} as s
inner join {{ ref('stg_articulos') }} as a using (articulo_id)
