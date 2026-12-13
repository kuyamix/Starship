import sys

from PySide6.QtWidgets import QApplication

from .theme import QSS
from .main_window import MainWindow


def run(game):
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("Star Freighter")
    app.setStyleSheet(QSS)
    window = MainWindow(game)
    window.show()
    return app.exec()
