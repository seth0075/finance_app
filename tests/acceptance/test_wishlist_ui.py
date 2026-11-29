from datetime import UTC, datetime
from pathlib import Path

from PySide6.QtCore import QObject, QUrl
from PySide6.QtGui import QColor, QGuiApplication, QImage
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow
from PySide6.QtTest import QTest
from shiboken6 import getCppPointer, wrapInstance
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from finance_app.core.database import Base
from finance_app.features.wishlist import viewmodel as wishlist_module
from finance_app.features.wishlist.models import WishlistItem
from tests.acceptance.ui_helpers import click, find_item, find_items


def test_wishlist_grid_and_category_tabs(monkeypatch, tmp_path):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    _app = QGuiApplication.instance() or QGuiApplication([])
    database = create_engine("sqlite://")
    Base.metadata.create_all(database)
    monkeypatch.setattr(
        wishlist_module, "SessionLocal", sessionmaker(bind=database)
    )
    monkeypatch.setattr(wishlist_module, "DATA_DIR", tmp_path / "appdata")
    wishlist = wishlist_module.WishlistViewModel()
    assert wishlist.saveCategory("Reading", "#AABBCC") == ""
    photo = tmp_path / "photo.png"
    image = QImage(2, 2, QImage.Format.Format_ARGB32)
    image.fill(QColor("red"))
    assert image.save(str(photo))
    photo_url = QUrl.fromLocalFile(str(photo)).toString()
    for name, price, category in (
        ("Book", "15.00", "Reading"),
        ("Notebook", "12.00", "Uncategorized"),
    ):
        assert wishlist.saveItem(
            name, price, "USD", photo_url, "https://shop.example/item", category
        ) == ""
    item_ids = {item["name"]: item["id"] for item in wishlist.items}
    with wishlist_module.SessionLocal() as session:
        session.get(WishlistItem, item_ids["Book"]).created_at = datetime(
            2025, 1, 1, tzinfo=UTC
        )
        session.get(WishlistItem, item_ids["Notebook"]).created_at = datetime(
            2025, 1, 2, tzinfo=UTC
        )
        session.commit()
    wishlist._refresh()

    engine = QQmlApplicationEngine()
    warnings = []
    engine.warnings.connect(
        lambda errors: warnings.extend(error.toString() for error in errors)
    )
    task_viewmodel = QObject()
    calendar_viewmodel = QObject()
    engine.setInitialProperties(
        {
            "taskViewModel": task_viewmodel,
            "calendarViewModel": calendar_viewmodel,
            "wishlistViewModel": wishlist,
        }
    )
    qml_file = Path(__file__).parents[2] / "src" / "finance_app" / "ui" / "Main.qml"
    engine.load(QUrl.fromLocalFile(str(qml_file)))
    assert engine.rootObjects(), "\n".join(warnings)
    window = wrapInstance(getCppPointer(engine.rootObjects()[0])[0], QQuickWindow)
    window.resize(1000, 720)
    window.setProperty("currentPage", "Wishlist")
    QTest.qWait(150)

    grid = find_item(window.contentItem(), "wishlistItemGrid")
    assert grid is not None
    assert grid.property("count") == 2
    newest_card = find_item(
        window.contentItem(), "wishlistCard" + item_ids["Notebook"], visible=True
    )
    oldest_card = find_item(
        window.contentItem(), "wishlistCard" + item_ids["Book"], visible=True
    )
    assert newest_card is not None and oldest_card is not None
    assert newest_card.x() < oldest_card.x()
    sort_order = find_item(window.contentItem(), "wishlistSortOrder")
    assert sort_order is not None

    def select_sort(label):
        click(window, sort_order)
        QTest.qWait(50)
        option = next(
            option for option in find_items(window.contentItem(), "comboOptionText")
            if option.property("text") == label
        )
        click(window, option)
        QTest.qWait(50)

    def assert_card_order(first_name, second_name):
        first_card = find_item(
            window.contentItem(), "wishlistCard" + item_ids[first_name], visible=True
        )
        second_card = find_item(
            window.contentItem(), "wishlistCard" + item_ids[second_name], visible=True
        )
        assert first_card is not None and second_card is not None
        assert first_card.x() < second_card.x()

    select_sort("Oldest added")
    assert_card_order("Book", "Notebook")
    select_sort("Name (A-Z)")
    assert_card_order("Book", "Notebook")
    select_sort("Price low-high (by currency)")
    assert_card_order("Notebook", "Book")
    select_sort("Price high-low (by currency)")
    assert_card_order("Book", "Notebook")
    select_sort("Recently added")
    assert_card_order("Notebook", "Book")
    total = find_item(window.contentItem(), "wishlistTotal")
    assert total is not None and total.property("text") == "Total: $27.00"
    reading_tab = find_item(window.contentItem(), "wishlistCategoryTab1")
    assert reading_tab is not None
    click(window, reading_tab)
    QTest.qWait(50)
    assert grid.property("count") == 1
    assert total.property("text") == "Total: $15.00"

    item_id = wishlist.items[0]["id"]
    edit = find_item(window.contentItem(), "wishlistEditItem" + item_id)
    assert edit is not None
    click(window, edit)
    category_select = find_item(window.contentItem(), "wishlistItemCategory")
    assert category_select is not None
    click(window, category_select)
    QTest.qWait(50)
    category_popup_background = find_item(
        window.contentItem(), "themedComboBoxPopupBackground", visible=True
    )
    assert category_popup_background is not None
    assert category_popup_background.property("color") == QColor("#191C23")
    category_option_text = find_item(
        window.contentItem(), "comboOptionText", visible=True
    )
    assert category_option_text is not None
    assert category_option_text.property("color") == QColor("#E8EAF0")
    click(window, category_select)
    crop = find_item(window.contentItem(), "wishlistCropPhoto")
    assert crop is not None
    click(window, crop)
    QTest.qWait(150)
    apply_crop = find_item(window.contentItem(), "wishlistApplyCrop")
    assert apply_crop is not None and apply_crop.property("enabled")
    click(window, apply_crop)
    QTest.qWait(250)

    photo_input = find_item(window.contentItem(), "wishlistPhotoLink")
    assert photo_input is not None and photo_input.property("text").startswith("file:")
    name_input = find_item(window.contentItem(), "wishlistItemName")
    assert name_input is not None
    name_input.setProperty("text", "Edited book")
    price_input = find_item(window.contentItem(), "wishlistItemPrice")
    assert price_input is not None
    price_input.setProperty("text", "12.50")
    currency_input = find_item(window.contentItem(), "wishlistItemCurrency")
    assert currency_input is not None
    currency_input.setProperty("text", "CAD")
    save = find_item(window.contentItem(), "wishlistSaveItem")
    assert save is not None
    click(window, save)
    QTest.qWait(50)
    assert wishlist.items[0]["name"] == "Edited book"
    assert total.property("text") == "Total: 12.50 CAD"
    saved_photo = Path(QUrl(wishlist.items[0]["photoUrl"]).toLocalFile())
    assert saved_photo.is_file()

    def select_item_status(label):
        status_select = find_item(
            window.contentItem(), "wishlistItemStatus" + item_id
        )
        assert status_select is not None
        click(window, status_select)
        QTest.qWait(50)
        option = next(
            option for option in find_items(window.contentItem(), "comboOptionText")
            if option.property("text") == label
        )
        click(window, option)
        QTest.qWait(50)

    select_item_status("Pre-ordered")
    assert wishlist.items[0]["preordered"] is True
    assert find_item(window.contentItem(), "wishlistPreorderIndicator") is not None
    select_item_status("Purchased")
    assert wishlist.items[0]["purchased"] is True
    assert wishlist.items[0]["preordered"] is False
    assert wishlist.items[0]["category"] == "Reading"
    assert grid.property("count") == 1
    assert total.property("text") == "Total: 12.50 CAD"
    select_item_status("Pre-ordered")
    assert wishlist.items[0]["purchased"] is False
    assert wishlist.items[0]["preordered"] is True
    assert wishlist.items[0]["category"] == "Reading"
    select_item_status("Unpurchased")
    assert wishlist.items[0]["purchased"] is False
    assert wishlist.items[0]["preordered"] is False
    assert wishlist.items[0]["category"] == "Reading"
    assert grid.property("count") == 1

    manage = find_item(window.contentItem(), "wishlistManageCategories")
    assert manage is not None
    click(window, manage)
    manager_background = find_item(
        window.contentItem(), "wishlistCategoryManagerBackground", visible=True
    )
    assert manager_background is not None
    assert manager_background.property("color") == QColor("#20232B")
    category_row_surface = find_item(
        window.contentItem(), "wishlistCategoryRowSurface", visible=True
    )
    assert category_row_surface is not None
    assert category_row_surface.property("color") == QColor("#191C23")
    edit_category = find_item(window.contentItem(), "wishlistEditCategoryReading")
    assert edit_category is not None
    click(window, edit_category)
    category_name = find_item(window.contentItem(), "wishlistCategoryName")
    assert category_name is not None
    category_name.setProperty("text", "Books")
    save_category = find_item(window.contentItem(), "wishlistSaveCategory")
    assert save_category is not None
    click(window, save_category)
    assert wishlist.items[0]["category"] == "Books"
    delete_category = find_item(window.contentItem(), "wishlistDeleteCategoryBooks")
    assert delete_category is not None
    click(window, delete_category)
    confirm_category = find_item(window.contentItem(), "wishlistConfirmCategoryDelete")
    assert confirm_category is not None
    click(window, confirm_category)
    assert wishlist.items[0]["category"] == "Uncategorized"

    delete = find_item(window.contentItem(), "wishlistDeleteItem" + item_id)
    assert delete is not None
    click(window, delete)
    confirm = find_item(window.contentItem(), "wishlistConfirmDelete")
    assert confirm is not None
    click(window, confirm)
    QTest.qWait(50)
    assert len(wishlist.items) == 1
    assert wishlist.items[0]["name"] == "Notebook"
    assert not saved_photo.exists()

    for index in range(12):
        assert wishlist.saveItem(
            f"Scroll item {index}",
            "1.00",
            "USD",
            photo_url,
            "https://shop.example/item",
            "Uncategorized",
        ) == ""
    all_tab = find_item(window.contentItem(), "wishlistCategoryTab0")
    assert all_tab is not None
    click(window, all_tab)
    QTest.qWait(50)
    grid.setProperty("contentY", 322)
    QTest.qWait(50)
    scroll_position = grid.property("contentY")
    assert scroll_position > 0
    newest_items = sorted(
        wishlist.items, key=lambda item: item["createdAt"], reverse=True
    )
    scroll_item_id = newest_items[3]["id"]
    scroll_status = find_item(
        window.contentItem(), "wishlistItemStatus" + scroll_item_id, visible=True
    )
    assert scroll_status is not None
    click(window, scroll_status)
    QTest.qWait(50)
    preorder_option = next(
        option for option in find_items(window.contentItem(), "comboOptionText")
        if option.property("text") == "Pre-ordered"
    )
    click(window, preorder_option)
    QTest.qWait(100)
    assert grid.property("contentY") == scroll_position
    assert next(item for item in wishlist.items if item["id"] == scroll_item_id)[
        "preordered"
    ]
    assert not warnings, "\n".join(warnings)
