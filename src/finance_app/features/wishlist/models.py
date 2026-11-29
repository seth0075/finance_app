from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from finance_app.core.database import Base


def new_id():
    return str(uuid4())


class WishlistCategory(Base):
    __tablename__ = "wishlist_categories"

    name: Mapped[str] = mapped_column(String(100), primary_key=True)
    color: Mapped[str] = mapped_column(String(7), nullable=False)


class WishlistItem(Base):
    __tablename__ = "wishlist_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    product_url: Mapped[str] = mapped_column(String(2000), nullable=False)
    price_cents: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    photo_url: Mapped[str] = mapped_column(String(2000), nullable=False)
    category: Mapped[str] = mapped_column(
        ForeignKey("wishlist_categories.name"), nullable=False
    )
    purchased: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    preordered: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
        nullable=False,
    )
