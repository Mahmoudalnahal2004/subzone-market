"""Phase 0.7 — Pricing engine tests.

Covers:
  - Fixed markup
  - Percentage markup
  - Gateway floor enforcement
  - Profitability gate
  - Unknown gateway fee (fail-closed)
  - Estimated gateway fee (explicit config)
  - USDT → EGP helper
  - Historical snapshot independence
  - Exchange rate capture
"""
from __future__ import annotations

from decimal import Decimal

import pytest

from app.pricing import (
    GATEWAY_FEE_ACTUAL,
    GATEWAY_FEE_ESTIMATED,
    GATEWAY_FEE_UNKNOWN,
    PriceBreakdown,
    calculate_price,
    calculate_price_from_usdt,
    calculate_profit,
    is_gateway_fee_configured,
    money,
)


# ---------------------------------------------------------------------------
# 1. Fixed markup — basic
# ---------------------------------------------------------------------------

def test_fixed_markup_price_includes_fee_and_reserve():
    result = calculate_price(Decimal("5"), "fixed", Decimal("3"), Decimal("5"), Decimal("1"))
    assert result.customer_price == Decimal("9.45")
    assert result.payment_fee == Decimal("0.45")


def test_fixed_markup_stores_margin_and_reserve():
    result = calculate_price(Decimal("10"), "fixed", Decimal("5"), risk_reserve=Decimal("2"))
    assert result.desired_margin == Decimal("5.00")
    assert result.risk_reserve == Decimal("2.00")


# ---------------------------------------------------------------------------
# 2. Percentage markup — basic
# ---------------------------------------------------------------------------

def test_percentage_markup_price():
    result = calculate_price(Decimal("5"), "percentage", Decimal("40"))
    assert result.customer_price == Decimal("7.00")


def test_percentage_markup_with_fee():
    # supplier=10, 50% margin=5, subtotal=15, 10% fee=1.50 → 16.50
    result = calculate_price(Decimal("10"), "percentage", Decimal("50"), payment_fee_percent=Decimal("10"))
    assert result.customer_price == Decimal("16.50")
    assert result.payment_fee == Decimal("1.50")


# ---------------------------------------------------------------------------
# 3. Gateway floor enforcement
# ---------------------------------------------------------------------------

def test_gateway_floor_raises_price_when_below_minimum():
    # supplier=0.50, no markup → minimum_profitable = 0.50, but floor is 5
    result = calculate_price(Decimal("0.50"), "fixed", Decimal("0"), gateway_minimum=Decimal("5"))
    assert result.customer_price == Decimal("5.00")
    assert result.minimum_profitable_price == Decimal("0.50")
    assert result.gateway_minimum == Decimal("5.00")


def test_gateway_floor_not_applied_when_price_already_above():
    result = calculate_price(Decimal("10"), "fixed", Decimal("3"), gateway_minimum=Decimal("5"))
    assert result.customer_price == Decimal("13.00")


def test_gateway_floor_default_is_5_egp():
    result = calculate_price(Decimal("1"), "fixed", Decimal("0"))
    assert result.gateway_minimum == Decimal("5.00")
    assert result.customer_price == Decimal("5.00")


def test_gateway_floor_profitability_with_raised_price():
    # When gateway floor raises price, actual_profit can exceed desired_margin
    result = calculate_price(Decimal("1"), "fixed", Decimal("0"), gateway_minimum=Decimal("5"))
    # customer_price=5, supplier=1, fee=0, reserve=0 → profit=4
    assert result.actual_profit == Decimal("4.00")
    assert result.is_profitable is True


# ---------------------------------------------------------------------------
# 4. Profitability gate
# ---------------------------------------------------------------------------

def test_product_flagged_unprofitable_when_profit_below_min():
    # supplier=5, fixed markup=1, fee=20% → subtotal=6, fee=1.20, price=7.20
    # profit = 7.20 - 5 - 1.20 - 0 = 1.00; min_profit=2 → not profitable
    result = calculate_price(
        Decimal("5"), "fixed", Decimal("1"),
        payment_fee_percent=Decimal("20"),
        min_profit=Decimal("2"),
    )
    assert result.actual_profit == Decimal("1.00")
    assert result.is_profitable is False


def test_product_profitable_when_profit_meets_minimum():
    result = calculate_price(
        Decimal("5"), "fixed", Decimal("3"),
        payment_fee_percent=Decimal("5"),
        min_profit=Decimal("2"),
    )
    assert result.is_profitable is True
    assert result.actual_profit >= Decimal("2.00")


def test_profit_is_snapshot_math():
    # Existing test preserved
    assert calculate_profit(Decimal("10"), Decimal("5"), Decimal(".5"), Decimal(".25")) == Decimal("4.25")


# ---------------------------------------------------------------------------
# 5. Gateway fee type labeling
# ---------------------------------------------------------------------------

def test_gateway_fee_configured_returns_true_when_fee_positive():
    assert is_gateway_fee_configured(2.5, fail_closed=True) is True


def test_gateway_fee_configured_returns_false_when_zero_and_fail_closed():
    assert is_gateway_fee_configured(0, fail_closed=True) is False


def test_gateway_fee_configured_returns_true_when_zero_and_not_fail_closed():
    assert is_gateway_fee_configured(0, fail_closed=False) is True


def test_gateway_fee_type_propagated_to_breakdown():
    result = calculate_price(
        Decimal("10"), "fixed", Decimal("2"),
        gateway_fee_type=GATEWAY_FEE_ESTIMATED,
    )
    assert result.gateway_fee_type == GATEWAY_FEE_ESTIMATED


def test_gateway_fee_unknown_type_propagated():
    result = calculate_price(
        Decimal("10"), "fixed", Decimal("2"),
        gateway_fee_type=GATEWAY_FEE_UNKNOWN,
    )
    assert result.gateway_fee_type == GATEWAY_FEE_UNKNOWN


def test_gateway_fee_actual_type_propagated():
    result = calculate_price(
        Decimal("10"), "fixed", Decimal("2"),
        gateway_fee_type=GATEWAY_FEE_ACTUAL,
    )
    assert result.gateway_fee_type == GATEWAY_FEE_ACTUAL


# ---------------------------------------------------------------------------
# 6. USDT → EGP helper
# ---------------------------------------------------------------------------

def test_usdt_to_egp_helper_converts_correctly():
    # 0.50 USDT × 50 EGP/USDT = 25 EGP supplier cost
    result = calculate_price_from_usdt(
        supplier_cost_usdt=Decimal("0.50"),
        exchange_rate=Decimal("50"),
        markup_type="fixed",
        markup_value=Decimal("5"),
    )
    assert result.supplier_cost == Decimal("25.00")
    assert result.supplier_cost_usdt == Decimal("0.50")
    assert result.exchange_rate == Decimal("50.00")


def test_usdt_helper_stores_snapshot_fields():
    result = calculate_price_from_usdt(
        supplier_cost_usdt=Decimal("1.00"),
        exchange_rate=Decimal("48"),
        markup_type="percentage",
        markup_value=Decimal("20"),
    )
    # 1 USDT × 48 = 48 EGP; 20% markup = 9.60; customer = 57.60
    assert result.supplier_cost == Decimal("48.00")
    assert result.customer_price == Decimal("57.60")
    assert result.supplier_cost_usdt == Decimal("1.00")
    assert result.exchange_rate == Decimal("48.00")


def test_usdt_helper_raises_on_zero_rate():
    with pytest.raises(ValueError, match="exchange_rate must be positive"):
        calculate_price_from_usdt(
            supplier_cost_usdt=Decimal("1"),
            exchange_rate=Decimal("0"),
            markup_type="fixed",
            markup_value=Decimal("5"),
        )


def test_usdt_helper_applies_gateway_floor():
    # 0.02 USDT × 30 = 0.60 EGP → gateway floor of 5 EGP applies
    result = calculate_price_from_usdt(
        supplier_cost_usdt=Decimal("0.02"),
        exchange_rate=Decimal("30"),
        markup_type="fixed",
        markup_value=Decimal("0"),
        gateway_minimum=Decimal("5"),
    )
    assert result.customer_price == Decimal("5.00")


# ---------------------------------------------------------------------------
# 7. Invalid markup type
# ---------------------------------------------------------------------------

def test_invalid_markup_type_raises():
    with pytest.raises(ValueError, match="markup_type"):
        calculate_price(Decimal("10"), "hybrid", Decimal("5"))


# ---------------------------------------------------------------------------
# 8. Snapshot math — historical price independence
# ---------------------------------------------------------------------------

def test_historical_profit_uses_snapshotted_values_not_current():
    """calculate_profit() uses its arguments directly — no config lookups.

    This is the core invariant: historical order accounting must be computable
    from stored columns alone.
    """
    # Simulate what was stored at order creation:
    snapshotted_amount   = Decimal("20.00")
    snapshotted_cost     = Decimal("12.00")
    snapshotted_fee      = Decimal("1.00")
    snapshotted_reserve  = Decimal("0.50")

    profit = calculate_profit(snapshotted_amount, snapshotted_cost, snapshotted_fee, snapshotted_reserve)
    assert profit == Decimal("6.50")

    # Even if supplier cost changes later, the historical result is the same
    new_cost = Decimal("15.00")  # price went up
    historical_profit = calculate_profit(snapshotted_amount, snapshotted_cost, snapshotted_fee, snapshotted_reserve)
    assert historical_profit == Decimal("6.50")  # unchanged — snapshot is canonical
    assert new_cost != snapshotted_cost  # confirm they differ


# ---------------------------------------------------------------------------
# 9. Exchange rate precision
# ---------------------------------------------------------------------------

def test_exchange_rate_precision_round_half_up():
    # 1.00 USDT × 50 = 50.00 EGP (exact, no rounding ambiguity)
    result = calculate_price_from_usdt(
        supplier_cost_usdt=Decimal("1.00"),
        exchange_rate=Decimal("50"),
        markup_type="fixed",
        markup_value=Decimal("10"),
    )
    assert result.supplier_cost == Decimal("50.00")

    # Verify money() itself applies ROUND_HALF_UP at 2 decimal places
    # 1.005 rounds to 1.01 (ROUND_HALF_UP), not 1.00 (ROUND_HALF_EVEN)
    assert money(Decimal("1.005")) == Decimal("1.01")
    assert money(Decimal("1.004")) == Decimal("1.00")



# ---------------------------------------------------------------------------
# 10. PriceBreakdown is immutable
# ---------------------------------------------------------------------------

def test_price_breakdown_is_frozen():
    result = calculate_price(Decimal("5"), "fixed", Decimal("3"))
    with pytest.raises((AttributeError, TypeError)):
        result.customer_price = Decimal("999")  # type: ignore[misc]
