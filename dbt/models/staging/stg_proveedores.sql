select
    cod_prov            as proveedor_id,
    trim(razon_social)  as razon_social,
    cuit,
    provincia,
    rubro,
    cod_cond_cpa        as condicion_compra_id,
    email,
    activo,
    fecha_alta
from {{ source('erp', 'prv_maestro') }}
