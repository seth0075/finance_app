import socket
from pathlib import Path

import httpx
import pytest
from PySide6.QtCore import QUrl
from PySide6.QtGui import QColor, QImage
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from finance_app.core.database import Base
from finance_app.features.wishlist import product_metadata
from finance_app.features.wishlist import viewmodel as wishlist_module


def test_extract_product_metadata_from_json_ld(monkeypatch):
    page = """
    <html><head><meta property="og:title" content="A useful item"></head>
    <body><script type="application/ld+json">
    {"@type":"Product","name":"JSON name","image":{"url":"/images/item.jpg"},
     "offers":{"price":"19.95","priceCurrency":"CAD"}}
    </script></body></html>
    """
    monkeypatch.setattr(
        product_metadata,
        "_read_page",
        lambda url: (page, "https://shop.example/item"),
    )

    details = product_metadata.extract_product("https://shop.example/item")

    assert details == {
        "name": "A useful item",
        "price": "19.95",
        "currency": "CAD",
        "photoUrl": "https://shop.example/images/item.jpg",
        "productUrl": "https://shop.example/item",
    }


def test_extract_amazon_product_metadata(monkeypatch):
    page = """
    <html><head><meta property="og:title" content="Amazon.com"></head>
    <body>
      <h1 id="productTitle">A useful Amazon item</h1>
      <div id="priceToPay"><span class="a-offscreen">$1,299.99</span></div>
      <img id="landingImage" data-old-hires="https://images.example/item.jpg">
    </body></html>
    """
    monkeypatch.setattr(
        product_metadata,
        "_read_page",
        lambda url: (page, "https://www.amazon.com/dp/B000000000"),
    )

    details = product_metadata.extract_product("https://www.amazon.com/dp/B000000000")

    assert details == {
        "name": "A useful Amazon item",
        "price": "1299.99",
        "currency": "USD",
        "photoUrl": "https://images.example/item.jpg",
        "productUrl": "https://www.amazon.com/dp/B000000000",
    }


def test_amazon_lookup_reports_when_no_product_data_is_returned(monkeypatch):
    page = """
    <html><title>Amazon.com</title>
    <body>Click the button below to continue shopping</body></html>
    """
    monkeypatch.setattr(
        product_metadata,
        "_read_page",
        lambda url: (page, "https://www.amazon.com/dp/B000000000"),
    )

    with pytest.raises(ValueError, match="Amazon did not return product details"):
        product_metadata.extract_product("https://www.amazon.com/dp/B000000000")


def test_extract_ebay_product_metadata(monkeypatch):
    page = """
    <html><head><title>eBay</title></head><body>
      <h1 id="itemTitle">Details about  A collectible item</h1>
      <div id="prcIsum">$1,299.99</div>
      <img id="icImg" src="https://i.ebayimg.com/item.jpg">
    </body></html>
    """
    monkeypatch.setattr(
        product_metadata,
        "_read_page",
        lambda url: (page, "https://www.ebay.com/itm/168413100932"),
    )

    details = product_metadata.extract_product("https://www.ebay.com/itm/168413100932")

    assert details == {
        "name": "A collectible item",
        "price": "1299.99",
        "currency": "USD",
        "photoUrl": "https://i.ebayimg.com/item.jpg",
        "productUrl": "https://www.ebay.com/itm/168413100932",
    }


def test_amiami_lookup_reports_when_page_has_no_product_data(monkeypatch):
    page = """
    <html><head><title>AmiAmi [Character &amp; Hobby Shop]</title></head>
    <body><script id="__NUXT_DATA__">{"serverRendered":true}</script></body></html>
    """
    monkeypatch.setattr(
        product_metadata,
        "_read_page",
        lambda url: (page, "https://www.amiami.com/eng/detail/?gcode=GOODS-04887315"),
    )

    with pytest.raises(ValueError, match="AmiAmi did not return product details"):
        product_metadata.extract_product(
            "https://www.amiami.com/eng/detail/?gcode=GOODS-04887315"
        )


def test_fetch_product_reports_when_site_refuses_automatic_lookup(monkeypatch):
    database = create_engine("sqlite://")
    Base.metadata.create_all(database)
    monkeypatch.setattr(
        wishlist_module, "SessionLocal", sessionmaker(bind=database)
    )
    viewmodel = wishlist_module.WishlistViewModel()
    request = httpx.Request("GET", "https://www.ebay.com/itm/168413100932")
    response = httpx.Response(403, request=request)

    def refuse_lookup(url):
        raise httpx.HTTPStatusError("Forbidden", request=request, response=response)

    monkeypatch.setattr(wishlist_module, "extract_product", refuse_lookup)

    assert viewmodel.fetchProduct(request.url.__str__()) == {
        "error": (
            "The product site refused automatic lookup. "
            "Enter the product details manually."
        )
    }


def test_product_fetch_rejects_private_addresses(monkeypatch):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *args, **kwargs: [
            (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("127.0.0.1", 443))
        ],
    )

    with pytest.raises(ValueError, match="public website"):
        product_metadata._public_web_url("https://shop.example/item")


def test_wishlist_persists_items_and_colored_categories(monkeypatch, tmp_path):
    database = create_engine("sqlite://")
    Base.metadata.create_all(database)
    monkeypatch.setattr(
        wishlist_module, "SessionLocal", sessionmaker(bind=database)
    )
    viewmodel = wishlist_module.WishlistViewModel()
    photo = tmp_path / "photo.jpg"
    photo.write_bytes(b"photo")

    assert viewmodel.saveCategory("Reading", "#AABBCC") == ""
    assert viewmodel.saveItem(
        "Useful item",
        "19.95",
        "CAD",
        QUrl.fromLocalFile(str(photo)).toString(),
        "https://shop.example/item",
        "Reading",
    ) == ""
    assert viewmodel.categories == [
        {"name": "Reading", "color": "#AABBCC"},
        {"name": "Uncategorized", "color": "#7395F5"},
    ]
    assert viewmodel.items[0]["name"] == "Useful item"
    assert viewmodel.items[0]["price"] == "19.95"
    assert viewmodel.items[0]["priceLabel"] == "19.95 CAD"
    assert viewmodel.items[0]["category"] == "Reading"


def test_wishlist_requires_a_photo_and_valid_amount(monkeypatch):
    database = create_engine("sqlite://")
    Base.metadata.create_all(database)
    monkeypatch.setattr(
        wishlist_module, "SessionLocal", sessionmaker(bind=database)
    )
    viewmodel = wishlist_module.WishlistViewModel()

    error = viewmodel.saveItem(
        "Useful item",
        "not a price",
        "USD",
        "",
        "https://shop.example/item",
        "Uncategorized",
    )

    assert "amount" in error
    error = viewmodel.saveItem(
        "Useful item",
        "5.00",
        "USD",
        "",
        "https://shop.example/item",
        "Uncategorized",
    )
    assert "photo" in error
    assert viewmodel.items == []


def test_wishlist_item_can_be_updated_cropped_and_deleted(
    monkeypatch, tmp_path
):
    database = create_engine("sqlite://")
    Base.metadata.create_all(database)
    monkeypatch.setattr(
        wishlist_module, "SessionLocal", sessionmaker(bind=database)
    )
    monkeypatch.setattr(wishlist_module, "DATA_DIR", tmp_path / "appdata")
    viewmodel = wishlist_module.WishlistViewModel()
    photo = tmp_path / "original.jpg"
    photo.write_bytes(b"photo")
    assert viewmodel.saveItem(
        "Original", "10.00", "USD", QUrl.fromLocalFile(str(photo)).toString(),
        "https://shop.example/item", "Uncategorized",
    ) == ""
    item_id = viewmodel.items[0]["id"]

    crop_path = Path(viewmodel.cropOutputPath(item_id))
    cropped = QImage(32, 32, QImage.Format.Format_ARGB32)
    cropped.fill(QColor("blue"))
    assert cropped.save(str(crop_path))
    assert viewmodel.validateCrop(str(crop_path)) == ""
    crop_url = viewmodel.localFileUrl(str(crop_path))

    assert viewmodel.updateItem(
        item_id, "Updated", "12.50", "CAD", crop_url,
        "https://shop.example/updated", "Uncategorized",
    ) == ""
    assert viewmodel.items[0]["name"] == "Updated"
    assert viewmodel.items[0]["priceLabel"] == "12.50 CAD"
    saved_photo = Path(QUrl(viewmodel.items[0]["photoUrl"]).toLocalFile())
    assert saved_photo.is_file()
    assert not crop_path.exists()

    assert viewmodel.deleteItem(item_id) == ""
    assert viewmodel.items == []
    assert not saved_photo.exists()


def test_category_management_purchase_status_and_totals(monkeypatch, tmp_path):
    database = create_engine("sqlite://")
    Base.metadata.create_all(database)
    monkeypatch.setattr(
        wishlist_module, "SessionLocal", sessionmaker(bind=database)
    )
    viewmodel = wishlist_module.WishlistViewModel()
    photo = tmp_path / "photo.jpg"
    photo.write_bytes(b"photo")
    photo_url = QUrl.fromLocalFile(str(photo)).toString()
    assert viewmodel.saveCategory("Reading", "#AABBCC") == ""
    assert viewmodel.saveItem(
        "Book", "10.00", "USD", photo_url, "https://shop.example/book", "Reading"
    ) == ""
    item_id = viewmodel.items[0]["id"]

    assert viewmodel.totals["system:all"] == "$10.00"
    assert viewmodel.totals["category:Reading"] == "$10.00"
    assert viewmodel.setItemStatus(item_id, "preordered") == ""
    assert viewmodel.items[0]["preordered"] is True
    assert viewmodel.setItemStatus(item_id, "purchased") == ""
    assert viewmodel.items[0]["purchased"] is True
    assert viewmodel.items[0]["preordered"] is False
    assert viewmodel.items[0]["category"] == "Reading"
    assert viewmodel.totals["system:all"] == "$0.00"
    assert viewmodel.totals["system:purchased"] == "$10.00"
    assert viewmodel.setItemStatus(item_id, "preordered") == ""
    assert viewmodel.items[0]["purchased"] is False
    assert viewmodel.items[0]["preordered"] is True
    assert viewmodel.setItemStatus(item_id, "unpurchased") == ""
    assert viewmodel.items[0]["purchased"] is False
    assert viewmodel.items[0]["preordered"] is False
    assert viewmodel.setItemStatus(item_id, "purchased") == ""

    assert viewmodel.updateCategory("Reading", "Books", "#123456") == ""
    assert viewmodel.items[0]["category"] == "Books"
    assert viewmodel.items[0]["purchased"] is True
    assert viewmodel.categories[0] == {"name": "Books", "color": "#123456"}
    assert viewmodel.deleteCategory("Books") == ""
    assert viewmodel.items[0]["category"] == "Uncategorized"
    assert viewmodel.items[0]["purchased"] is True
    assert viewmodel.setItemStatus(item_id, "unpurchased") == ""
    assert viewmodel.items[0]["purchased"] is False
    assert viewmodel.items[0]["category"] == "Uncategorized"
    assert viewmodel.totals["system:all"] == "$10.00"
