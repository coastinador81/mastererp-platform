# mastererp-dev-inventory-receipts

Adapter for purchase-order consultation and receipt-progress updates. It reads
purchase records through Finance's controlled `administracion.purchase_read`
function and stores the Inventory receipt state through the functions defined
in `inventory_receipts_api/migrations/001_receipt_order_status.sql`. Apply that
migration before deploying the Lambda update. Receipt status changes do not
register received quantities or modify stock.
