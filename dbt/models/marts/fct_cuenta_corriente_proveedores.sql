-- Cuenta corriente de proveedores. Importe positivo: lo que se les debe.
select * from {{ ref('stg_cc_proveedores') }}
