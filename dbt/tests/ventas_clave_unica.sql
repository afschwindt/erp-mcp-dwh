select comprobante, renglon
from {{ ref('fct_ventas') }}
group by comprobante, renglon
having count(*) > 1
