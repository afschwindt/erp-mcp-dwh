-- Facturas de clientes con saldo pendiente (imputación FIFO de pagos).
{{ imputacion_fifo(ref('stg_cc_clientes'), 'cliente_id') }}
