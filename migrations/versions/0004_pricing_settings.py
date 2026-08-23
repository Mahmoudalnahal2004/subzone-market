"""Phase 0.8B — Global pricing settings table

Revision ID: 0004_pricing_settings
Revises: 0003_product_price_override

Creates the `pricing_settings` singleton table that stores admin-configurable
global pricing parameters. When a row exists (always id=1), the pricing engine
reads from here instead of .env defaults.

Columns:
    id                           — always 1 (singleton pattern)
    default_markup_percent       — percentage markup on supplier cost
    min_profit_egp               — minimum profit per unit in EGP
    estimated_gateway_fee_percent — ESTIMATED fee (Sha7nawy API does not expose actual)
    risk_reserve_egp             — risk reserve per unit in EGP
    updated_at                   — last modification timestamp
    updated_by                   — admin Telegram user ID (string, not a credential)

Audit trail uses the existing `audit_logs` table (order_id=NULL,
actor_type='admin', event_type='PRICING_SETTINGS_CHANGED').

Design invariants:
  - Changing these settings NEVER modifies historical Order financial snapshots.
  - If no row exists, the pricing engine falls back to .env defaults.
  - If estimated_gateway_fee_percent >= 100, the service rejects the value.
"""

from alembic import op
import sqlalchemy as sa

revision = "0004_pricing_settings"
down_revision = "0003_product_price_override"
branch_labels = None
depends_on = None

_TABLE = "pricing_settings"


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = inspector.get_table_names()
    if _TABLE not in existing_tables:
        op.create_table(
            _TABLE,
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("default_markup_percent", sa.Numeric(12, 2), nullable=False),
            sa.Column("min_profit_egp", sa.Numeric(12, 2), nullable=False),
            sa.Column("estimated_gateway_fee_percent", sa.Numeric(12, 2), nullable=False),
            sa.Column("risk_reserve_egp", sa.Numeric(12, 2), nullable=False, server_default="0"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_by", sa.String(255), nullable=False, server_default="system"),
        )


def downgrade() -> None:
    op.drop_table(_TABLE)
