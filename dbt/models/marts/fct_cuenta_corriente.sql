-- Cuenta corriente de clientes. Importe positivo: debe. Negativo: pagos y notas de crédito.
select * from {{ ref('stg_cc_clientes') }}
