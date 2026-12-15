select
    id_asiento  as asiento_id,
    renglon,
    cod_cuenta  as cuenta,
    debe,
    haber
from {{ source('erp', 'cnt_asiento_lineas') }}
