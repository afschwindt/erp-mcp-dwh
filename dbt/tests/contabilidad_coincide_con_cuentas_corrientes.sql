-- El saldo de Deudores por ventas y de Proveedores en contabilidad tiene que
-- coincidir con la suma de las cuentas corrientes.
with contable as (
    select cuenta, saldo from {{ ref('balance_sumas_saldos') }}
    where cuenta in ('1.1.10', '2.1.01')
),

auxiliar as (
    select '1.1.10' as cuenta, sum(importe) as saldo from {{ ref('stg_cc_clientes') }}
    union all
    select '2.1.01', -sum(importe) from {{ ref('stg_cc_proveedores') }}
)

select c.cuenta, c.saldo as contable, a.saldo as auxiliar
from contable as c
inner join auxiliar as a using (cuenta)
where abs(c.saldo - a.saldo) > 0.01
