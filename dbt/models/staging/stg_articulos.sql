select
    cod_art             as articulo_id,
    trim(descripcion)   as descripcion,
    rubro,
    unidad,
    alicuota_iva,
    precio_lista,
    costo,
    cod_prov_habitual   as proveedor_habitual_id,
    stock_minimo,
    activo
from {{ source('erp', 'art_maestro') }}
