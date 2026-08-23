"""Phase 0.8A — Product manual price override columns

Revision ID: 0003_product_price_override
Revises: 0002_financial_snapshots

Adds two nullable columns to the `products` table:

    suggested_price             — the price last calculated by the pricing engine
                                  (markup + fee). Stored for admin display. Updated on
                                  every catalog sync. NULL for products synced before
                                  this migration.

    customer_price_override_egp — optional admin-defined selling price.
                                  NULL  → final price = suggested_price (calculated).
                                  Non-NULL → final price = this value (still subject
                                  to profitability validation: must cover supplier cost +
                                  estimated gateway fee + risk reserve + MIN_PROFIT).

Design invariants:
  - Setting an override NEVER skips profitability validation.
  - Clearing an override (SET NULL) reverts to calculated pricing immediately.
  - Historical Order financial snapshots are NOT affected by any price change.
  - The supplier_cost column is NOT touched by admin override.
"""

from alembic import op
import sqlalchemy as sa

revision = "0003_product_price_override"
down_revision = "0002_financial_snapshots"
branch_labels = None
depends_on = None

_TABLE = "products"
_COLS = {
    "suggested_price": sa.Numeric(12, 2),
    "customer_price_override_egp": sa.Numeric(12, 2),
}


def _existing_columns(conn) -> set[str]:
    """Return the set of column names already on the products table."""
    inspector = sa.inspect(conn)
    return {c["name"] for c in inspector.get_columns(_TABLE)}


def upgrade() -> None:
    conn = op.get_bind()
    existing = _existing_columns(conn)
    for col_name, col_type in _COLS.items():
        if col_name not in existing:
            op.add_column(_TABLE, sa.Column(col_name, col_type, nullable=True))


def downgrade() -> None:
    conn = op.get_bind()
    existing = _existing_columns(conn)
    for col_name in _COLS:
        if col_name in existing:
            op.drop_column(_TABLE, col_name)
