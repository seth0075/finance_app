"""Track wishlist item creation times."""

import sqlalchemy as sa
from alembic import op

revision = "e1a47c2d9b63"
down_revision = "4de628a5b70c"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("wishlist_items") as batch:
        batch.add_column(
            sa.Column(
                "created_at",
                sa.DateTime(),
                nullable=False,
                server_default=sa.func.current_timestamp(),
            )
        )


def downgrade():
    with op.batch_alter_table("wishlist_items") as batch:
        batch.drop_column("created_at")
