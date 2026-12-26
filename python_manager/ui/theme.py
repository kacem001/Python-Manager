"""Colours, fonts and the style sheet, for light and dark mode."""
from __future__ import annotations

import os

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication

INK = "#14202e"      # text on the coloured version tiles, the same in both modes
LIGHT = dict(bg="#e4ecf5", panel="#ffffff", ink="#14202e", muted="#4a5d71", line="#cbd8e5", soft="#eff4f9",
             soft2="#e1eaf3", blue="#1f66b0", blue2="#1a5796", on_blue="#ffffff", red="#ad3327", red2="#92291f",
             on_red="#ffffff", green="#16734a", field="#7d90a3")
DARK = dict(bg="#101824", panel="#1a2534", ink="#eef3f9", muted="#a9b9ca", line="#34465c", soft="#233144",
            soft2="#2c3c52", blue="#7ab8f5", blue2="#98c9f9", on_blue="#0d1a29", red="#ff9a8c", red2="#ffb3a8",
            on_red="#2b0d08", green="#74d6a7", field="#71859b")
VERSION = {"3.16": ("#9adfe6", "#bdecf0", "#79cfd8"), "3.15": ("#ffd24a", "#ffe08a", "#f5bd22"),
           "3.14": ("#8fdcb8", "#b2e9cf", "#6fcba2"), "3.13": ("#cdbcf7", "#ded3fb", "#b7a1f1"),
           "3.12": ("#8fc3f5", "#b3d7f9", "#6fb0ee"), "3.11": ("#f7b3d2", "#fbcde2", "#f096c0"),
           "3.10": ("#ffb199", "#ffcab9", "#fb9778"), "3.9": ("#d5dd85", "#e3e9a9", "#c3cd66"),
           "3.8": ("#e3c39b", "#eed7ba", "#d5ae7c")}
GREY = ("#c3cbd4", "#d5dbe1", "#b0bac5")
GOOD, WARN = "#8fdcb8", "#ffd24a"


def tones(short: str) -> tuple[str, str, str]:
    return VERSION.get(short, GREY)


class Theme(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.mode, self.dark, self.c = "system", False, LIGHT

    def start(self, mode: str) -> None:
        folder = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets", "fonts")
        for name in os.listdir(folder):
            if name.endswith(".ttf"):
                QFontDatabase.addApplicationFont(os.path.join(folder, name))
        QGuiApplication.styleHints().colorSchemeChanged.connect(self._system_changed)
        self.set(mode)

    def set(self, mode: str) -> None:
        self.mode = mode
        scheme = {"light": Qt.ColorScheme.Light, "dark": Qt.ColorScheme.Dark}.get(mode, Qt.ColorScheme.Unknown)
        QGuiApplication.styleHints().setColorScheme(scheme)   # also colours the title bar
        self._apply()

    def _system_changed(self, *_):
        if self.mode == "system":
            self._apply()

    def _apply(self) -> None:
        self.dark = self.mode == "dark" or (
            self.mode == "system" and QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark)
        self.c = DARK if self.dark else LIGHT
        app = QGuiApplication.instance()
        app.setFont(font(10.5))
        app.setStyleSheet(sheet(self.c))
        self.changed.emit()


theme = Theme()


def font(points: float, weight: int = 400, title: bool = False) -> QFont:
    f = QFont(["Bricolage Grotesque" if title else "Figtree", "Segoe UI"])
    f.setPointSizeF(points)
    f.setWeight(QFont.Weight(weight))
    return f


def sheet(c: dict) -> str:
    return f"""
* {{ outline: none; }}
QWidget {{ color: {c['ink']}; }}
QMainWindow, #root {{ background: {c['bg']}; }}
#panel {{ background: {c['panel']}; border-radius: 18px; }}
#card {{ background: {c['panel']}; border-radius: 20px; }}
#soft {{ background: {c['soft']}; border-radius: 14px; }}
QScrollArea, #plain {{ background: transparent; border: 0; }}
QLabel {{ background: transparent; }}
QLabel[role="muted"] {{ color: {c['muted']}; }}
QLabel[role="bad"] {{ color: {c['red']}; }}
QToolTip {{ background: {INK}; color: #ffffff; border: 0; padding: 6px 9px; }}
QPushButton {{ min-height: 40px; border: 1px solid {c['line']}; border-radius: 10px; padding: 0 14px;
  background: {c['panel']}; font-weight: 600; }}
QPushButton:hover {{ background: {c['soft']}; }}
QPushButton:pressed {{ background: {c['soft2']}; }}
QPushButton:focus {{ border: 2px solid #ff9d1c; padding: 0 13px; }}
QPushButton:disabled {{ color: {c['field']}; border-color: {c['line']}; background: {c['panel']}; }}
QPushButton[kind="primary"] {{ background: {c['blue']}; border-color: {c['blue']}; color: {c['on_blue']}; }}
QPushButton[kind="primary"]:hover {{ background: {c['blue2']}; }}
QPushButton[kind="danger"] {{ background: {c['red']}; border-color: {c['red']}; color: {c['on_red']}; }}
QPushButton[kind="danger"]:hover {{ background: {c['red2']}; }}
QPushButton[kind="outline"] {{ color: {c['red']}; border-color: {c['red']}; }}
QPushButton[kind="primary"]:disabled {{ background: {c['soft2']}; border-color: {c['soft2']}; color: {c['muted']}; }}
QPushButton[kind="outline"]:disabled {{ color: {c['field']}; border-color: {c['line']}; }}
QPushButton[kind="soft"] {{ background: {c['soft']}; border-color: {c['soft']}; }}
QPushButton[kind="soft"]:hover {{ background: {c['soft2']}; }}
QPushButton[kind="nav"] {{ min-height: 46px; border: 0; border-radius: 12px; padding: 0 14px; text-align: left; background: transparent; }}
QPushButton[kind="nav"]:hover {{ background: {c['soft2'] if c is LIGHT else c['soft']}; }}
QPushButton[kind="nav"]:checked {{ background: {c['blue']}; color: {c['on_blue']}; }}
QPushButton[kind="nav"]:focus {{ border: 2px solid #ff9d1c; padding: 0 12px; }}
QPushButton[kind="tool"] {{ min-width: 40px; max-width: 40px; padding: 0; }}
QPushButton[kind="tool"]:checked {{ background: {c['soft2']}; border-color: {c['field']}; }}
QLineEdit {{ min-height: 40px; border: 1px solid {c['field']}; border-radius: 10px; padding: 0 12px;
  background: {c['panel']}; selection-background-color: {c['blue']}; selection-color: {c['on_blue']}; }}
QLineEdit:focus {{ border: 2px solid {c['blue']}; padding: 0 11px; }}
QCheckBox {{ spacing: 11px; background: transparent; }}
QCheckBox::indicator {{ width: 20px; height: 20px; border: 2px solid {c['field']}; border-radius: 6px; background: {c['panel']}; }}
QCheckBox::indicator:checked {{ background: {c['blue']}; border-color: {c['blue']}; image: url("{check_file(c)}"); }}
QCheckBox:focus {{ text-decoration: underline; }}
QProgressBar {{ min-height: 10px; max-height: 10px; border: 0; border-radius: 5px; background: {c['soft2']}; }}
QProgressBar::chunk {{ border-radius: 5px; background: {c['blue']}; }}
QTableWidget, QHeaderView, QLineEdit, QPushButton {{ font-family: Figtree, "Segoe UI"; font-size: 10.5pt; }}
QTableWidget {{ background: {c['panel']}; alternate-background-color: {c['soft']}; border: 1px solid {c['line']};
  border-radius: 12px; gridline-color: transparent; selection-background-color: {c['blue']}; selection-color: {c['on_blue']}; }}
QTableWidget::item {{ padding: 0 10px; border: 0; }}
QHeaderView::section {{ background: {c['panel']}; color: {c['muted']}; border: 0; border-bottom: 1px solid {c['line']};
  padding: 8px 10px; font-weight: 600; }}
QHeaderView {{ background: transparent; }}
QScrollBar:vertical {{ width: 11px; background: transparent; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {c['line']}; border-radius: 3px; min-height: 36px; }}
QScrollBar::handle:vertical:hover {{ background: {c['field']}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ height: 0; background: transparent; }}
"""


def check_file(c: dict) -> str:
    """Qt style sheets need the tick as a file."""
    import tempfile

    from .icons import pixmap
    path = os.path.join(tempfile.gettempdir(), f"python-manager-tick-{c['on_blue'][1:]}.png")
    if not os.path.exists(path):
        pixmap("check", c["on_blue"], 16, 2).save(path)
    return path.replace("\\", "/")
