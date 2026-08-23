"""
Comprehensive tests for Real-Time Supplier Capacity & Availability.

Tests:
1. Capacity formula (Examples A through G and edge cases).
2. Quantity selector bounds (min(max_product_quantity, available_quantity)).
3. Category catalog rendering (green available indicator vs red out-of-stock indicator).
4. Product view out-of-stock card without checkout button.
5. Authoritative checkout pre-flight enforcement on capacity drift/race conditions.
6. Zero orders / zero payment requests for unpurchasable products.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any
from unittest.mock import MagicMock

import pytest
from sqlalchemy import select

from app.models import Category, CheckoutSession, Order, Payment, Product, User
from app.providers.base import SupplierOrderResult
from app.services.capacity import (
    ProductCapacity,
    SupplierCapacityService,
    calculate_product_capacity,
)
from app.services.orders import CheckoutError, OrderService
from app.telegram import TelegramBot


# ---------------------------------------------------------------------------
# 1. Capacity Formula Unit Tests (Examples A - G)
# ---------------------------------------------------------------------------


def test_capacity_formula_example_a():
    """Balance = 10, Cost = 2, Stock = 10 -> Available = 5."""
    avail = calculate_product_capacity(
        balance_usdt=Decimal("10.00"),
        supplier_cost_usdt=Decimal("2.00"),
        supplier_stock=10,
        supplier_available=True,
    )
    assert avail == 5


def test_capacity_formula_example_b():
    """Balance = 10, Cost = 2, Stock = 3 -> Available = 3."""
    avail = calculate_product_capacity(
        balance_usdt=Decimal("10.00"),
        supplier_cost_usdt=Decimal("2.00"),
        supplier_stock=3,
        supplier_available=True,
    )
    assert avail == 3


def test_capacity_formula_example_c():
    """Balance = 3, Cost = 2, Stock = 10 -> Available = 1."""
    avail = calculate_product_capacity(
        balance_usdt=Decimal("3.00"),
        supplier_cost_usdt=Decimal("2.00"),
        supplier_stock=10,
        supplier_available=True,
    )
    assert avail == 1


def test_capacity_formula_example_d():
    """Balance = 0, Cost = 2, Stock = 10 -> Available = 0."""
    avail = calculate_product_capacity(
        balance_usdt=Decimal("0.00"),
        supplier_cost_usdt=Decimal("2.00"),
        supplier_stock=10,
        supplier_available=True,
    )
    assert avail == 0


def test_capacity_formula_example_e():
    """Balance = 10, Cost = 2, Stock = 0 -> Available = 0."""
    avail = calculate_product_capacity(
        balance_usdt=Decimal("10.00"),
        supplier_cost_usdt=Decimal("2.00"),
        supplier_stock=0,
        supplier_available=True,
    )
    assert avail == 0


def test_capacity_formula_example_f():
    """Balance = 10, Cost = 2, available = False, Stock = 10 -> Available = 0."""
    avail = calculate_product_capacity(
        balance_usdt=Decimal("10.00"),
        supplier_cost_usdt=Decimal("2.00"),
        supplier_stock=10,
        supplier_available=False,
    )
    assert avail == 0


def test_capacity_formula_example_g():
    """Balance = 5.50, Cost = 2.00, Stock = 10 -> Available = 2."""
    avail = calculate_product_capacity(
        balance_usdt=Decimal("5.50"),
        supplier_cost_usdt=Decimal("2.00"),
        supplier_stock=10,
        supplier_available=True,
    )
    assert avail == 2


def test_capacity_formula_edge_cases():
    """Missing or invalid values fail closed to 0."""
    assert calculate_product_capacity(None, Decimal("2.00"), 10, True) == 0
    assert calculate_product_capacity(Decimal("10.00"), None, 10, True) == 0
    assert calculate_product_capacity(Decimal("10.00"), Decimal("0.00"), 10, True) == 0
    assert calculate_product_capacity(Decimal("10.00"), Decimal("-2.00"), 10, True) == 0
    assert calculate_product_capacity(Decimal("10.00"), Decimal("2.00"), None, True) == 0
    assert calculate_product_capacity(Decimal("10.00"), Decimal("2.00"), -5, True) == 0


# ---------------------------------------------------------------------------
# 2. SupplierCapacityService Snapshot & Product Capacity
# ---------------------------------------------------------------------------


class MockCapacitySupplier:
    def __init__(self, balance_usdt: Decimal, products: list[dict[str, Any]]):
        self.balance_usdt = balance_usdt
        self.products = products
        self.balance_call_count = 0
        self.products_call_count = 0

    def get_balance(self) -> dict[str, Any]:
        self.balance_call_count += 1
        return {"balance": self.balance_usdt, "currency": "USDT", "balance_usdt": float(self.balance_usdt)}

    def get_products(self) -> list[dict[str, Any]]:
        self.products_call_count += 1
        return self.products

    def get_product(self, product_id: str) -> dict[str, Any]:
        for p in self.products:
            if str(p.get("id")) == str(product_id) or str(p.get("supplier_product_id")) == str(product_id):
                return p
        return {}

    def create_order(self, product_id: str, quantity: int, idempotency_key: str) -> SupplierOrderResult:
        return SupplierOrderResult(supplier_order_id="ORD-1", status="COMPLETED", delivery_result={}, raw={})

    def get_order(self, order_id: str) -> SupplierOrderResult:
        return SupplierOrderResult(supplier_order_id=order_id, status="COMPLETED", delivery_result={}, raw={})

    def get_orders(self) -> list[dict[str, Any]]:
        return []


def _seed_capacity_catalog(db, settings) -> tuple[Category, list[Product], User]:
    cat = Category(slug="capacity-cat", name="AI Tools", is_active=True)
    db.add(cat)
    db.flush()

    p1 = Product(
        supplier_product_id="P_GEMINI",
        name="Gemini Pro",
        category_id=cat.id,
        supplier_cost=Decimal("100.00"),
        customer_price=Decimal("200.00"),
        currency="EGP",
        availability=True,
        store_visible=True,
        is_active=True,
        product_metadata={"supplier_currency": "USDT", "supplier_source_cost": "2.00"},
    )
    p2 = Product(
        supplier_product_id="P_CLAUDE",
        name="Claude Pro",
        category_id=cat.id,
        supplier_cost=Decimal("150.00"),
        customer_price=Decimal("300.00"),
        currency="EGP",
        availability=True,
        store_visible=True,
        is_active=True,
        product_metadata={"supplier_currency": "USDT", "supplier_source_cost": "3.00"},
    )
    p3 = Product(
        supplier_product_id="P_NOTION",
        name="Notion Plus",
        category_id=cat.id,
        supplier_cost=Decimal("40.00"),
        customer_price=Decimal("80.00"),
        currency="EGP",
        availability=True,
        store_visible=True,
        is_active=True,
        product_metadata={"supplier_currency": "USDT", "supplier_source_cost": "0.80"},
    )
    db.add_all([p1, p2, p3])
    db.flush()

    user = User(
        telegram_user_id=888999111,
        username="capacity_tester",
        first_name="Tester",
        language_code="en",
    )
    db.add(user)
    db.commit()
    return cat, [p1, p2, p3], user


def test_capacity_service_batch_snapshot(db, settings):
    """Test that get_category_capacities executes a single snapshot and correctly computes each product."""
    settings.insightx_api_key = "isk_test"
    cat, prods, user = _seed_capacity_catalog(db, settings)

    # Balance: 4.20 USDT
    # Gemini (cost 2.00, stock 10) -> floor(4.20 / 2.00) = 2 -> avail = 2
    # Claude (cost 3.00, stock 0)  -> stock 0 -> avail = 0
    # Notion (cost 0.80, stock 10) -> floor(4.20 / 0.80) = 5 -> avail = 5
    supplier = MockCapacitySupplier(
        balance_usdt=Decimal("4.20"),
        products=[
            {"id": "P_GEMINI", "stock": 10, "available": True, "price_usdt": 2.00},
            {"id": "P_CLAUDE", "stock": 0, "available": True, "price_usdt": 3.00},
            {"id": "P_NOTION", "stock": 10, "available": True, "price_usdt": 0.80},
        ],
    )
    service = SupplierCapacityService(db, settings, supplier_provider=supplier)
    capacities = service.get_category_capacities(prods)

    # Verify single API fetch
    assert supplier.balance_call_count == 1
    assert supplier.products_call_count == 1

    # Verify capacities
    gemini_cap = capacities[prods[0].id]
    assert gemini_cap.available_quantity == 2
    assert gemini_cap.is_purchasable is True

    claude_cap = capacities[prods[1].id]
    assert claude_cap.available_quantity == 0
    assert claude_cap.is_purchasable is False

    notion_cap = capacities[prods[2].id]
    assert notion_cap.available_quantity == 5
    assert notion_cap.is_purchasable is True


# ---------------------------------------------------------------------------
# 3. Telegram UI Category & Product View Tests
# ---------------------------------------------------------------------------


def test_telegram_category_renders_capacity_and_out_of_stock(db, settings):
    """Category view shows available quantity for in-stock and ❌ OUT OF STOCK for zero capacity."""
    settings.payment_gateway_fee_percent = 3.0
    settings.insightx_api_key = "isk_test"
    cat, prods, user = _seed_capacity_catalog(db, settings)

    mock_client = MagicMock()
    bot = TelegramBot(settings, mock_client)
    bot.db_factory = lambda: db

    supplier = MockCapacitySupplier(
        balance_usdt=Decimal("4.20"),
        products=[
            {"id": "P_GEMINI", "stock": 10, "available": True, "price_usdt": 2.00},
            {"id": "P_CLAUDE", "stock": 0, "available": True, "price_usdt": 3.00},
            {"id": "P_NOTION", "stock": 10, "available": True, "price_usdt": 0.80},
        ],
    )

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("app.services.capacity.SupplierCapacityService._get_provider", lambda self: supplier)

        bot._show_category(user.telegram_user_id, db, cat.id)

        assert mock_client.send_message.called or mock_client.edit_message_text.called
        # Check buttons generated
        buttons = []
        if mock_client.send_message.called:
            kb = mock_client.send_message.call_args[0][2]
            buttons = [b[0]["text"] for b in kb["inline_keyboard"]]
        elif mock_client.edit_message_text.called:
            kb = mock_client.edit_message_text.call_args[0][3]
            buttons = [b[0]["text"] for b in kb["inline_keyboard"]]

        # Verify buttons
        gemini_btn = next((b for b in buttons if "Gemini Pro" in b), None)
        assert gemini_btn is not None
        assert "200.00 EGP" in gemini_btn

        claude_btn = next((b for b in buttons if "Claude Pro" in b), None)
        assert claude_btn is not None
        assert "❌" in claude_btn
        assert "OUT OF STOCK" in claude_btn

        notion_btn = next((b for b in buttons if "Notion Plus" in b), None)
        assert notion_btn is not None
        assert "80.00 EGP" in notion_btn


def test_telegram_product_view_out_of_stock_blocks_checkout_button(db, settings):
    """When a product has available_quantity == 0, no quantity selector or checkout button is rendered."""
    settings.payment_gateway_fee_percent = 3.0
    settings.insightx_api_key = "isk_test"
    cat, prods, user = _seed_capacity_catalog(db, settings)
    claude_prod = prods[1]  # stock = 0

    mock_client = MagicMock()
    bot = TelegramBot(settings, mock_client)
    bot.db_factory = lambda: db

    supplier = MockCapacitySupplier(
        balance_usdt=Decimal("4.20"),
        products=[
            {"id": "P_CLAUDE", "stock": 0, "available": True, "price_usdt": 3.00},
        ],
    )

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("app.services.capacity.SupplierCapacityService._get_provider", lambda self: supplier)

        bot._show_product(user.telegram_user_id, db, claude_prod.id)

        assert mock_client.send_message.called
        msg_text = mock_client.send_message.call_args[0][1]
        kb = mock_client.send_message.call_args[0][2]
        button_texts = [btn["text"] for row in kb["inline_keyboard"] for btn in row]

        assert "OUT OF STOCK" in msg_text
        assert "Product Unavailable" in msg_text
        assert not any("Continue to Checkout" in b for b in button_texts)
        assert not any("➕" in b for b in button_texts)


def test_telegram_product_view_available_bounds_quantity(db, settings):
    """When available_quantity == 2, quantity selector max is 2."""
    settings.payment_gateway_fee_percent = 3.0
    settings.insightx_api_key = "isk_test"
    cat, prods, user = _seed_capacity_catalog(db, settings)
    gemini_prod = prods[0]  # capacity = 2

    mock_client = MagicMock()
    bot = TelegramBot(settings, mock_client)
    bot.db_factory = lambda: db

    supplier = MockCapacitySupplier(
        balance_usdt=Decimal("4.20"),
        products=[
            {"id": "P_GEMINI", "stock": 10, "available": True, "price_usdt": 2.00},
        ],
    )

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("app.services.capacity.SupplierCapacityService._get_provider", lambda self: supplier)

        # 1. Open with quantity 1
        bot._show_product(user.telegram_user_id, db, gemini_prod.id, quantity=1)
        msg_text = mock_client.send_message.call_args[0][1]
        kb = mock_client.send_message.call_args[0][2]
        assert "🟢 Available:  2 in stock" in msg_text

        # Next button must lead to quantity 2 (clamped by capacity 2)
        next_btn = next((b for row in kb["inline_keyboard"] for b in row if b["text"] == "➕"), None)
        assert next_btn is not None
        assert next_btn["callback_data"].startswith(f"prod_qty:{gemini_prod.id}:2")

        # 2. Open with quantity 2
        mock_client.send_message.reset_mock()
        bot._show_product(user.telegram_user_id, db, gemini_prod.id, quantity=2)
        kb2 = mock_client.send_message.call_args[0][2]
        next_btn2 = next((b for row in kb2["inline_keyboard"] for b in row if b["text"] == "➕"), None)
        assert next_btn2 is not None
        assert next_btn2["callback_data"].startswith(f"prod_qty:{gemini_prod.id}:2"), "Plus button at max capacity stays at 2"


# ---------------------------------------------------------------------------
# 4. Checkout Race Condition & Authoritative Pre-Flight Check
# ---------------------------------------------------------------------------


def test_checkout_race_condition_rejected_on_live_drift(db, settings):
    """If catalog snapshot showed available=3, but live balance drops to available=1, qty=2 order is rejected."""
    settings.payment_gateway_fee_percent = 3.0
    settings.insightx_api_key = "isk_test"
    cat, prods, user = _seed_capacity_catalog(db, settings)
    gemini_prod = prods[0]

    # Supplier starts with 10.00 USDT (enough for 5 units)
    supplier = MockCapacitySupplier(
        balance_usdt=Decimal("10.00"),
        products=[{"id": "P_GEMINI", "stock": 10, "available": True, "price_usdt": 2.00}],
    )
    service = OrderService(db, settings, supplier_provider=supplier)

    # 1. Customer initiates checkout for quantity=3
    session = service.start_checkout(user.telegram_user_id, gemini_prod.id, quantity=3, supplier_provider=supplier)
    assert session is not None
    service.set_checkout_payment_details(session.id, "vf_cash")

    # 2. Another purchase occurs -> balance drops to 2.00 USDT (only 1 unit available)
    supplier.balance_usdt = Decimal("2.00")

    # 3. Customer submits wallet number for the 3-unit order -> MUST BE REJECTED
    with pytest.raises(CheckoutError, match="exceeds available supplier capacity"):
        service.create_order_from_checkout(session.id, "01012345678", supplier_provider=supplier)

    # 4. Verify ZERO Orders and ZERO Payments created
    orders = db.scalars(select(Order).where(Order.user_id == user.id)).all()
    assert len(orders) == 0
    payments = db.scalars(select(Payment)).all()
    assert len(payments) == 0


def test_direct_buy_callback_on_out_of_stock_product_fails(db, settings):
    """Direct buy callback on stock=0 product raises CheckoutError and creates 0 orders."""
    settings.payment_gateway_fee_percent = 3.0
    settings.insightx_api_key = "isk_test"
    cat, prods, user = _seed_capacity_catalog(db, settings)
    claude_prod = prods[1]  # stock = 0

    supplier = MockCapacitySupplier(
        balance_usdt=Decimal("10.00"),
        products=[{"id": "P_CLAUDE", "stock": 0, "available": True, "price_usdt": 3.00}],
    )
    service = OrderService(db, settings, supplier_provider=supplier)

    with pytest.raises(CheckoutError, match="out of stock or unavailable for instant delivery"):
        service.start_checkout(user.telegram_user_id, claude_prod.id, quantity=1, supplier_provider=supplier)

    orders = db.scalars(select(Order).where(Order.user_id == user.id)).all()
    assert len(orders) == 0
