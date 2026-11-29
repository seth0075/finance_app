import sys
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

from finance_app.core.database import initialize_database
from finance_app.features.calendar.viewmodel import CalendarViewModel
from finance_app.features.finances.viewmodel import FinanceViewModel
from finance_app.features.tasks.viewmodel import TaskViewModel
from finance_app.features.wishlist.viewmodel import WishlistViewModel
from finance_app.integrations.google_calendar.viewmodel import GoogleCalendarViewModel
from finance_app.integrations.plaid.viewmodel import PlaidViewModel


def main():
    app = QGuiApplication(sys.argv)

    initialize_database()

    engine = QQmlApplicationEngine()

    task_viewmodel = TaskViewModel()
    calendar_viewmodel = CalendarViewModel()
    google_viewmodel = GoogleCalendarViewModel()
    finance_viewmodel = FinanceViewModel()
    wishlist_viewmodel = WishlistViewModel()
    plaid_viewmodel = PlaidViewModel(finance_viewmodel)
    google_viewmodel.cacheChanged.connect(calendar_viewmodel._refresh)

    engine.setInitialProperties({
        "taskViewModel": task_viewmodel,
        "calendarViewModel": calendar_viewmodel,
        "googleViewModel": google_viewmodel,
        "financeViewModel": finance_viewmodel,
        "wishlistViewModel": wishlist_viewmodel,
        "plaidViewModel": plaid_viewmodel,
    })

    qml_file = Path(__file__).parent / "ui" / "Main.qml"

    engine.load(QUrl.fromLocalFile(str(qml_file)))

    if not engine.rootObjects():
        sys.exit(1)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
