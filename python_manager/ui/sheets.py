"""Pop-up sheets drawn inside the window: install, uninstall, confirm, how-to and settings."""
from __future__ import annotations

import os

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainter
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QHBoxLayout, QLineEdit, QProgressBar, QScrollArea, QVBoxLayout,
                               QWidget)

from .. import __version__
from ..core import releases
from ..core.files import human
from . import icons
from .theme import GOOD, GREY, font, theme, tones
from .widgets import Btn, Flow, IconLabel, Tile, VersionCard, box, clear, draw, label


class Sheet(QWidget):
    width_ = 640

    def __init__(self, win, title):
        super().__init__(win.base)
        self.win, self.locked = win, False
        self.back_to = win.focusWidget()
        self.card = box("card")
        self.area = QScrollArea(self)       # tall sheets scroll in a small window
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.area.viewport().setAutoFillBackground(False)
        self.area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.area.setWidget(self.card)
        self.col = QVBoxLayout(self.card)
        self.col.setContentsMargins(28, 24, 28, 24)
        self.col.setSpacing(16)
        head = QHBoxLayout()
        self.title = label(title, 19, 800, True, wrap=True)
        self.x = Btn("", "x", "tool", "Close (Esc)", self.close_)
        head.addWidget(self.title, 1)
        head.addWidget(self.x, 0, Qt.AlignmentFlag.AlignTop)
        self.col.addLayout(head)
        self.setAccessibleName(title)
        self.fitting = False
        win.base.installEventFilter(self)
        self.card.installEventFilter(self)

    def open(self):
        if self.win.sheet:
            self.win.sheet.close_()
        self.win.sheet = self
        self.win.root.setEnabled(False)     # keeps Tab and clicks inside the sheet
        self.fit()
        self.show()
        self.raise_()
        self.win.bar.raise_()
        return self

    def close_(self):
        if self.locked:
            return
        self.win.base.removeEventFilter(self)
        if self.win.sheet is self:
            self.win.sheet = None
            self.win.root.setEnabled(True)
            if self.back_to:
                try:
                    self.back_to.setFocus()
                except RuntimeError:
                    pass
        self.hide()
        self.deleteLater()

    def fit(self):
        self.fitting = True
        self.setGeometry(self.win.base.rect())
        for w in self.card.findChildren(QWidget):   # Qt leaves out widgets that were only just added
            if w.isHidden() and not w.isWindow() and not w.testAttribute(Qt.WidgetAttribute.WA_WState_ExplicitShowHide):
                w.show()
        w = min(self.width_, self.width() - 40)
        lay = self.card.layout()
        lay.activate()
        h = max(lay.totalHeightForWidth(w) if lay.hasHeightForWidth() else 0, lay.totalMinimumSize().height())
        room = min(h, self.height() - 30)
        self.card.setFixedSize(w, h)
        self.area.setGeometry((self.width() - w) // 2, max(15, (self.height() - room) // 2), w + (10 if h > room else 0), room)
        self.fitting = False

    def eventFilter(self, obj, e):
        if obj is self.card:
            if e.type() == QEvent.Type.LayoutRequest and not self.fitting:    # its content changed
                QTimer.singleShot(0, self, self.fit)
        elif e.type() == QEvent.Type.Resize:
            self.fit()
        return False

    def paintEvent(self, _):
        QPainter(self).fillRect(self.rect(), QColor(8, 14, 22, 150))

    def mousePressEvent(self, e):
        if not self.area.geometry().contains(e.position().toPoint()):
            self.close_()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.close_()
        else:
            super().keyPressEvent(e)

    def buttons(self, *btns):
        row = QHBoxLayout()
        row.setSpacing(10)
        row.addStretch(1)
        for b in btns:
            row.addWidget(b)
        self.col.addLayout(row)
        return row


class Confirm(Sheet):
    def __init__(self, win, title, text, action, go, icon="trash", kind="danger", keep="Keep it"):
        super().__init__(win, title)
        self.width_ = 540
        self.col.addWidget(label(text, 11, wrap=True))
        no = Btn(keep, click=self.close_)
        self.buttons(no, Btn(action, icon, kind, click=lambda: (self.close_(), go())))
        no.setFocus()


class Steps(QWidget):
    """Download, install, delete the installer."""

    def __init__(self):
        super().__init__()
        self.step = 0
        self.setFixedHeight(120)

    def set(self, n):
        self.step = max(self.step, n)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c, w = theme.c, self.width() / 3
        for i, (name, icon) in enumerate((("Download", "down"), ("Install", "box"), ("Delete installer", "trash"))):
            bg, fg = (GOOD, "#14202e") if i < self.step else (c["blue"], c["on_blue"]) if i == self.step else (c["soft"], c["muted"])
            x = w * i + w / 2 - 34
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(bg))
            p.drawRoundedRect(x, 4, 68, 68, 21, 21)
            icons.paint(p, "check" if i < self.step else icon, fg, x + 19, 23, 30)
            draw(p, name, font(10.5, 600), c["ink"], w * i, 84, w, Qt.AlignmentFlag.AlignHCenter)


class Install(Sheet):
    def __init__(self, win, query=""):
        super().__init__(win, "Install a version")
        self.width_ = 700
        self.find = QLineEdit(query)
        self.find.setPlaceholderText("3.15, 3.13.1 or newest")
        self.find.setAccessibleName("Version to install")
        self.find.setStyleSheet("min-height: 50px; font-size: 14pt; font-weight: 600;")
        self.find.textChanged.connect(self.fill)
        self.find.returnPressed.connect(self.first)
        self.col.addWidget(self.find)
        self.holder = QWidget()
        self.flow = Flow(190, 6)
        self.holder.setLayout(self.flow)
        self.holder.setMinimumHeight(356)
        self.col.addWidget(self.holder)
        self.note = label("", 10.5, role="muted", wrap=True)
        self.col.addWidget(self.note)
        self.fill()
        self.find.setFocus()

    def choices(self):
        out = []
        for r in releases.search(self.find.text(), self.win.releases):
            mine = next((v for v in self.win.versions if v.short == r.short and v.kind in ("manager", "installer")), None)
            state = "new" if not mine else "have" if mine.order >= releases.Version(r.version) else "update"
            out.append((r, mine, state))
        return out

    def fill(self):
        clear(self.flow)
        if not self.win.releases:
            self.note.setText(self.win.release_error or "Getting the list from python.org")
            return
        got = self.choices()
        for r, mine, state in got:
            left = {"new": "Test version" if r.early else "Install", "have": "Installed" if mine and mine.version == r.version
                    else f"You have {mine.version if mine else ''}", "update": f"Updates {mine.version if mine else ''}"}[state]
            card = VersionCard(r.version, tones(r.short)[0] if state != "have" else GREY[1],
                               {"new": "down", "have": "check", "update": "up"}[state], left, "", False)
            card.clicked.connect(lambda *_, a=(r, mine, state): self.pick(*a))
            self.flow.addWidget(card)
        self.note.setText("" if got else "No version matches. Try 3.15, 3.13 or newest.")

    def first(self):
        got = self.choices()
        if got:
            self.pick(*got[0])

    def pick(self, r, mine, state):
        if state == "have":
            self.close_()
            self.win.pick_version(mine.key)
        else:
            self.win.install_version(r, mine, self)

    def begin(self, text):
        self.locked = True
        self.title.setText(text)
        self.x.hide()
        self.find.hide()
        self.holder.hide()
        self.note.setText("Starting")
        self.steps = Steps()
        self.prog = QProgressBar()
        self.prog.setTextVisible(False)
        self.prog.setRange(0, 0)
        self.col.insertWidget(1, self.steps)
        self.col.insertWidget(2, self.prog)
        stop = Btn("Cancel", click=self.win.cancel)
        self.buttons(stop)
        stop.setFocus()
        self.fit()

    def say(self, text, step, pct):
        self.note.setText(text)
        if step >= 0:
            self.steps.set(step)
        self.prog.setRange(0, 100 if pct >= 0 else 0)
        if pct >= 0:
            self.prog.setValue(pct)

    def end(self):
        self.locked = False
        self.close_()


class Fate(Tile):
    """Shows whether a version stays or goes."""

    def __init__(self, v, goes):
        super().__init__()
        self.d = (v, goes)
        self.setFixedHeight(118)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.ArrowCursor)

    def enterEvent(self, e):
        pass

    def paintEvent(self, _):
        v, goes = self.d
        p = QPainter(self)
        bg, fg = (theme.c["red"], theme.c["on_red"]) if goes else (tones(v.short)[0], "#14202e")
        r = self.frame(p, bg, None, 14)
        icons.paint(p, "trash" if goes else "shield", fg, r.x() + 14, r.y() + 12, 24)
        draw(p, v.label, font(19, 800, True), fg, r.x() + 14, r.y() + 40, r.width() - 24)
        draw(p, "Removed" if goes else "Stays", font(10.5, 600), fg, r.x() + 14, r.y() + 78, r.width() - 24)


class Uninstall(Sheet):
    def __init__(self, win, v, users, heir):
        super().__init__(win, f"Uninstall only Python {v.version}?")
        self.width_ = 680
        holder = QWidget()
        flow = Flow(130, 8)
        holder.setLayout(flow)
        for x in win.versions[:8]:
            flow.addWidget(Fate(x, x is v))
        self.col.addWidget(holder)
        n = len(v.packages)
        self.col.addWidget(label(f"This also removes its {n} packages, PATH entries and leftover files. "
                                 "Afterwards the app starts every other version to check that it still works.", 11, wrap=True))
        self.move = None
        if users and heir:
            names = [p.name for p in users]
            who = " and ".join(names) if len(names) < 3 else f"{names[0]}, {names[1]} and {len(names) - 2} more"
            self.move = QCheckBox()
            self.move.setChecked(True)
            text = f"First rebuild {who} on Python {heir.label} with the same packages"
            self.move.setAccessibleName(text)
            frame = box()
            row = QHBoxLayout(frame)
            row.setContentsMargins(16, 13, 16, 13)
            row.setSpacing(12)
            row.addWidget(self.move)
            words = label(text, 11, 600, wrap=True)
            words.mousePressEvent = lambda _: self.move.toggle()
            row.addWidget(words, 1)
            self.col.addWidget(frame)
        elif users:
            self.col.addWidget(label(f"{', '.join(p.name for p in users)} will stop working, because no other Python is installed.",
                                     11, 600, role="bad", wrap=True))
        keep = Btn("Keep it", click=self.close_)
        self.buttons(keep, Btn(f"Uninstall {v.label}, free {human(v.size)}" if v.size else f"Uninstall {v.label}", "trash", "danger",
                               click=lambda: self.go(v, users, heir)))
        keep.setFocus()

    def go(self, v, users, heir):
        move = bool(self.move and self.move.isChecked())
        self.close_()
        self.win.uninstall_version(v, users if move else [], heir)


class HowTo(Sheet):
    def __init__(self, win, p):
        super().__init__(win, f"Turn on the .venv of {p.name}")
        self.width_ = 660
        self.col.addWidget(label("“Turning on” a .venv makes the word python mean this project's own Python. "
                                 "The Open with buttons do it for you. To do it yourself:", 11, wrap=True))
        folder = p.path
        for icon, name, steps, code in (
                ("term", "Command Prompt (CMD)", "Paste this, then press Enter.", f'cd /d "{folder}" && {p.venv_name}\\Scripts\\activate.bat'),
                ("shell", "PowerShell", "Paste this, then press Enter.",
                 f"cd '{folder.replace(chr(39), chr(39) * 2)}'; Set-ExecutionPolicy -Scope Process RemoteSigned; .\\{p.venv_name}\\Scripts\\Activate.ps1"),
                ("code", "VS Code", "Open the folder, press Ctrl+Shift+P, choose “Python: Select Interpreter”, then paste this path.", p.exe)):
            frame = box()
            grid = QVBoxLayout(frame)
            grid.setContentsMargins(16, 12, 12, 14)
            grid.setSpacing(6)
            top = QHBoxLayout()
            top.setSpacing(10)
            top.addWidget(IconLabel(icon, 22))
            top.addWidget(label(name, 11.5, 700), 1)
            copy = Btn("Copy", "copy")
            copy.clicked.connect(lambda *_, b=copy, t=code: (QGuiApplication.clipboard().setText(t), b.setText("Copied"), b.set_icon("check")))
            top.addWidget(copy)
            grid.addLayout(top)
            grid.addWidget(label(steps, 10.5, role="muted", wrap=True))
            line = QLineEdit(code)
            line.setReadOnly(True)
            line.setCursorPosition(0)
            line.setAccessibleName(f"{name} command")
            line.setStyleSheet("font-family: Consolas; font-size: 10pt; min-height: 34px;")
            grid.addWidget(line)
            self.col.addWidget(frame)
        self.col.addWidget(label("When it is on, the line starts with (" + p.venv_name + "). Type deactivate to turn it off.", 10.5, role="muted", wrap=True))
        self.buttons(Btn("Done", kind="primary", click=self.close_))


KEYS = [("Ctrl+1 to 4", "Switch page"), ("Ctrl+N", "Install a version"), ("Ctrl+F", "Find a package"), ("Delete", "Uninstall what is selected"),
        ("Ctrl+Z", "Undo the last change"), ("Ctrl+A", "Select all packages"), ("F5", "Scan again"), ("Ctrl+D", "Light or dark mode")]


class Settings(Sheet):
    def __init__(self, win):
        super().__init__(win, "Settings")
        self.width_ = 600
        self.pick("Look", "theme", (("Same as Windows", "system", "window"), ("Light", "light", "sun"), ("Dark", "dark", "moon")), win.set_theme)
        self.pick("How to install Python", "installer", (("Automatic", "auto", "check"), ("Classic .exe installer", "exe", "down")),
                  lambda v: win.store.__setitem__("installer", v))
        self.col.addWidget(label("Python stops making .exe installers from version 3.16. Automatic uses Python's own install manager when you have it.",
                                 10, role="muted", wrap=True))
        self.col.addWidget(label("Backup folder", 11.5, 700))
        row = QHBoxLayout()
        self.folder = QLineEdit(win.store.backup_dir)
        self.folder.setReadOnly(True)
        self.folder.setAccessibleName("Backup folder")
        row.addWidget(self.folder, 1)
        row.addWidget(Btn("Change", "folder", click=self.change))
        self.col.addLayout(row)
        self.col.addWidget(label("Keyboard", 11.5, 700))
        keys = QWidget()
        flow = Flow(250, 5)
        keys.setLayout(flow)
        for k, t in KEYS:
            w = QWidget()
            r = QHBoxLayout(w)
            r.setContentsMargins(0, 0, 0, 0)
            a = label(k, 10, 700)
            a.setFixedWidth(92)
            r.addWidget(a)
            r.addWidget(label(t, 10, role="muted"), 1)
            flow.addWidget(w)
        self.col.addWidget(keys)
        self.buttons(label(f"Version {__version__}", 10, role="muted"), Btn("Done", kind="primary", click=self.close_))

    def pick(self, title, key, options, go):
        self.col.addWidget(label(title, 11.5, 700))
        row, group = QHBoxLayout(), []
        for text, value, icon in options:
            b = Btn(text, icon, "primary" if self.win.store[key] == value else "")

            def click(v=value):
                go(v)
                for other, val in group:
                    other.kind = "primary" if val == v else ""
                    other.setProperty("kind", other.kind)
                    other.style().unpolish(other)
                    other.style().polish(other)
                    other.tint()
            b.clicked.connect(lambda *_, c=click: c())
            group.append((b, value))
            row.addWidget(b, 1)
        self.col.addLayout(row)

    def change(self):
        path = QFileDialog.getExistingDirectory(self, "Choose where backups go", os.path.dirname(self.win.store.backup_dir))
        if path:
            self.win.store["backup_dir"] = os.path.normpath(path)
            self.folder.setText(self.win.store.backup_dir)
            self.win.pages["backups"].render()
