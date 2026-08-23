"""Phase 0.9D — Product store visibility field

Revision ID: 0005_product_store_visible
Revises: 0004_pricing_settings

Adds `store_visible` Boolean column to the `products` table.

Columns:
    store_visible — Boolean, default True / 1.
                    TRUE  = product may be displayed in customer store
                    FALSE = product is hidden from customer store by admin

Separates supplier availability (InsightX catalog status) from store visibility (admin choice).
Existing products are migrated with store_visible = TRUE to preserve existing behavior.
"""

from alembic import op
import sqlalchemy as sa

revision = "0005_product_store_visible"
down_revision = "0004_pricing_settings"
branch_labels = None
depends_on = None

_TABLE = "products"
_COLUMN = "store_visible"


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_columns = [col["name"] for col in inspector.get_columns(_TABLE)]
    if _COLUMN not in existing_columns:
        op.add_column(
            _TABLE,
            sa.Column(
                _COLUMN,
                sa.Boolean(),
                nullable=False,
                server_default=sa.true(),
            ),
        )


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_columns = [col["name"] for col in inspector.get_columns(_TABLE)]
    if _COLUMN in existing_columns:
        op.drop_column(_TABLE, _COLUMN)
