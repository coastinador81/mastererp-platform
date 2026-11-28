class InventoryReceiptsRepository:
    """Read and update purchase orders through Finance's controlled database contract.

    Status and version come from purchase_read (estado, estado_version), the single source shared
    with Finanzas since database migration 135.
    """

    def __init__(self, connection):
        self.connection = connection

    def list_orders(self, company_id, limit, after):
        row = self.connection.execute(
            "SELECT administracion.purchase_read(%s, 'orden_compra', NULL, %s, %s) AS value",
            (company_id, limit, after),
        ).fetchone()
        return row["value"] or []

    def get_order(self, company_id, order_id):
        row = self.connection.execute(
            "SELECT administracion.purchase_read(%s, 'orden_compra', %s, 1, NULL) AS value",
            (company_id, order_id),
        ).fetchone()
        return row["value"]

    def change_status(self, company_id, order_id, status, version):
        """Set the unified purchase-order status (any transition) with optimistic version check.

        Returns the purchase_read item; raises 40001 on a stale version and 42501 without
        administration.purchases.write or catalog.inventory.write.
        """
        self.connection.execute(
            "SELECT set_config('app.current_operation', %s, true)",
            ("operations.inventory.receipts.update",),
        )
        row = self.connection.execute(
            "SELECT administracion.purchase_order_status_change(%s, %s, %s, %s, 'inventario') AS value",
            (company_id, order_id, status, version),
        ).fetchone()
        return row["value"]
