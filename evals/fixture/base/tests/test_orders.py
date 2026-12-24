import unittest

from app.db import connect, migrate
from app.orders.service import order_page


class OrderPageTest(unittest.TestCase):
    def setUp(self):
        self.connection = connect()
        migrate(self.connection)
        self.connection.executemany(
            "INSERT INTO orders (id, customer_id, status, total_yen, created_at) VALUES (?, 1, ?, 1000, ?)",
            [(1, "paid", "2026-01-01"), (2, "pending", "2026-01-02"), (3, "paid", "2026-01-03")])

    def test_newest_first(self):
        self.assertEqual([row["id"] for row in order_page(self.connection)], [3, 2, 1])

    def test_status_filter(self):
        self.assertEqual([row["id"] for row in order_page(self.connection, status="paid")], [3, 1])
