from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy import select

from app.models import Category, PaymentEvent, Product, User
from app.providers.base import PaymentCreateResult, PaymentStatusResult, SupplierOrderResult
from app.services.fulfillment import FulfillmentService
from app.services.orders import OrderService
from app.services.payments import PaymentService, PaymentWebhookError


class FakePaymentProvider:
    def __init__(self):
        self.status_calls = 0

    def create_payment(self, **kwargs):
        return PaymentCreateResult("tx-1", "SH-1", "pending", kwargs["amount"], "approve", {"data": {"id": 1}})

    def get_payment_status(self, *, transaction_id):
        self.status_calls += 1
        return PaymentStatusResult(transaction_id, "SH-1", "completed", Decimal("20.00"), {"status": True})

    def confirm_payment(self, **kwargs):
        raise AssertionError("not used")


class FakeSupplier:
    def __init__(self):
        self.create_calls = 0

    def create_order(self, product_id, quantity, idempotency_key):
        self.create_calls += 1
        return SupplierOrderResult("supplier-1", "completed", {"code": "DELIVERED"}, {"id": "supplier-1", "status": "completed"})

    def get_order(self, order_id):
        return SupplierOrderResult(order_id, "completed", {"code": "DELIVERED"}, {"id": order_id, "status": "completed"})


def seed_checkout(db, settings):
    user = User(telegram_user_id=123, first_name="Test", registered_at=__import__("datetime").datetime.now(__import__("datetime").UTC), last_activity_at=__import__("datetime").datetime.now(__import__("datetime").UTC))
    category = Category(slug="apps", name="Apps")
    product = Product(supplier_product_id="p-1", name="Test Product", category=category, supplier_cost=Decimal("5"), customer_price=Decimal("20"), currency="EGP", availability=True, is_active=True)
    db.add_all([user, category, product])
    db.commit()
    orders = OrderService(db, settings)
    session = orders.start_checkout(user.telegram_user_id, product.id)
    orders.set_checkout_payment_details(session.id, "vf_cash")
    order = orders.create_order_from_checkout(session.id, "01012345678")
    order, payment, _ = orders.create_payment_request(order.id, "01012345678", FakePaymentProvider())
    return order, payment


def test_successful_webhook_fulfills_once(db, settings):
    order, payment = seed_checkout(db, settings)
    payment_provider = FakePaymentProvider()
    supplier = FakeSupplier()
    fulfillment = FulfillmentService(db, supplier, settings)
    service = PaymentService(db, payment_provider, settings, fulfillment)
    payload = {"event": "transaction.updated", "transaction": {"id": "tx-1", "reference": "SH-1", "status": "completed", "amount": "20.00"}}
    result = service.process_webhook(payload, b"payload", {})
    assert result["ok"] is True
    db.refresh(order)
    assert order.status == "FULFILLED"
    assert supplier.create_calls == 1
    duplicate = service.process_webhook(payload, b"payload", {})
    assert duplicate["duplicate"] is True
    assert payment_provider.status_calls == 1
    assert db.scalar(select(PaymentEvent).where(PaymentEvent.event_id == "tx-1:completed")).processed_at is not None


def test_wrong_amount_is_rejected(db, settings):
    order, payment = seed_checkout(db, settings)
    service = PaymentService(db, FakePaymentProvider(), settings, FulfillmentService(db, FakeSupplier(), settings))
    payload = {"event": "transaction.updated", "transaction": {"id": "tx-1", "reference": "SH-1", "status": "completed", "amount": "21.00"}}
    with pytest.raises(PaymentWebhookError, match="amount"):
        service.process_webhook(payload, b"different", {})


def test_duplicate_fulfillment_does_not_create_supplier_order_twice(db, settings):
    order, payment = seed_checkout(db, settings)
    payment.status = "COMPLETED"
    order.status = "FULFILLMENT_PENDING"
    order.payment_confirmed_at = __import__("datetime").datetime.now(__import__("datetime").UTC)
    db.commit()
    supplier = FakeSupplier()
    service = FulfillmentService(db, supplier, settings)
    service.fulfill_order(order.id)
    service.fulfill_order(order.id)
    assert supplier.create_calls == 1
    db.refresh(order)
    assert order.status == "FULFILLED"


def test_repeated_checkout_submission_reuses_same_order(db, settings):
    order, _ = seed_checkout(db, settings)
    # The checkout session is consumed and its unique order link makes a second
    # rapid Buy submission return the original financial transaction.
    from app.models import CheckoutSession

    session = db.get(CheckoutSession, order.checkout_session_id)
    assert session is not None
    second = OrderService(db, settings).create_order_from_checkout(session.id, "01012345678")
    assert second.id == order.id
