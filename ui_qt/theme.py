QSS = """
QWidget { background: #0f121a; color: #d7deec; font-size: 12px; }
QMainWindow::separator { background: #1c2333; width: 2px; height: 2px; }

QTableView {
    background: #131823; alternate-background-color: #161c29;
    gridline-color: #1e2637; selection-background-color: #2b3a55;
    selection-color: #eaf0ff; border: 1px solid #1e2637;
}
QHeaderView::section {
    background: #1a2130; color: #9fb0cc; border: 0; padding: 4px 6px;
}
QTableCornerButton::section { background: #1a2130; border: 0; }

QPushButton {
    background: #1f2940; border: 1px solid #2c3a57;
    padding: 5px 10px; border-radius: 4px;
}
QPushButton:hover { background: #27344f; }
QPushButton:pressed { background: #182135; }
QPushButton:disabled { color: #5a6579; background: #161c29; border-color: #1c2333; }

QToolBar { background: #121722; border: 0; spacing: 6px; padding: 4px; }
QComboBox, QLineEdit {
    background: #161c29; border: 1px solid #2c3a57;
    padding: 3px 6px; border-radius: 3px;
}
QComboBox QAbstractItemView { background: #161c29; selection-background-color: #2b3a55; }

QTabWidget::pane { border: 1px solid #1e2637; }
QTabBar::tab { background: #161c29; padding: 5px 12px; border: 1px solid #1e2637; }
QTabBar::tab:selected { background: #202a3d; color: #eaf0ff; }

QLabel#status {
    background: #121722; padding: 8px 10px; border-radius: 4px;
    font-family: monospace; font-size: 12px; color: #c8d4ea;
}
QPlainTextEdit {
    background: #0c1018; border: 1px solid #1e2637;
    font-family: monospace; font-size: 11px; color: #aab7cf;
}
QGroupBox {
    border: 1px solid #1e2637; margin-top: 8px; padding-top: 6px;
}
QGroupBox::title { subcontrol-origin: margin; left: 10px; color: #7fa8ff; }

QSplitter::handle { background: #1c2333; }
QMenuBar { background: #121722; }
QMenuBar::item:selected { background: #222c42; }
QMenu { background: #161c29; border: 1px solid #2c3a57; }
QMenu::item:selected { background: #2b3a55; }
QStatusBar { background: #121722; color: #7f8dab; }
"""
