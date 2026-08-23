"""Subzone pricing engine — Phase 0.7.

Pricing formula (canonical):

    supplier_cost_egp       = supplier_cost_usdt × exchange_rate
    gateway_fee_egp         = customer_price × gateway_fee_percent / 100  (ESTIMATED — see below)
    risk_reserve_egp        = configured reserve
    desired_margin          = fixed markup  OR  supplier_cost × markup_percent / 100

    minimum_profitable_price = (
        supplier_cost_egp
        + gateway_fee_egp          # computed on subtotal (cost + margin + reserve)
        + risk_reserve_egp
        + desired_margin
    )

    customer_price = MAX(gateway_minimum_price_egp, minimum_profitable_price)

Profitability check (mandatory before order creation):

    profit = customer_price - supplier_cost_egp - gateway_fee_egp - risk_reserve_egp
    assert profit >= min_profit

Gateway fee labeling:

    ACTUAL_GATEWAY_FEE:     verified from the gateway API response  (not yet supported by Sha7nawy)
    ESTIMATED_GATEWAY_FEE:  operator-configured estimate; not verified by the gateway

    The Sha7nawy API does NOT return a fee breakdown. All fees are ESTIMATED.
    Operators MUST explicitly configure PAYMENT_GATEWAY_FEE_PERCENT before enabling sales.
    When gateway_fee_fail_closed=True (default), a fee of 0% means the gateway fee is
    UNKNOWN, not zero, and products that depend on unknown fees are blocked from checkout.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP


CENT = Decimal("0.01")
ZERO = Decimal("0")


def money(value: Decimal | int | float | str) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------------------
# Fee type labeling
# ---------------------------------------------------------------------------

GATEWAY_FEE_ACTUAL    = "ACTUAL_GATEWAY_FEE"
GATEWAY_FEE_ESTIMATED = "ESTIMATED_GATEWAY_FEE"
GATEWAY_FEE_UNKNOWN   = "UNKNOWN_GATEWAY_FEE"


# ---------------------------------------------------------------------------
# Price breakdown DTO — all values in customer currency (EGP)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PriceBreakdown:
    """Full pricing breakdown for one unit of a product.

    All monetary values are in the customer's currency (EGP by default).

    Attributes:
        supplier_cost:          Supplier cost in EGP (post-conversion).
        supplier_cost_usdt:     Original supplier cost in USDT (None if already in EGP).
        exchange_rate:          Rate used for USDT→EGP conversion (None if n/a).
        payment_fee:            Gateway fee in EGP (may be ESTIMATED — check gateway_fee_type).
        gateway_fee_type:       ACTUAL_GATEWAY_FEE | ESTIMATED_GATEWAY_FEE | UNKNOWN_GATEWAY_FEE.
        risk_reserve:           Risk reserve in EGP.
        desired_margin:         Computed markup in EGP (from fixed or % rule).
        minimum_profitable_price: supplier_cost + fee + reserve + margin. Must be met.
        customer_price:         MAX(gateway_minimum, minimum_profitable_price).
        gateway_minimum:        The payment gateway's transaction floor (e.g., 5 EGP).
        actual_profit:          customer_price - supplier_cost - fee - risk_reserve.
        is_profitable:          actual_profit >= min_profit.
        min_profit_required:    The min_profit threshold that was applied.
    """
    supplier_cost: Decimal
    supplier_cost_usdt: Decimal | None
    exchange_rate: Decimal | None
    payment_fee: Decimal
    gateway_fee_type: str
    risk_reserve: Decimal
    desired_margin: Decimal
    minimum_profitable_price: Decimal
    customer_price: Decimal
    gateway_minimum: Decimal
    actual_profit: Decimal
    is_profitable: bool
    min_profit_required: Decimal


# ---------------------------------------------------------------------------
# Core pricing function
# ---------------------------------------------------------------------------

def calculate_price(
    supplier_cost: Decimal,
    markup_type: str,
    markup_value: Decimal,
    payment_fee_percent: Decimal = ZERO,
    risk_reserve: Decimal = ZERO,
    gateway_minimum: Decimal = Decimal("5"),
    min_profit: Decimal = ZERO,
    gateway_fee_type: str = GATEWAY_FEE_ESTIMATED,
    supplier_cost_usdt: Decimal | None = None,
    exchange_rate: Decimal | None = None,
) -> PriceBreakdown:
    """Calculate the customer-facing price for a product.

    Args:
        supplier_cost:          Cost in the customer currency (EGP).
        markup_type:            "fixed" or "percentage".
        markup_value:           Markup amount (EGP for fixed, percent for percentage).
        payment_fee_percent:    Estimated gateway fee %. Applied to subtotal.
        risk_reserve:           Fixed risk reserve per unit in EGP.
        gateway_minimum:        Minimum transaction allowed by the gateway (5 EGP default).
        min_profit:             Minimum acceptable profit per unit in EGP.
        gateway_fee_type:       Label: ACTUAL_GATEWAY_FEE | ESTIMATED_GATEWAY_FEE | UNKNOWN_GATEWAY_FEE.
        supplier_cost_usdt:     Optional original USDT cost for snapshot storage.
        exchange_rate:          Optional exchange rate snapshot.

    Returns:
        PriceBreakdown with all financial components.
    """
    supplier_cost = money(supplier_cost)
    markup_value = money(markup_value)
    payment_fee_percent = Decimal(str(payment_fee_percent))
    risk_reserve = money(risk_reserve)
    gateway_minimum = money(gateway_minimum)
    min_profit = money(min_profit)

    # 1. Desired margin (fixed or percentage of supplier cost)
    if markup_type == "fixed":
        desired_margin = markup_value
    elif markup_type == "percentage":
        desired_margin = money(supplier_cost * markup_value / Decimal("100"))
    else:
        raise ValueError(f"Unknown markup_type: {markup_type!r}. Use 'fixed' or 'percentage'.")

    # 2. Subtotal (before gateway fee)
    subtotal = money(supplier_cost + desired_margin + risk_reserve)

    # 3. Gateway fee (applied to subtotal so the fee is covered by the price)
    payment_fee = money(subtotal * payment_fee_percent / Decimal("100"))

    # 4. Minimum profitable price
    minimum_profitable_price = money(subtotal + payment_fee)

    # 5. Customer price: must satisfy BOTH the gateway floor AND the profitable minimum
    customer_price = money(max(gateway_minimum, minimum_profitable_price))

    # 6. Actual profit
    actual_profit = money(customer_price - supplier_cost - payment_fee - risk_reserve)

    # 7. Profitability check
    is_profitable = actual_profit >= min_profit

    return PriceBreakdown(
        supplier_cost=supplier_cost,
        supplier_cost_usdt=money(supplier_cost_usdt) if supplier_cost_usdt is not None else None,
        exchange_rate=money(exchange_rate) if exchange_rate is not None else None,
        payment_fee=payment_fee,
        gateway_fee_type=gateway_fee_type,
        risk_reserve=risk_reserve,
        desired_margin=desired_margin,
        minimum_profitable_price=minimum_profitable_price,
        customer_price=customer_price,
        gateway_minimum=gateway_minimum,
        actual_profit=actual_profit,
        is_profitable=is_profitable,
        min_profit_required=min_profit,
    )


# ---------------------------------------------------------------------------
# USDT → EGP pricing helper
# ---------------------------------------------------------------------------

def calculate_price_from_usdt(
    supplier_cost_usdt: Decimal,
    exchange_rate: Decimal,
    markup_type: str,
    markup_value: Decimal,
    payment_fee_percent: Decimal = ZERO,
    risk_reserve: Decimal = ZERO,
    gateway_minimum: Decimal = Decimal("5"),
    min_profit: Decimal = ZERO,
    gateway_fee_type: str = GATEWAY_FEE_ESTIMATED,
) -> PriceBreakdown:
    """Calculate price for a USDT-denominated supplier product.

    Converts supplier_cost_usdt × exchange_rate → supplier_cost_egp,
    then delegates to calculate_price().

    Args:
        supplier_cost_usdt: Supplier cost in USDT.
        exchange_rate:      USDT → EGP rate. Must be > 0.
    """
    if Decimal(str(exchange_rate)) <= ZERO:
        raise ValueError("exchange_rate must be positive — configure INSIGHTX_USDT_TO_CUSTOMER_RATE")
    if Decimal(str(supplier_cost_usdt)) < ZERO:
        raise ValueError("supplier_cost_usdt must be non-negative")
    usdt = money(supplier_cost_usdt)
    rate = Decimal(str(exchange_rate))
    supplier_cost_egp = money(usdt * rate)
    return calculate_price(
        supplier_cost=supplier_cost_egp,
        markup_type=markup_type,
        markup_value=markup_value,
        payment_fee_percent=payment_fee_percent,
        risk_reserve=risk_reserve,
        gateway_minimum=gateway_minimum,
        min_profit=min_profit,
        gateway_fee_type=gateway_fee_type,
        supplier_cost_usdt=usdt,
        exchange_rate=rate,
    )


# ---------------------------------------------------------------------------
# Historical snapshot helper — for order creation
# ---------------------------------------------------------------------------

def calculate_profit(
    customer_amount: Decimal,
    supplier_cost: Decimal,
    payment_fee: Decimal,
    risk_reserve: Decimal,
) -> Decimal:
    """Compute net profit from historical snapshot values.

    Used for historical orders — inputs must be the snapshotted values
    at the time of order creation, not current values.
    """
    return money(customer_amount - supplier_cost - payment_fee - risk_reserve)


# ---------------------------------------------------------------------------
# Gateway fee guard
# ---------------------------------------------------------------------------

def is_gateway_fee_configured(fee_percent: float, fail_closed: bool) -> bool:
    """Return True if the gateway fee is considered configured.

    When fail_closed=True (default), fee_percent=0 means the fee is UNKNOWN
    (not zero), and this function returns False. The operator must explicitly
    set a non-zero fee percent to enable sales.

    When fail_closed=False, fee_percent=0 is accepted as-is (zero-fee assumption).
    Only set fail_closed=False if the operator explicitly accepts this risk.
    """
    if not fail_closed:
        return True
    return fee_percent > 0
