from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Protocol


class ProviderError(RuntimeError):
    def __init__(self, message: str, *, status_code: int | None = None, code: str | None = None, supplier_message: str | None = None, raw: Any = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.supplier_message = supplier_message
        self.raw = raw


class ProviderNotConfigured(ProviderError):
    pass


class ProviderContractError(ProviderError):
    pass


@dataclass(frozen=True)
class PaymentCreateResult:
    transaction_id: str
    reference: str
    status: str
    amount: Decimal
    message: str
    raw: dict[str, Any]


@dataclass(frozen=True)
class PaymentStatusResult:
    transaction_id: str
    reference: str | None
    status: str
    amount: Decimal
    raw: dict[str, Any]


@dataclass(frozen=True)
class SupplierOrderResult:
    supplier_order_id: str | None
    status: str
    delivery_result: dict[str, Any] | None
    raw: dict[str, Any]


class PaymentProvider(Protocol):
    def create_payment(self, *, wallet_number: str, amount: Decimal, method: str, client: str, details: str, webhook_url: str) -> PaymentCreateResult: ...
    def confirm_payment(self, *, reference: str) -> PaymentStatusResult: ...
    def get_payment_status(self, *, transaction_id: str) -> PaymentStatusResult: ...


class SupplierProvider(Protocol):
    def get_products(self) -> list[dict[str, Any]]: ...
    def get_product(self, product_id: str) -> dict[str, Any]: ...
    def get_balance(self) -> dict[str, Any]: ...
    def create_order(self, product_id: str, quantity: int, idempotency_key: str) -> SupplierOrderResult: ...
    def get_order(self, order_id: str) -> SupplierOrderResult: ...
    def get_orders(self) -> list[dict[str, Any]]: ...
