select
    cliente_id,
    razon_social,
    provincia,
    condicion_iva,
    limite_credito,
    plazo_pago_dias,
    activo,
    fecha_alta,
    current_date - fecha_alta as antiguedad_dias
from {{ ref('stg_clientes') }}
