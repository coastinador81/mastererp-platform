# mastererp-dev-inventory-receipts

Adapter for purchase-order consultation and receipt-progress updates. It reads
purchase records through Finance's controlled `administracion.purchase_read`
function, including the unified status (`estado`, `estado_version`), and changes
it through `administracion.purchase_order_status_change(..., 'inventario')`
(mastererp-database migration 135, which supersedes
`inventory_receipts_api/migrations/001_receipt_order_status.sql`). Apply 135
before deploying this Lambda. Any status is accepted, including `completada`;
masculine legacy values are mapped. A stale version returns 409. Status changes
do not register received quantities or modify stock.
