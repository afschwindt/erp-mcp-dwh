-- Todo asiento tiene que balancear: suma del debe igual a suma del haber.
select asiento_id, sum(debe) as debe, sum(haber) as haber
from {{ ref('stg_asiento_lineas') }}
group by asiento_id
having sum(debe) <> sum(haber)
