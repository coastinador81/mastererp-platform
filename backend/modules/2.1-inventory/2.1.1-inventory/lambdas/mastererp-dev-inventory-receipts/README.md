# mastererp-dev-inventory-receipts

Adapter for purchase-order consultation and receipt-progress updates. It reads
purchase records through Finance's controlled `administracion.purchase_read`
function, including the unified status (`estado`, `estado_version`), and changes
it through `administracion.purchase_order_status_change(..., 'inventario')`
(mastererp-database migration 135, which supersedes
`inventory_receipts_api/migrations/001_receipt_order_status.sql`). Apply 135
before deploying this Lambda. Any status is accepted, including `completada`;
masculine legacy values are mapped. A stale version returns 409. Status changes
do not modify stock. Phase 1 also starts and persists a blind count through
`operaciones.recepcion_conteo_iniciar`, `operaciones.recepcion_conteo_leer`,
and `operaciones.recepcion_conteo_guardar` (database migration 141). The count
response contains product, SKU, invoice number, and operator-entered quantity;
it omits expected quantities and line costs. Starting a count moves the shared
purchase-order status from `transito` to `recepcion`. The private Finance invoice
closure endpoint finalizes a matching count. Database migration 165 then updates
Ecommerce catalog cost from the order and posts the received quantities to the
Inventory node in one transaction. An incomplete receipt posts neither cost nor
stock.
