"""Track purchased and pre-ordered wishlist items."""

import sqlalchemy as sa
from alembic import op

revision = "4de628a5b70c"
down_revision = "7c217f21d4ab"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "wishlist_items",
        sa.Column("purchased", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "wishlist_items",
        sa.Column("preordered", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade():
    with op.batch_alter_table("wishlist_items") as batch:
        batch.drop_column("preordered")
        batch.drop_column("purchased")
