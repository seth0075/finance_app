import logging
import re
import socket
import tempfile
from collections import defaultdict
from datetime import UTC
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QImage
from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError

from finance_app.core.database import DATA_DIR, SessionLocal
from finance_app.features.finances.amounts import amount_input, money, parse_amount
from finance_app.features.wishlist.models import WishlistCategory, WishlistItem
from finance_app.features.wishlist.product_metadata import _web_url, extract_product

logger = logging.getLogger(__name__)
DEFAULT_CATEGORY = "Uncategorized"
DEFAULT_COLOR = "#7395F5"


class WishlistViewModel(QObject):
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        try:
            with SessionLocal() as session:
                if session.get(WishlistCategory, DEFAULT_CATEGORY) is None:
                    session.add(
                        WishlistCategory(name=DEFAULT_CATEGORY, color=DEFAULT_COLOR)
                    )
                session.commit()
        except SQLAlchemyError as exc:
            logger.error("Could not initialize wishlist (%s).", type(exc).__name__)
            raise
        self._refresh()

    def _refresh(self):
        with SessionLocal() as session:
            categories = list(
                session.scalars(
                    select(WishlistCategory).order_by(WishlistCategory.name)
                )
            )
            items = list(
                session.scalars(
                    select(WishlistItem).order_by(WishlistItem.name, WishlistItem.id)
                )
            )
            self._categories = [
                {"name": category.name, "color": category.color}
                for category in categories
            ]
            self._items = [
                {
                    "id": item.id,
                    "itemId": item.id,
                    "name": item.name,
                    "productUrl": item.product_url,
                    "price": amount_input(item.price_cents),
                    "priceLabel": (
                        money(item.price_cents)
                        if item.currency == "USD"
                        else f"{amount_input(item.price_cents)} {item.currency}"
                    ),
                    "currency": item.currency,
                    "photoUrl": item.photo_url,
                    "category": item.category,
                    "priceCents": item.price_cents,
                    "purchased": item.purchased,
                    "preordered": item.preordered,
                    "createdAt": (
                        item.created_at.replace(tzinfo=UTC)
                        if item.created_at.tzinfo is None
                        else item.created_at
                    ).timestamp(),
                }
                for item in items
            ]
            category_totals = defaultdict(lambda: defaultdict(int))
            for item in items:
                if item.purchased:
                    category_totals["system:purchased"][item.currency] += item.price_cents
                else:
                    category_totals["system:all"][item.currency] += item.price_cents
                    category_totals[f"category:{item.category}"][item.currency] += (
                        item.price_cents
                    )
            self._totals = {
                category: self._format_total(values)
                for category, values in category_totals.items()
            }
            self._totals.setdefault("system:all", self._format_total({}))
            self._totals.setdefault("system:purchased", self._format_total({}))
            for category in categories:
                self._totals.setdefault(
                    f"category:{category.name}", self._format_total({})
                )
        self.changed.emit()

    @Property("QVariantList", notify=changed)
    def categories(self):
        return self._categories

    @Property("QVariantList", notify=changed)
    def items(self):
        return self._items

    @Property("QVariantMap", notify=changed)
    def totals(self):
        return self._totals

    @Slot(str, result="QVariantMap")
    def fetchProduct(self, url):
        try:
            return {"error": "", **extract_product(url)}
        except ValueError as exc:
            return {"error": str(exc)}
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in {403, 429}:
                logger.warning(
                    "Wishlist product lookup was refused (HTTP %s).",
                    exc.response.status_code,
                )
                return {
                    "error": (
                        "The product site refused automatic lookup. "
                        "Enter the product details manually."
                    )
                }
            logger.warning(
                "Could not fetch wishlist product (HTTP %s).",
                exc.response.status_code,
            )
            return {"error": "Could not read the product page. Check the link and try again."}
        except (httpx.HTTPError, socket.gaierror, TimeoutError, OSError, UnicodeError) as exc:
            logger.warning("Could not fetch wishlist product (%s).", type(exc).__name__)
            return {"error": "Could not read the product page. Check the link and try again."}

    @Slot(str, str, str, str, str, str, result=str)
    def saveItem(self, name, price, currency, photo_url, product_url, category_name):
        try:
            values = self._prepare_item_values(
                name, price, currency, photo_url, product_url
            )
        except ValueError as exc:
            return str(exc)
        try:
            with SessionLocal() as session:
                if session.get(WishlistCategory, category_name) is None:
                    return "Choose an existing category."
                session.add(
                    WishlistItem(
                        **values,
                        category=category_name,
                    )
                )
                session.commit()
        except SQLAlchemyError as exc:
            logger.error("Could not save wishlist item (%s).", type(exc).__name__)
            return "Could not save the wishlist item."
        self._refresh()
        return ""

    @Slot(str, str, str, str, str, str, str, result=str)
    def updateItem(
        self, item_id, name, price, currency, photo_url, product_url, category_name
    ):
        try:
            values = self._prepare_item_values(
                name, price, currency, photo_url, product_url
            )
        except ValueError as exc:
            return str(exc)
        stored_photo = None
        pending_crop = None
        try:
            with SessionLocal() as session:
                item = session.get(WishlistItem, item_id)
                if item is None:
                    return "This wishlist item no longer exists."
                if session.get(WishlistCategory, category_name) is None:
                    return "Choose an existing category."
                old_photo = item.photo_url
                values["photo_url"], stored_photo, pending_crop = (
                    self._prepare_photo_for_item(item_id, values["photo_url"])
                )
                for key, value in values.items():
                    setattr(item, key, value)
                item.category = category_name
                session.commit()
        except (SQLAlchemyError, OSError) as exc:
            if stored_photo is not None:
                self._remove_file(stored_photo)
            logger.error("Could not update wishlist item (%s).", type(exc).__name__)
            return "Could not update the wishlist item."
        if pending_crop is not None:
            self.discardCrop(str(pending_crop))
        if old_photo != values["photo_url"]:
            self._remove_cached_photo(old_photo, item_id)
        self._refresh()
        return ""

    @Slot(str, result=str)
    def deleteItem(self, item_id):
        try:
            with SessionLocal() as session:
                item = session.get(WishlistItem, item_id)
                if item is None:
                    return "This wishlist item no longer exists."
                photo_url = item.photo_url
                session.delete(item)
                session.commit()
        except SQLAlchemyError as exc:
            logger.error("Could not delete wishlist item (%s).", type(exc).__name__)
            return "Could not delete the wishlist item."
        self._remove_cached_photo(photo_url, item_id)
        self._refresh()
        return ""

    @Slot(str, str, result=str)
    def setItemStatus(self, item_id, status):
        if status not in {"unpurchased", "purchased", "preordered"}:
            return "Choose unpurchased, purchased, or pre-ordered."
        try:
            with SessionLocal() as session:
                item = session.get(WishlistItem, item_id)
                if item is None:
                    return "This wishlist item no longer exists."
                item.purchased = status == "purchased"
                item.preordered = status == "preordered"
                session.commit()
        except SQLAlchemyError as exc:
            logger.error("Could not update wishlist item status (%s).", type(exc).__name__)
            return "Could not update the item status."
        self._refresh()
        return ""

    @Slot(str, result=str)
    def cropOutputPath(self, item_id):
        with SessionLocal() as session:
            if session.get(WishlistItem, item_id) is None:
                return ""
        return str(Path(tempfile.gettempdir()) / f"wishlist-crop-{uuid4().hex}.png")

    @Slot(str, result=str)
    def validateCrop(self, crop_path):
        path = self._pending_crop_file(crop_path)
        if path is None or not path.is_file():
            return "The cropped image could not be created."
        return self._validate_crop_file(path)

    @staticmethod
    def _validate_crop_file(path):
        try:
            if path.stat().st_size > 5 * 1024 * 1024:
                return "The cropped image is too large."
            image = QImage(str(path))
        except OSError as exc:
            logger.warning("Could not read cropped wishlist photo (%s).", type(exc).__name__)
            return "The cropped image could not be read."
        if image.isNull() or image.width() > 4096 or image.height() > 4096:
            return "The cropped image is not valid."
        return ""

    @Slot(str)
    def discardCrop(self, crop_path):
        path = self._pending_crop_file(crop_path)
        if path is not None:
            self._remove_file(path)

    @Slot(str, result=str)
    def localFileUrl(self, file_path):
        return QUrl.fromLocalFile(file_path).toString()

    @staticmethod
    def _validate_photo(photo_url):
        if not photo_url:
            raise ValueError("Choose or fetch a product photo.")
        if len(photo_url) > 2000:
            raise ValueError("The photo link is too long.")
        parsed = urlsplit(photo_url)
        if parsed.scheme.lower() == "file":
            path = Path(QUrl(photo_url).toLocalFile())
            if not path.is_file():
                raise ValueError("Choose an existing local photo.")
            return photo_url
        return _web_url(photo_url)

    @classmethod
    def _prepare_item_values(cls, name, price, currency, photo_url, product_url):
        name = name.strip()
        currency = currency.strip().upper() or "USD"
        if not name or len(name) > 200:
            raise ValueError("Enter an item name of up to 200 characters.")
        if len(currency) != 3 or not currency.isalpha():
            raise ValueError("Enter a three-letter currency code.")
        if len(product_url) > 2000:
            raise ValueError("The product link is too long.")
        if len(photo_url) > 2000:
            raise ValueError("The photo link is too long.")
        return {
            "name": name,
            "price_cents": parse_amount(price),
            "currency": currency,
            "photo_url": cls._validate_photo(photo_url),
            "product_url": _web_url(product_url),
        }

    @staticmethod
    def _pending_crop_file(crop_path):
        path = Path(crop_path)
        if (
            path.name.startswith("wishlist-crop-")
            and path.suffix.lower() == ".png"
            and path.parent.resolve() == Path(tempfile.gettempdir()).resolve()
        ):
            return path
        return None

    @classmethod
    def _prepare_photo_for_item(cls, item_id, photo_url):
        pending_crop = cls._pending_crop_file(QUrl(photo_url).toLocalFile())
        if pending_crop is None:
            return photo_url, None, None
        message = cls._validate_crop_file(pending_crop)
        if message:
            raise ValueError(message)
        image_dir = DATA_DIR / "wishlist_images"
        image_dir.mkdir(parents=True, exist_ok=True)
        stored_photo = image_dir / f"{item_id}-{uuid4().hex}.png"
        image = QImage(str(pending_crop))
        if not image.save(str(stored_photo), "PNG"):
            raise OSError("Could not save the cropped image.")
        return QUrl.fromLocalFile(str(stored_photo)).toString(), stored_photo, pending_crop

    @staticmethod
    def _remove_file(path):
        try:
            Path(path).unlink(missing_ok=True)
        except OSError as exc:
            logger.warning("Could not remove wishlist photo (%s).", type(exc).__name__)

    @classmethod
    def _remove_cached_photo(cls, photo_url, item_id):
        if urlsplit(photo_url).scheme.lower() != "file":
            return
        path = Path(QUrl(photo_url).toLocalFile())
        image_dir = (DATA_DIR / "wishlist_images").resolve()
        try:
            resolved = path.resolve()
            if resolved.parent == image_dir and resolved.name.startswith(f"{item_id}-"):
                cls._remove_file(resolved)
        except OSError as exc:
            logger.warning("Could not locate cached wishlist photo (%s).", type(exc).__name__)

    @Slot(str, str, result=str)
    def saveCategory(self, name, color):
        name = name.strip()
        if not name or len(name) > 100:
            return "Enter a category name of up to 100 characters."
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            return "Enter a color in #RRGGBB format."
        try:
            with SessionLocal() as session:
                existing = list(session.scalars(select(WishlistCategory)))
                if any(category.name.casefold() == name.casefold() for category in existing):
                    return "A category with this name already exists."
                session.add(WishlistCategory(name=name, color=color.upper()))
                session.commit()
        except SQLAlchemyError as exc:
            logger.error("Could not save wishlist category (%s).", type(exc).__name__)
            return "Could not save the category."
        self._refresh()
        return ""

    @Slot(str, str, str, result=str)
    def updateCategory(self, old_name, name, color):
        name = name.strip()
        if not name or len(name) > 100:
            return "Enter a category name of up to 100 characters."
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            return "Enter a color in #RRGGBB format."
        if old_name == DEFAULT_CATEGORY and name != DEFAULT_CATEGORY:
            return "The Uncategorized category cannot be renamed."
        try:
            with SessionLocal() as session:
                category = session.get(WishlistCategory, old_name)
                if category is None:
                    return "This category no longer exists."
                existing = list(session.scalars(select(WishlistCategory)))
                if any(
                    item.name.casefold() == name.casefold()
                    and item.name != old_name
                    for item in existing
                ):
                    return "A category with this name already exists."
                if name != old_name:
                    replacement = WishlistCategory(name=name, color=color.upper())
                    session.add(replacement)
                    session.flush()
                    session.execute(
                        update(WishlistItem)
                        .where(WishlistItem.category == old_name)
                        .values(category=name)
                    )
                    session.delete(category)
                else:
                    category.color = color.upper()
                session.commit()
        except SQLAlchemyError as exc:
            logger.error("Could not update wishlist category (%s).", type(exc).__name__)
            return "Could not update the category."
        self._refresh()
        return ""

    @Slot(str, result=str)
    def deleteCategory(self, name):
        if name == DEFAULT_CATEGORY:
            return "The Uncategorized category cannot be deleted."
        try:
            with SessionLocal() as session:
                category = session.get(WishlistCategory, name)
                if category is None:
                    return "This category no longer exists."
                session.execute(
                    update(WishlistItem)
                    .where(WishlistItem.category == name)
                    .values(category=DEFAULT_CATEGORY)
                )
                session.delete(category)
                session.commit()
        except SQLAlchemyError as exc:
            logger.error("Could not delete wishlist category (%s).", type(exc).__name__)
            return "Could not delete the category."
        self._refresh()
        return ""

    @staticmethod
    def _format_total(values):
        if not values:
            return "$0.00"
        return " · ".join(
            money(cents) if currency == "USD" else f"{amount_input(cents)} {currency}"
            for currency, cents in sorted(values.items())
        )
