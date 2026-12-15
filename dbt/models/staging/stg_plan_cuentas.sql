select
    cod_cuenta      as cuenta,
    descripcion,
    case tipo
        when 'AC' then 'activo'
        when 'PA' then 'pasivo'
        when 'PN' then 'patrimonio neto'
        when 'IN' then 'ingreso'
        when 'EG' then 'egreso'
    end             as tipo,
    imputable,
    cuenta_padre
from {{ source('erp', 'cnt_plan_cuentas') }}
