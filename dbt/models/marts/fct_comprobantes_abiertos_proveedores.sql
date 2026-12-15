-- Facturas de proveedores pendientes de pago (imputación FIFO de pagos).
{{ imputacion_fifo(ref('stg_cc_proveedores'), 'proveedor_id') }}
