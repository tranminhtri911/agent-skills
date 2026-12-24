"""Order use cases."""
from app.orders.repository import OrderRepository


def order_page(connection, status=None, page=1, page_size=50):
    repository = OrderRepository(connection)
    return repository.list_orders(status=status, limit=page_size, offset=(page - 1) * page_size)
