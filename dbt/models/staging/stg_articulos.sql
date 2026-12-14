select
    cod_art             as articulo_id,
    trim(descripcion)   as descripcion,
    rubro,
    precio_lista,
    costo,
    activo
from {{ source('erp', 'art_maestro') }}
