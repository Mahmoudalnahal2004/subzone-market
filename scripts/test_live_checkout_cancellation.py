#!/usr/bin/env python3
"""scripts/test_live_checkout_cancellation.py

Demonstrates and verifies the full Quantity + Payment Cancellation lifecycle:
1. Quantity selection: 3 units of Gemini Pro 18 Months (200.00 * 3 = 600.00 EGP)
2. CheckoutSession creation with quantity 3
3. Order & Payment creation with historical snapshot
4. Interactive Payment Request cancellation
5. Verification that order is CANCELLED and never fulfills
6. Subsequent order starts cleanly at quantity 1
"""

from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from app.config import get_settings
from app.db import SessionLocal
from app.models import CheckoutSession, Order, Payment, Product, User
from app.services.catalog import resolve_final_price
from app.services.orders import OrderService
from app.services.payments import PaymentService
from app.state_machine import OrderStatus


def run_smoke_test():
    settings = get_settings()
    db = SessionLocal()
    try:
        print("=" * 70)
        print("QUANTITY & PAYMENT CANCELLATION LIVE LIFECYCLE SMOKE TEST")
        print("=" * 70)

        # Find or use Gemini Pro
        prod = db.query(Product).filter(Product.name.ilike("%Gemini%")).first()
        if not prod:
            prod = db.query(Product).filter(Product.is_active.is_(True)).first()
        assert prod is not None, "Product must exist"

        test_user_id = 999000111
        order_svc = OrderService(db, settings)
        order_svc.upsert_user(test_user_id, "smoketest", "Smoke", "Test", "en")

        unit_price = resolve_final_price(prod)
        print(f"Product:    {prod.name}")
        print(f"Unit Price: {unit_price} {prod.currency}")

        # Step 1: Start Checkout with Quantity = 3
        qty = 3
        total_price = unit_price * qty
        print(f"\n--- STEP 1: Starting Checkout (Quantity = {qty}) ---")
        session = order_svc.start_checkout(test_user_id, prod.id, quantity=qty)
        print(f"CheckoutSession created: id={session.id}, quantity={session.quantity}, state={session.state}")
        assert session.quantity == 3
        assert session.state == "ACTIVE"

        # Step 2: Set Wallet Payment Details & Create Order
        print("\n--- STEP 2: Setting Wallet Details & Creating Order ---")
        order_svc.set_checkout_payment_details(session.id, "vf_cash")
        order = order_svc.create_order_from_checkout(session.id, "01003019281")
        print(f"Order created: {order.internal_order_id}")
        print(f"  Quantity:    {order.quantity}")
        print(f"  Unit Price:  {order.customer_price} {order.currency}")
        print(f"  Total:       {order.customer_amount} {order.currency}")
        print(f"  Status:      {order.status}")
        print(f"  Payment ID:  {order.payment.id}, amount={order.payment.amount}")
        assert order.quantity == 3
        assert order.customer_amount == total_price
        assert order.payment.amount == total_price

        # Step 3: Cancel Payment Request
        print("\n--- STEP 3: Cancelling Payment Request ---")
        order, msg = order_svc.cancel_payment_request(order.id, test_user_id)
        db.refresh(order)
        db.refresh(session)
        print(f"Cancellation message: {msg}")
        print(f"Order Status:         {order.status}")
        print(f"Payment Status:       {order.payment.status}")
        print(f"Session State:        {session.state}")
        assert order.status == OrderStatus.CANCELLED.value
        assert order.payment.status == "CANCELLED"
        assert session.state == "CANCELLED"

        # Step 4: Late Webhook arrival test
        print("\n--- STEP 4: Simulating Late Gateway Webhook for Cancelled Order ---")
        tx_id = f"TX_SMOKE_{order.id}"
        order.payment.gateway_transaction_id = tx_id
        order.payment.gateway_reference = f"REF_SMOKE_{order.id}"
        db.commit()
        from unittest.mock import MagicMock
        mock_fulfillment = MagicMock()
        pay_svc = PaymentService(db, MagicMock(), settings, fulfillment=mock_fulfillment)
        webhook_payload = {
            "event": "transaction.updated",
            "transaction": {
                "id": tx_id,
                "reference": f"REF_SMOKE_{order.id}",
                "status": "completed",
                "amount": float(total_price),
            }
        }
        res = pay_svc.process_webhook(webhook_payload, b"{}")
        print(f"Webhook response: {res}")
        assert res["ok"] is True
        assert res["ignored"] is True
        assert res["reason"] == "order_cancelled"
        mock_fulfillment.fulfill_order.assert_not_called()
        print("✅ Verified: Zero fulfillment triggered for cancelled order.")

        # Step 5: Start a new order and verify it starts cleanly
        print("\n--- STEP 5: Starting Fresh Checkout (Quantity = 1) ---")
        session2 = order_svc.start_checkout(test_user_id, prod.id, quantity=1)
        print(f"New CheckoutSession created: id={session2.id}, quantity={session2.quantity}, state={session2.state}")
        assert session2.quantity == 1
        assert session2.state == "ACTIVE"

        print("\n=" * 70)
        print("ALL SMOKE TEST ASSERTIONS PASSED SUCCESSFULLY!")
        print("=" * 70)
    finally:
        db.close()


if __name__ == "__main__":
    run_smoke_test()
