select
    cod_cli                   as cliente_id,
    trim(razon_social)        as razon_social,
    provincia,
    case cond_iva
        when 'RI' then 'Responsable inscripto'
        when 'MT' then 'Monotributo'
        when 'EX' then 'Exento'
        else 'Consumidor final'
    end                       as condicion_iva,
    limite_credito,
    cond_pago_dias            as plazo_pago_dias,
    activo,
    fecha_alta
from {{ source('erp', 'cli_maestro') }}
