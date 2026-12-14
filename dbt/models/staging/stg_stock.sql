select
    cod_art     as articulo_id,
    cod_dep     as deposito,
    cantidad
from {{ source('erp', 'stk_saldos') }}
