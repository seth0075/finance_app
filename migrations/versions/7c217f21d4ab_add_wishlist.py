"""Add wishlist categories and items."""

import sqlalchemy as sa
from alembic import op

revision = "7c217f21d4ab"
down_revision = "be49c337f201"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "wishlist_categories",
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("color", sa.String(length=7), nullable=False),
        sa.PrimaryKeyConstraint("name"),
    )
    op.create_table(
        "wishlist_items",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("product_url", sa.String(length=2000), nullable=False),
        sa.Column("price_cents", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("photo_url", sa.String(length=2000), nullable=False),
        sa.Column("category", sa.String(length=100), nullable=False),
        sa.ForeignKeyConstraint(["category"], ["wishlist_categories.name"]),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade():
    op.drop_table("wishlist_items")
    op.drop_table("wishlist_categories")
