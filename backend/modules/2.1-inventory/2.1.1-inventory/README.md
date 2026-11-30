# Inventario

Objetivo específico: Consultar y controlar existencias; reglas de movimientos pendientes de contrato.

Responsabilidad: Inventario, dentro de Inventario.
Estado: desplegado y validado en DEV. Incluye lectura, ajuste versionado,
reservas/finalización y paquete Lambda sobre funciones SQL controladas.
El checkout Storefront usa la misma propiedad de Inventario mediante la función
transaccional `ventas_digitales.checkout_crear`; no replica stock ni acepta nodo
o disponibilidad enviados por el navegador.


## Contrato y estado de esta capa

Código: 2.1.1. Nombre/ruta: `2.1.1-inventory`. Objetivo y alcance: los descritos arriba; esta carpeta no amplía las responsabilidades de su módulo padre. Propietario funcional: dominio Inventario; responsable nominal pendiente de asignación. Propietario de los datos: módulo que define sus entidades; no copiar datos de otros dominios.

Capa: backend. Dependencias: contexto autenticado, tenant y contratos del padre cuando correspondan; contratos adicionales pendientes de definición. Exclusiones: lógica y recursos de otros módulos; conectores técnicos fuera de Digital Sales. APIs/eventos/MCP: no declarar disponibles por existir esta carpeta; revisar implementación y contrato antes de consumir. Propuestas sin contrato confirmado permanecen pendientes.

Estado verificable: pruebas unitarias del adapter, ZIP determinista y pruebas
SQL de stock, reserva, consumo e insuficiencia.

## Recepciones de órdenes de compra

`mastererp-dev-inventory-receipts` consulta órdenes mediante la función
controlada `administracion.purchase_read`, propiedad de Finanzas. Inventario
comparte con Finanzas un único estado por orden (`borrador`, `enviada`, `recibida`,
`aprobada`, `transito`, `recepcion`, `completada`) en `administracion.estados_orden_compra`:
lo lee de `purchase_read` (`estado`, `estado_version`) y lo cambia con
`administracion.purchase_order_status_change(..., 'inventario')`, sin reglas de
transición, con versión optimista (409 `stale_version`) e historial con
`origen_modulo`. Requiere `administration.purchases.write` o `catalog.inventory.write`
y la migración 135 de `mastererp-database`, que debe aplicarse antes de desplegar la
Lambda. `inventory_receipts_api/migrations/001_receipt_order_status.sql` queda
reemplazada (135 migra su tabla a `*_legacy`). Guardar el estado no ajusta
existencias. La fase 1 del conteo ciego guarda el número de factura informado
por el operador y las cantidades contadas por línea. Solo expone producto,
SKU y cantidad capturada; cantidad esperada y costo permanecen fuera de la
respuesta de conteo. Requiere la migración 141 de `mastererp-database` y las
rutas protegidas declaradas para la misma Lambda en Infrastructure. La
comparación con la orden, consulta/carga de factura digital y aplicación a
existencias siguen pendientes.

Validaciones: estructura local mediante `scripts/validate_structure.py`, E2E
Storefront y consistencia Pedido–Reserva. Los escritores legacy del corte están
retirados reversiblemente; el retiro físico requiere autorización separada.
