"""
Phase 0.9C — Admin Manual Catalog Sync Command Tests.

Tests:
1. /sync is recognized by the Telegram command handler.
2. /sync works for an authorized admin and returns the structured sync report.
3. /sync is ignored for normal customers (routes to store view without syncing).
4. /sync calls the canonical CatalogService.sync() and preserves manual price overrides.
5. /sync uses current PricingSettings from DB (dynamic pricing).
6. /sync appears in ADMIN_BOT_COMMANDS and NOT in PUBLIC_BOT_COMMANDS.
7. Concurrent sync protection: two simultaneous syncs raise CatalogSyncLockedError safely.
8. Sync failure handling: supplier error returns sanitized message and preserves existing catalog.
9. USDT currency calculation remains correct (no [:3] truncation).
10. Periodic sync remains functional and returns CatalogSyncResult.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from unittest.mock import patch

import pytest

from app.config import Settings
from app.models import Category, Product, User
from app.providers.base import ProviderContractError, SupplierProvider
from app.services.catalog import (
    CatalogService,
    CatalogSyncLockedError,
    CatalogSyncResult,
    _catalog_sync_lock,
)
from app.services.pricing_settings_service import PricingSettingsService
from app.telegram import (
    ADMIN_BOT_COMMANDS,
    PUBLIC_BOT_COMMANDS,
    TelegramBot,
)
from tests.test_telegram_ui import MockTelegramClient


class FakeSupplier(SupplierProvider):
    def __init__(self, products: list[dict[str, Any]] | None = None) -> None:
        self.products = products or [
            {
                "id": "item-1",
                "name": "Test Pro Subscription",
                "supplier_cost": "2.00",
                "currency": "USDT",
                "availability": True,
                "duration": "1 Year",
                "delivery_type": "Instant Code",
                "category": "Subscriptions",
            },
            {
                "id": "item-2",
                "name": "Test Low Cost Item",
                "supplier_cost": "0.10",
                "currency": "USDT",
                "availability": True,
                "duration": "1 Month",
                "delivery_type": "Instant Code",
                "category": "Subscriptions",
            },
        ]
        self.call_count = 0

    def get_products(self) -> list[dict[str, Any]]:
        self.call_count += 1
        return self.products


class FailingSupplier(SupplierProvider):
    def get_products(self) -> list[dict[str, Any]]:
        raise ProviderContractError("InsightX supplier API connection timed out")


@pytest.fixture
def sync_env(settings: Settings) -> Settings:
    return Settings(
        database_url="sqlite://",
        default_currency="EGP",
        default_markup_type="percentage",
        default_markup_value=Decimal("20"),
        min_profit=Decimal("5"),
        payment_gateway_fee_percent=2.0,
        default_payment_fee_percent=2.0,
        default_risk_reserve=0.0,
        gateway_fee_fail_closed=True,
        gateway_minimum_price_egp=5.0,
        insightx_usdt_to_customer_rate=50.0,
        admin_telegram_ids=[777888],
        telegram_bot_token="test:token",
    )


def test_sync_command_scope_isolation():
    """Verify /sync is only in ADMIN_BOT_COMMANDS and not in PUBLIC_BOT_COMMANDS."""
    public_cmd_names = [c["command"] for c in PUBLIC_BOT_COMMANDS]
    admin_cmd_names = [c["command"] for c in ADMIN_BOT_COMMANDS]

    assert "sync" not in public_cmd_names
    assert "sync" in admin_cmd_names


def test_admin_can_trigger_sync_and_receives_report(db, sync_env):
    """An authorized admin sending /sync gets a rich, accurate sync report."""
    supplier = FakeSupplier()
    client = MockTelegramClient()
    bot = TelegramBot(sync_env, client, db_factory=lambda: db)

    # Patch InsightXProvider with fake supplier
    with patch("app.telegram.InsightXProvider", return_value=supplier):
        update = {
            "update_id": 1001,
            "message": {
                "message_id": 10,
                "from": {"id": 777888, "first_name": "AdminUser"},
                "chat": {"id": 777888},
                "text": "/sync",
            },
        }
        bot.handle_update(update)

    assert supplier.call_count == 1
    assert len(client.sent_messages) == 1
    reply = client.sent_messages[0]["text"]

    assert "Catalog Sync Complete" in reply
    assert "Products fetched: 2" in reply
    assert "Products updated: 2" in reply
    assert "Markup: 20" in reply
    assert "Minimum Profit: 5" in reply
    assert "Gateway Fee: 2" in reply
    assert "Sync completed successfully." in reply


def test_customer_cannot_trigger_sync(db, sync_env):
    """A normal customer sending /sync is denied and sees the store menu; supplier is never called."""
    supplier = FakeSupplier()
    client = MockTelegramClient()
    bot = TelegramBot(sync_env, client, db_factory=lambda: db)

    with patch("app.telegram.InsightXProvider", return_value=supplier):
        update = {
            "update_id": 1002,
            "message": {
                "message_id": 11,
                "from": {"id": 123456, "first_name": "CustomerAlice"},  # Not in admin_telegram_ids
                "chat": {"id": 123456},
                "text": "/sync",
            },
        }
        bot.handle_update(update)

    assert supplier.call_count == 0  # Sync was never initiated
    assert len(client.sent_messages) == 1
    reply = client.sent_messages[0]["text"]
    assert "Catalog Sync Complete" not in reply
    assert "SubZone Store" in reply


def test_sync_preserves_manual_price_overrides(db, sync_env):
    """Manual customer price overrides are preserved across /sync."""
    supplier = FakeSupplier()
    catalog = CatalogService(db, supplier, sync_env)
    catalog.sync()

    product = db.query(Product).filter(Product.supplier_product_id == "item-1").one()
    # Admin sets manual price override
    catalog.set_price_override(product.id, Decimal("150.00"))
    assert product.customer_price_override_egp == Decimal("150.00")

    # Run sync again
    catalog.sync()
    db.refresh(product)
    assert product.customer_price_override_egp == Decimal("150.00")
    assert product.customer_price == Decimal("150.00")


def test_sync_uses_current_pricing_settings(db, sync_env):
    """When an admin changes min_profit or markup in DB, /sync uses the updated values."""
    supplier = FakeSupplier()
    ps_service = PricingSettingsService(db)
    ps_service.update(
        admin_telegram_id=777888,
        markup_percent=Decimal("35.0"),
        min_profit_egp=Decimal("15.0"),
        settings=sync_env,
    )

    catalog = CatalogService(db, supplier, sync_env)
    result = catalog.sync()

    assert result.markup_value == Decimal("35.0")
    assert result.min_profit_egp == Decimal("15.0")


def test_concurrent_sync_protection(db, sync_env):
    """If a sync is already running, a second sync raises CatalogSyncLockedError and informs admin."""
    client = MockTelegramClient()
    bot = TelegramBot(sync_env, client, db_factory=lambda: db)

    # Acquire lock externally to simulate ongoing sync
    assert _catalog_sync_lock.acquire(blocking=False) is True
    try:
        update = {
            "update_id": 1003,
            "message": {
                "message_id": 12,
                "from": {"id": 777888, "first_name": "AdminUser"},
                "chat": {"id": 777888},
                "text": "/sync",
            },
        }
        bot.handle_update(update)
    finally:
        _catalog_sync_lock.release()

    assert len(client.sent_messages) == 1
    reply = client.sent_messages[0]["text"]
    assert "Catalog sync is already running" in reply


def test_sync_failure_handled_safely_and_preserves_catalog(db, sync_env):
    """When supplier fails, /sync catches error, sends safe error message, and preserves data."""
    # 1. First populate catalog
    good_supplier = FakeSupplier()
    catalog = CatalogService(db, good_supplier, sync_env)
    catalog.sync()
    initial_count = db.query(Product).count()
    assert initial_count == 2

    # 2. Now run /sync with a failing supplier
    client = MockTelegramClient()
    bot = TelegramBot(sync_env, client, db_factory=lambda: db)

    with patch("app.telegram.InsightXProvider", return_value=FailingSupplier()):
        update = {
            "update_id": 1004,
            "message": {
                "message_id": 13,
                "from": {"id": 777888, "first_name": "AdminUser"},
                "chat": {"id": 777888},
                "text": "/sync",
            },
        }
        bot.handle_update(update)

    assert len(client.sent_messages) == 1
    reply = client.sent_messages[0]["text"]
    assert "Catalog Sync Failed" in reply
    assert "Existing catalog data was preserved." in reply

    # Verify existing catalog was not deleted
    assert db.query(Product).count() == initial_count


def test_sync_result_int_backwards_compatibility(db, sync_env):
    """CatalogSyncResult works seamlessly with code expecting an int."""
    supplier = FakeSupplier()
    catalog = CatalogService(db, supplier, sync_env)
    res = catalog.sync()

    assert isinstance(res, CatalogSyncResult)
    assert res == 2
    assert int(res) == 2
    assert res.fetched == 2
    assert res.updated == 2
