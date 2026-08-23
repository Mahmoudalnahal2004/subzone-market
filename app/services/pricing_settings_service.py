"""app/services/pricing_settings_service.py

Admin-controlled global pricing configuration.

The pricing engine reads from this service instead of .env constants so that
operators can adjust markup, minimum profit, gateway fee estimate, and risk reserve
without source-code changes or redeployment.

Architecture:
  - PricingSettings table stores a single row (id=1 — singleton pattern).
  - When the row exists, it overrides .env-based pricing defaults.
  - When no row exists (fresh install or reset), the service returns an
    EffectivePricing object derived from the current Settings/.env values.
  - Every write records an AuditLog entry so changes are traceable.

Invariants:
  - Changes never touch existing Order financial snapshots.
  - estimated_gateway_fee_percent is clearly labelled as ESTIMATED; the Sha7nawy
    payment API does not expose the actual fee.
  - The service does NOT store or log credentials.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from ..config import Settings
from ..models import AuditLog, PricingSettings
from ..pricing import money


# ---------------------------------------------------------------------------
# Validation limits
# ---------------------------------------------------------------------------

_MARKUP_MIN = Decimal("0")
_MARKUP_MAX = Decimal("999")        # sanity upper bound

_MIN_PROFIT_MIN = Decimal("0")

# Sha7nawy does not publish an official fee table.
# We cap at 99 to prevent the engine from producing negative customer prices.
_FEE_MIN = Decimal("0")
_FEE_MAX = Decimal("99.99")

_RESERVE_MIN = Decimal("0")
_RESERVE_MAX = Decimal("99999")     # no hard business ceiling


# ---------------------------------------------------------------------------
# Effective pricing dataclass (resolved from DB or .env)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class EffectivePricing:
    """Resolved pricing parameters used by the pricing engine.

    Attributes:
        markup_type:    Always "percentage" when sourced from DB settings.
                        May be "fixed" when falling back to .env defaults.
        markup_value:   Numeric value for the markup (percent or EGP fixed).
        min_profit:     Minimum profit per unit in EGP.
        gateway_fee_percent: ESTIMATED gateway fee (not official Sha7nawy rate).
        risk_reserve:   Risk reserve per unit in EGP.
        source:         "database" | "env_defaults" — for diagnostics only.
    """
    markup_type: str
    markup_value: Decimal
    min_profit: Decimal
    gateway_fee_percent: Decimal
    risk_reserve: Decimal
    source: str


# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------

class PricingSettingsService:
    """Read/write global admin pricing settings."""

    def __init__(self, db: Session) -> None:
        self.db = db

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    def get_current(self) -> PricingSettings | None:
        """Return the active PricingSettings row, or None if not yet configured."""
        return self.db.get(PricingSettings, PricingSettings.SINGLETON_ID)

    def get_effective(self, settings: Settings) -> EffectivePricing:
        """Return the effective pricing parameters.

        Priority:
          1. DB PricingSettings row (admin-configured via Telegram commands)
          2. .env / Settings defaults (initial values before any admin change)

        Args:
            settings: Application Settings object (read-only reference for defaults).

        Returns:
            EffectivePricing — immutable, safe to pass across service boundaries.
        """
        db_row = self.get_current()
        if db_row is not None:
            return EffectivePricing(
                markup_type="percentage",
                markup_value=money(db_row.default_markup_percent),
                min_profit=money(db_row.min_profit_egp),
                gateway_fee_percent=money(db_row.estimated_gateway_fee_percent),
                risk_reserve=money(db_row.risk_reserve_egp),
                source="database",
            )
        # Fall back to .env defaults
        fee = Decimal(str(
            settings.payment_gateway_fee_percent or settings.default_payment_fee_percent
        ))
        return EffectivePricing(
            markup_type=settings.default_markup_type,
            markup_value=Decimal(str(settings.default_markup_value)),
            min_profit=Decimal(str(settings.min_profit)),
            gateway_fee_percent=fee,
            risk_reserve=Decimal(str(settings.default_risk_reserve)),
            source="env_defaults",
        )

    def describe(self, settings: Settings) -> dict[str, Any]:
        """Return a human-readable dict of effective pricing for admin display."""
        ep = self.get_effective(settings)
        db_row = self.get_current()
        return {
            "source": ep.source,
            "markup_type": ep.markup_type,
            "markup_value": ep.markup_value,
            "min_profit_egp": ep.min_profit,
            "estimated_gateway_fee_percent": ep.gateway_fee_percent,
            "risk_reserve_egp": ep.risk_reserve,
            "last_updated_at": db_row.updated_at if db_row else None,
            "last_updated_by": db_row.updated_by if db_row else "system (env defaults)",
        }

    # ------------------------------------------------------------------
    # Write (admin only — caller must verify admin identity before calling)
    # ------------------------------------------------------------------

    def update(
        self,
        admin_telegram_id: int,
        *,
        markup_percent: Decimal | None = None,
        min_profit_egp: Decimal | None = None,
        gateway_fee_percent: Decimal | None = None,
        risk_reserve_egp: Decimal | None = None,
        settings: Settings | None = None,
    ) -> PricingSettings:
        """Update one or more global pricing settings.

        Validates all provided values before writing. Creates or updates the
        singleton row and emits an AuditLog entry per changed field.

        Args:
            admin_telegram_id: Telegram user ID of the requesting admin.
                               Used for audit trail only, not for authorization.
                               Authorization must be done by the caller.
            markup_percent:    New default markup % (0–999).
            min_profit_egp:    New minimum profit in EGP (≥ 0).
            gateway_fee_percent: New ESTIMATED gateway fee % (0–99.99).
            risk_reserve_egp:  New risk reserve in EGP (≥ 0).
            settings:          Current Settings object (used to populate a new row
                               with full defaults if creating for the first time).

        Returns:
            Updated PricingSettings row.

        Raises:
            ValueError: If any provided value fails validation.
        """
        # Validate all supplied values before touching the DB
        if markup_percent is not None:
            _validate_range(markup_percent, _MARKUP_MIN, _MARKUP_MAX, "markup_percent")
        if min_profit_egp is not None:
            _validate_range(min_profit_egp, _MIN_PROFIT_MIN, None, "min_profit_egp")
        if gateway_fee_percent is not None:
            _validate_range(gateway_fee_percent, _FEE_MIN, _FEE_MAX, "gateway_fee_percent")
        if risk_reserve_egp is not None:
            _validate_range(risk_reserve_egp, _RESERVE_MIN, _RESERVE_MAX, "risk_reserve_egp")

        now = datetime.now(UTC)
        admin_str = str(admin_telegram_id)

        row = self.db.get(PricingSettings, PricingSettings.SINGLETON_ID)
        changes: list[dict[str, Any]] = []

        if row is None:
            # First time — bootstrap from env or supplied values
            eff = self.get_effective(settings) if settings else None
            row = PricingSettings(
                id=PricingSettings.SINGLETON_ID,
                default_markup_percent=money(markup_percent if markup_percent is not None else (eff.markup_value if eff else Decimal("20"))),
                min_profit_egp=money(min_profit_egp if min_profit_egp is not None else (eff.min_profit if eff else Decimal("0"))),
                estimated_gateway_fee_percent=money(gateway_fee_percent if gateway_fee_percent is not None else (eff.gateway_fee_percent if eff else Decimal("0"))),
                risk_reserve_egp=money(risk_reserve_egp if risk_reserve_egp is not None else (eff.risk_reserve if eff else Decimal("0"))),
                updated_at=now,
                updated_by=admin_str,
            )
            self.db.add(row)
            self.db.flush()
            changes.append({"field": "ALL", "old": None, "new": "initial_configuration"})
        else:
            # Update only the supplied fields
            if markup_percent is not None:
                old = row.default_markup_percent
                row.default_markup_percent = money(markup_percent)
                changes.append({"field": "default_markup_percent", "old": str(old), "new": str(money(markup_percent))})
            if min_profit_egp is not None:
                old = row.min_profit_egp
                row.min_profit_egp = money(min_profit_egp)
                changes.append({"field": "min_profit_egp", "old": str(old), "new": str(money(min_profit_egp))})
            if gateway_fee_percent is not None:
                old = row.estimated_gateway_fee_percent
                row.estimated_gateway_fee_percent = money(gateway_fee_percent)
                changes.append({"field": "estimated_gateway_fee_percent", "old": str(old), "new": str(money(gateway_fee_percent))})
            if risk_reserve_egp is not None:
                old = row.risk_reserve_egp
                row.risk_reserve_egp = money(risk_reserve_egp)
                changes.append({"field": "risk_reserve_egp", "old": str(old), "new": str(money(risk_reserve_egp))})
            row.updated_at = now
            row.updated_by = admin_str

        # Emit AuditLog entries — one per changed field (or one for initial creation)
        for change in changes:
            self.db.add(AuditLog(
                order_id=None,
                actor_type="admin",
                actor_id=admin_str,
                event_type="PRICING_SETTINGS_CHANGED",
                from_state=change.get("old"),
                to_state=change.get("new"),
                details={"field": change["field"]},
            ))
        self.db.commit()
        return row

    def reset_to_env_defaults(self, admin_telegram_id: int) -> None:
        """Delete the DB settings row, reverting the engine to .env defaults.

        Records an audit log entry for traceability.
        """
        row = self.db.get(PricingSettings, PricingSettings.SINGLETON_ID)
        if row:
            self.db.add(AuditLog(
                order_id=None,
                actor_type="admin",
                actor_id=str(admin_telegram_id),
                event_type="PRICING_SETTINGS_RESET",
                from_state="database",
                to_state="env_defaults",
                details={"action": "reset_to_env_defaults"},
            ))
            self.db.delete(row)
            self.db.commit()


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------

def _validate_range(value: Decimal, minimum: Decimal | None, maximum: Decimal | None, field: str) -> None:
    if minimum is not None and value < minimum:
        raise ValueError(f"{field} must be >= {minimum} (got {value})")
    if maximum is not None and value > maximum:
        raise ValueError(f"{field} must be <= {maximum} (got {value})")
