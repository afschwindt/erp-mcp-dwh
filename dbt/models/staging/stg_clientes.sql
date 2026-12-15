select
    cod_cli                   as cliente_id,
    trim(razon_social)        as razon_social,
    cuit,
    domicilio,
    localidad,
    provincia,
    email,
    case cond_iva
        when 'RI' then 'Responsable inscripto'
        when 'MT' then 'Monotributo'
        when 'EX' then 'Exento'
        else 'Consumidor final'
    end                       as condicion_iva,
    cod_cond_vta              as condicion_venta_id,
    cod_vendedor              as vendedor_id,
    categoria,
    limite_credito,
    activo,
    fecha_alta,
    fecha_baja
from {{ source('erp', 'cli_maestro') }}
