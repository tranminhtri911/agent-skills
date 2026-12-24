"""Order queries."""


class OrderRepository:
    def __init__(self, connection):
        self.connection = connection

    def list_orders(self, status=None, limit=50, offset=0):
        """Newest orders first, optionally of one status."""
        query = "SELECT id, customer_id, status, total_yen, created_at FROM orders"
        parameters = []
        if status:
            query += " WHERE status = ?"
            parameters.append(status)
        query += " ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?"
        return self.connection.execute(query, [*parameters, limit, offset]).fetchall()

    def archive(self, order_id, archived_at):
        self.connection.execute("UPDATE orders SET archived_at = ? WHERE id = ?", (archived_at, order_id))
