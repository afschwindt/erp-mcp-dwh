select
    cod_cta_tes   as cuenta_tesoreria_id,
    descripcion,
    case tipo when 'CAJA' then 'caja' when 'BANCO' then 'banco' else 'valores' end as tipo,
    cod_cuenta    as cuenta_contable
from {{ source('erp', 'tes_cuentas') }}
