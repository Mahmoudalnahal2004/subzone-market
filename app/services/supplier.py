from __future__ import annotations

from typing import Any

from ..providers.base import SupplierOrderResult, SupplierProvider


class SupplierService:
    """Stable business-facing supplier facade; provider details stay behind it."""

    def __init__(self, provider: SupplierProvider) -> None:
        self.provider = provider

    def get_products(self) -> list[dict[str, Any]]:
        return self.provider.get_products()

    def get_product(self, product_id: str) -> dict[str, Any]:
        return self.provider.get_product(product_id)

    def get_balance(self) -> dict[str, Any]:
        return self.provider.get_balance()

    def create_order(self, product_id: str, quantity: int, idempotency_key: str) -> SupplierOrderResult:
        return self.provider.create_order(product_id, quantity, idempotency_key)

    def get_order(self, order_id: str) -> SupplierOrderResult:
        return self.provider.get_order(order_id)

    def get_orders(self) -> list[dict[str, Any]]:
        return self.provider.get_orders()

