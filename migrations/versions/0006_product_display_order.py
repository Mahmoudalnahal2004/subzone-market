"""Phase 0.9F — Product display order field

Revision ID: 0006_product_display_order
Revises: 0005_product_store_visible

Adds `display_order` Integer column to the `products` table.
Existing products are deterministically initialized with sequential gap-based values
(10, 20, 30, 40...) ordered by name ASC, id ASC to preserve existing order while
allowing future in-between insertions.
"""

from alembic import op
import sqlalchemy as sa

revision = "0006_product_display_order"
down_revision = "0005_product_store_visible"
branch_labels = None
depends_on = None

_TABLE = "products"
_COLUMN = "display_order"
_INDEX = "ix_products_display_order"


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_columns = [col["name"] for col in inspector.get_columns(_TABLE)]
    if _COLUMN not in existing_columns:
        op.add_column(
            _TABLE,
            sa.Column(
                _COLUMN,
                sa.Integer(),
                nullable=False,
                server_default="0",
            ),
        )
        op.create_index(
            _INDEX,
            _TABLE,
            [_COLUMN, "id"],
        )

    # Deterministically initialize existing products ordered by name ASC, id ASC
    products_table = sa.table(
        _TABLE,
        sa.column("id", sa.Integer),
        sa.column("name", sa.String),
        sa.column(_COLUMN, sa.Integer),
    )
    rows = conn.execute(
        sa.select(products_table.c.id).order_by(products_table.c.name.asc(), products_table.c.id.asc())
    ).fetchall()

    for idx, row in enumerate(rows):
        order_val = (idx + 1) * 10
        conn.execute(
            products_table.update()
            .where(products_table.c.id == row[0])
            .values({_COLUMN: order_val})
        )


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_columns = [col["name"] for col in inspector.get_columns(_TABLE)]
    if _COLUMN in existing_columns:
        existing_indices = [idx["name"] for idx in inspector.get_indexes(_TABLE)]
        if _INDEX in existing_indices:
            op.drop_index(_INDEX, table_name=_TABLE)
        op.drop_column(_TABLE, _COLUMN)
