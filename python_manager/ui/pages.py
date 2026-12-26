"""The four pages: Versions, Projects, Health and Backups."""
from __future__ import annotations

import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QHeaderView, QLineEdit, QScrollArea, QSizePolicy, QStackedWidget,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..core import packages, versions
from ..core.files import human
from . import icons
from .theme import GOOD, GREY, WARN, theme, tones
from .widgets import (ActionTile, AddCard, Badge, Btn, Chip, Flow, IconLabel, ProjectCard, Ring, RowTile, StorageBar, TreeMap,
                      VersionCard, box, clear, label)


class Page(QScrollArea):
    def __init__(self, win, title):
        super().__init__()
        self.win = win
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        inner.setObjectName("plain")
        self.viewport().setAutoFillBackground(False)
        inner.setAutoFillBackground(False)
        self.setWidget(inner)
        self.col = QVBoxLayout(inner)
        self.col.setContentsMargins(26, 20, 24, 24)
        self.col.setSpacing(14)
        self.head = QHBoxLayout()
        self.head.setSpacing(8)
        self.title = label(title, 22, 800, True)
        self.head.addWidget(self.title, 1)
        self.col.addLayout(self.head)

    def flow(self, *args, **kw):
        w = QWidget()
        w.setLayout(Flow(*args, **kw))
        return w


class Num(QTableWidgetItem):
    def __init__(self, n):
        super().__init__(human(n))
        self.n = n
        self.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

    def __lt__(self, other):
        return self.n < getattr(other, "n", 0)


class PackagePanel(QWidget):
    """Tiles or a list, plus the row that installs, updates and uninstalls."""

    def __init__(self, win):
        super().__init__()
        self.win, self.owner, self.syncing = win, None, False
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(10)
        head = QHBoxLayout()
        head.setSpacing(6)
        self.title = label("", 15, 700, True)
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.find = QLineEdit()
        self.find.setPlaceholderText("Find")
        self.find.setClearButtonEnabled(True)
        self.find.setAccessibleName("Find an installed package")
        self.find.setFixedWidth(130)
        self.find.textChanged.connect(lambda *_: self.draw())
        self.fresh = Btn("", "up", "tool", "Check for package updates", lambda: win.check_updates(self.owner))
        self.view = Btn("", "list", "tool", "Show as a list")
        self.view.setCheckable(True)
        self.view.toggled.connect(self.switch)
        head.addWidget(self.title, 1)
        for w in (self.find, self.fresh, self.view):
            head.addWidget(w)
        col.addLayout(head)
        self.map = TreeMap()
        self.map.selection.connect(self.picked)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Package", "Version", "Update to", "Size"])
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(36)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setSortingEnabled(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setHighlightSections(False)
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.table.setColumnWidth(3, 110)
        self.table.sortByColumn(3, Qt.SortOrder.DescendingOrder)
        self.table.itemSelectionChanged.connect(self.table_picked)
        self.empty = label("No packages yet. Add one above.", 11, role="muted")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.stack = QStackedWidget()
        for w in (self.map, self.table, self.empty):
            self.stack.addWidget(w)
        self.stack.setMinimumHeight(300)

        self.rows = QStackedWidget()
        add = QWidget()
        r = QHBoxLayout(add)
        r.setContentsMargins(0, 0, 0, 0)
        r.setSpacing(8)
        self.field = QLineEdit()
        self.field.setPlaceholderText("Add a package, like numpy")
        self.field.setAccessibleName("Package to install")
        self.field.addAction(icons.icon("search", "#7d90a3", 18), QLineEdit.ActionPosition.LeadingPosition)
        self.field.textChanged.connect(lambda *_: self.offers())
        self.field.returnPressed.connect(self.install)
        r.addWidget(self.field, 1)
        self.offer_row = QHBoxLayout()
        self.offer_row.setSpacing(8)
        r.addLayout(self.offer_row)
        self.go = Btn("Install", "plus", "primary", click=self.install)
        r.addWidget(self.go)
        act = QWidget()
        r = QHBoxLayout(act)
        r.setContentsMargins(0, 0, 0, 0)
        r.setSpacing(8)
        self.count = label("", 11, 700)
        self.count.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        r.addWidget(self.count, 1)
        r.addWidget(Btn("Clear", click=self.clear))
        r.addWidget(Btn("Update", "up", click=lambda: win.update_packages(self.owner, self.chosen())))
        r.addWidget(Btn("Uninstall", "trash", "danger", click=self.remove))
        self.rows.addWidget(add)
        self.rows.addWidget(act)
        self.rows.setFixedHeight(46)
        col.addWidget(self.rows)         # above the tiles, so it is never below the fold
        col.addWidget(self.stack, 1)

    def set(self, owner, name, colors):
        fresh = self.owner is None or type(self.owner) is not type(owner) or self.key(self.owner) != self.key(owner)
        self.owner, self.colors = owner, colors
        n = len(owner.packages)
        self.title.setText(f"{n} package{'' if n == 1 else 's'}")
        self.title.setToolTip(f"Installed in {name}")
        if fresh:
            self.find.blockSignals(True)
            self.find.clear()
            self.find.blockSignals(False)
            self.field.clear()
        self.draw(fresh)
        self.offers()

    @staticmethod
    def key(o):
        return getattr(o, "key", None) or o.path

    def draw(self, fresh=False):
        if not self.owner:
            return
        q = self.find.text().strip().lower()
        shown = [p for p in self.owner.packages if q in p.name.lower()]
        updates = self.win.updates.get(self.key(self.owner), {})
        self.map.set(shown, self.colors, updates, fresh)
        self.syncing = True
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(shown))
        for i, p in enumerate(shown):
            name = QTableWidgetItem(p.name)
            name.setData(Qt.ItemDataRole.UserRole, p.key)
            for j, item in enumerate((name, QTableWidgetItem(p.version), QTableWidgetItem(updates.get(p.key, "")), Num(p.size))):
                self.table.setItem(i, j, item)
        self.table.setSortingEnabled(True)
        self.syncing = False
        self.mark_table()
        self.empty.setText("Nothing matches." if q else "No packages yet. Add one above.")
        self.stack.setCurrentWidget(self.empty if not shown else self.table if self.view.isChecked() else self.map)
        self.picked()

    def switch(self, on):
        self.view.set_icon("tiles" if on else "list")
        self.view.setToolTip("Show as tiles" if on else "Show as a list")
        self.mark_table()
        self.draw()

    def mark_table(self):
        self.syncing = True
        self.table.clearSelection()
        for i in range(self.table.rowCount()):
            if self.table.item(i, 0).data(Qt.ItemDataRole.UserRole) in self.map.selected:
                self.table.selectRow(i)
        self.syncing = False

    def table_picked(self):
        if not self.syncing:
            self.map.selected = {self.table.item(i.row(), 0).data(Qt.ItemDataRole.UserRole)
                                 for i in self.table.selectionModel().selectedRows()}
            self.picked()

    def picked(self):
        got = self.chosen()
        self.rows.setCurrentIndex(1 if got else 0)
        text = f"{len(got)} selected, {human(sum(p.size for p in got))}"
        if len(got) == 1:
            text = f"{got[0].name} {got[0].version}, {human(got[0].size)}"
        self.count.setText(text)

    def chosen(self):
        return [p for p in self.owner.packages if p.key in self.map.selected] if self.owner else []

    def clear(self):
        self.map.selected = set()
        self.map.update()
        self.mark_table()
        self.picked()

    def offers(self):
        clear(self.offer_row)
        text = self.field.text()
        self.go.setEnabled(bool(text.strip()))
        if not self.owner:
            return
        code = getattr(self.owner, "wanted", None) or []
        names = [] if self.width() < 520 else code[:2] if code and not text else packages.suggest(text, {p.key for p in self.owner.packages}, 2)
        for n in names:
            b = Btn(n, icons.for_package(packages.canonicalize_name(n)), tip="Your code uses this" if n in code else f"Install {n}")
            b.clicked.connect(lambda *_, x=n: self.win.install_packages(self.owner, x))
            self.offer_row.addWidget(b)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if (e.oldSize().width() < 520) != (e.size().width() < 520):
            self.offers()

    def install(self):
        if self.field.text().strip():
            self.win.install_packages(self.owner, self.field.text())

    def remove(self):
        if self.chosen():
            self.win.remove_packages(self.owner, self.chosen())


def side_column():
    w = QWidget()
    w.setFixedWidth(256)
    col = QVBoxLayout(w)
    col.setContentsMargins(0, 0, 0, 0)
    col.setSpacing(8)
    col.setAlignment(Qt.AlignmentFlag.AlignTop)
    return w, col


class Versions(Page):
    def __init__(self, win):
        super().__init__(win, "Python on this PC")
        self.scan = Btn("Scan again", "refresh", tip="F5", click=win.rescan)
        self.head.addWidget(self.scan)
        self.head.addWidget(Btn("Install a version", "plus", "primary", "Ctrl+N", win.open_install))
        self.bar = StorageBar()
        self.bar.picked.connect(win.pick_version)
        self.col.addWidget(self.bar)
        self.sum = label("", 10.5, role="muted")
        self.col.addWidget(self.sum)
        self.cards = self.flow(172, 8)
        self.col.addWidget(self.cards)
        self.stage = QWidget()
        row = QHBoxLayout(self.stage)
        row.setContentsMargins(0, 4, 0, 0)
        row.setSpacing(20)
        self.panel = PackagePanel(win)
        self.side, self.side_col = side_column()
        row.addWidget(self.panel, 1)
        row.addWidget(self.side)
        self.col.addWidget(self.stage, 1)
        self.none = label("", 12, role="muted", wrap=True)
        self.none.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.col.addWidget(self.none, 1)

    def render(self):
        w = self.win
        vs = w.versions
        self.bar.setVisible(bool(vs))
        self.bar.set([(v.key, tones(v.short)[0], max(v.size, 1), f"Python {v.label}, {human(v.size)}") for v in vs])
        total = sum(v.size for v in vs)
        self.sum.setText(f"Python uses {human(total)} on this PC" if total else "Measuring" if vs else "")
        clear(self.cards.layout())
        for v in vs:
            users = w.users(v)
            left = "Default" if v.default else f"{len(users)} project{'' if len(users) == 1 else 's'}" if users else "Not used"
            c = VersionCard(v.label, tones(v.short)[0], "star" if v.default else "folder" if users else "box", left,
                            human(v.size) if v.size else "", v.key == w.ver, f"Python {v.version}\n{v.prefix}\nFrom {versions.KINDS[v.kind]}")
            c.clicked.connect(lambda *_, k=v.key: w.pick_version(k))
            self.cards.layout().addWidget(c)
        v = w.version()
        self.stage.setVisible(bool(v))
        self.none.setVisible(not v)
        self.none.setText("Looking for Python" if w.starting else "No Python found on this PC.\nPress “Install a version” to add one.")
        clear(self.side_col)
        if not v:
            return
        self.panel.set(v, f"Python {v.label}", tones(v.short))
        add = self.side_col.addWidget
        new = w.newer(v)
        if new:
            b = Btn(f"Update {v.version} to {new.version}", "up", "primary", click=lambda: w.install_version(new, v))
            add(b)
        add(label("Used by", 15, 700, True))
        users = w.users(v)
        for p in users[:4]:
            add(RowTile(p.name, w.project_icon(p), tones(v.short)[0], lambda p=p: w.pick_project(p.path)))
        if len(users) > 4:
            add(label(f"and {len(users) - 4} more projects", 10.5, role="muted"))
        if not users:
            f = box()
            r = QHBoxLayout(f)
            r.setContentsMargins(14, 12, 14, 12)
            r.setSpacing(12)
            r.addWidget(IconLabel("shield", 22, "green"))
            r.addWidget(label("No known project uses it.", 10.5, 600, wrap=True), 1)
            add(f)
        self.side_col.addSpacing(6)
        star = Btn("This is the default" if v.default else "Make default", "star", click=lambda: w.make_default(v))
        star.setEnabled(not v.default and v.kind in ("manager", "installer"))
        star.setToolTip("The version that runs when you type py" if v.kind == "manager" else "The version that runs when you type python")
        add(star)
        add(Btn("Repair", "wrench", tip="Checks this Python and fixes pip", click=lambda: w.repair(v)))
        add(Btn("Show folder", "folder", click=lambda: w.show_folder(v.prefix)))
        rm = Btn(f"Uninstall {v.label}", "trash", "outline", click=lambda: w.ask_uninstall(v))
        add(rm)
        if v.kind not in versions.CAN_REMOVE:
            rm.setEnabled(False)
            add(label("Another program installed this Python. Remove it from there.", 10, role="muted", wrap=True))


class Projects(Page):
    def __init__(self, win):
        super().__init__(win, "Your projects")
        self.find = QLineEdit()
        self.find.setPlaceholderText("Find a project")
        self.find.setAccessibleName("Find a project")
        self.find.setClearButtonEnabled(True)
        self.find.setMaximumWidth(200)
        self.find.textChanged.connect(lambda *_: self.draw_cards())
        self.head.addWidget(self.find)
        self.head.addWidget(Btn("Find more", "refresh", tip="Look for projects in your usual folders", click=win.find_projects))
        self.head.addWidget(Btn("Add a folder", "folderPlus", "primary", click=win.add_folder))
        self.cards = self.flow(158, 8)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.cards.setObjectName("plain")
        self.area.setWidget(self.cards)
        self.area.viewport().setAutoFillBackground(False)
        self.cards.setAutoFillBackground(False)
        self.col.addWidget(self.area)
        self.stage = QWidget()
        row = QHBoxLayout(self.stage)
        row.setContentsMargins(0, 4, 0, 0)
        row.setSpacing(20)
        self.panel = PackagePanel(win)
        self.make = box()
        self.make_col = QVBoxLayout(self.make)
        self.make_col.setContentsMargins(30, 26, 30, 26)
        self.make_col.setSpacing(14)
        self.side, self.side_col = side_column()
        row.addWidget(self.panel, 1)
        row.addWidget(self.make, 1)
        row.addWidget(self.side)
        self.col.addWidget(self.stage, 1)
        self.col.addStretch(0)

    def draw_cards(self):
        w, q = self.win, self.find.text().strip().lower()
        flow = self.cards.layout()
        clear(flow)
        current = None
        for p in w.projects:
            if q and q not in p.name.lower():
                continue
            ok = p.status == "ok"
            note = {"none": "No .venv", "broken": "Python is missing", "missing": "Folder is gone", "wait": "Reading"}.get(p.status) \
                or f"{len(p.packages)} packages, {human(p.size)}"
            c = ProjectCard(p.name, note, w.project_icon(p), tones(p.short)[0] if ok else GREY[0], p.short or "None", p.path == w.proj, p.path)
            c.clicked.connect(lambda *_, x=p.path: w.pick_project(x))
            flow.addWidget(c)
            current = c if p.path == w.proj else current
        add = AddCard("Drop a folder here")
        add.clicked.connect(lambda *_: w.add_folder())
        flow.addWidget(add)
        self.size_cards()
        if current:
            self.area.widget().adjustSize()
            self.area.ensureWidgetVisible(current, 0, 12)

    def size_cards(self):
        need = self.cards.layout().heightForWidth(max(200, self.area.viewport().width()))
        self.area.setFixedHeight(min(need, 122 * 2 + 8))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.size_cards()

    def render(self):
        w = self.win
        self.draw_cards()
        p = w.project()
        self.stage.setVisible(bool(p))
        if not p:
            return
        has = p.status in ("ok", "broken")
        self.panel.setVisible(has)
        self.make.setVisible(not has)
        if has:
            self.panel.set(p, p.name, tones(p.short) if p.status == "ok" else GREY)
        else:
            self.fill_make(p)
        clear(self.side_col)
        add = self.side_col.addWidget
        if p.status == "missing":
            add(Btn("Remove from this list", "x", click=lambda: w.forget(p)))
            return
        if p.status == "broken":
            f = box()
            r = QHBoxLayout(f)
            r.setContentsMargins(14, 12, 14, 12)
            r.setSpacing(12)
            r.addWidget(IconLabel("alert", 22, "red"))
            r.addWidget(label(f"It was made with Python {p.version or '?'}, which is gone. Pick another one below.", 10.5, 600, wrap=True), 1)
            add(f)
        add(label("Open with", 15, 700, True))
        grid = self.flow(116, 4)
        for name, icon, what in (("VS Code", "code", "code"), ("CMD", "term", "cmd"), ("PowerShell", "shell", "powershell"), ("Folder", "folder", "folder")):
            grid.layout().addWidget(ActionTile(name, icon, lambda x=what: w.open_project(p, x)))
        add(grid)
        if has:
            add(Btn("Show me how", "help", tip="Turn the .venv on yourself", click=lambda: w.how_to(p)))
            add(label("Python", 15, 700, True))
            chips = self.flow(60, 4, fit=True)
            for v in w.versions:
                on = p.status == "ok" and v.short == p.short
                c = Chip(v.label, tones(v.short)[0], on, tip=f"Uses Python {v.label}" if on else f"Rebuild on Python {v.label}")
                if not on:
                    c.clicked.connect(lambda *_, x=v: w.ask_rebuild(p, x))
                chips.layout().addWidget(c)
            add(chips)
        self.side_col.addSpacing(4)
        add(Btn("Back up", "archive", click=lambda: w.backup([p])))
        if has:
            add(Btn("Save requirements.txt", "file", tip="A list of packages other people can install from", click=lambda: w.export(p)))
            add(Btn("Delete .venv", "trash", "outline", click=lambda: w.ask_delete_venv(p)))
        add(Btn("Remove from this list", "x", tip="Only hides it here. Your files stay.", click=lambda: w.forget(p)))

    def fill_make(self, p):
        w = self.win
        clear(self.make_col)
        add = self.make_col.addWidget
        self.make_col.addStretch(1)
        if p.status in ("missing", "wait"):
            add(label("Reading this project" if p.status == "wait" else "This folder is gone. It may have been moved, renamed or deleted.", 12, wrap=True))
            self.make_col.addStretch(1)
            return
        add(IconLabel("box", 54))
        add(label(f"{p.name} has no .venv", 18, 700, True, wrap=True))
        text = "A .venv is a private box for this project's packages, so they never clash with your other projects. "
        add(label(text + ("Pick a Python for it." if w.versions else "Install a Python version first."), 11, wrap=True))
        chips = self.flow(80, 6, fit=True)
        for v in w.versions:
            c = Chip(v.label, tones(v.short)[0], big=True, tip=f"Create .venv with Python {v.version}")
            c.clicked.connect(lambda *_, x=v: w.create_venv(p, x))
            chips.layout().addWidget(c)
        add(chips)
        wanted = getattr(p, "wanted", [])
        if wanted:
            more = f" and {len(wanted) - 6} more" if len(wanted) > 6 else ""
            add(label(f"Your code uses {', '.join(wanted[:6])}{more}. You can add them after this.", 10.5, role="muted", wrap=True))
        self.make_col.addStretch(1)


class Health(Page):
    def __init__(self, win):
        super().__init__(win, "Health")
        self.head.addWidget(Btn("Check again", "refresh", click=win.rescan))
        body = QWidget()
        row = QHBoxLayout(body)
        row.setContentsMargins(0, 8, 0, 0)
        row.setSpacing(28)
        self.ring = Ring()
        row.addWidget(self.ring, 0, Qt.AlignmentFlag.AlignTop)
        self.rows = QVBoxLayout()
        self.rows.setSpacing(10)
        self.rows.setAlignment(Qt.AlignmentFlag.AlignTop)
        row.addLayout(self.rows, 1)
        self.col.addWidget(body)
        self.col.addStretch(1)

    def render(self):
        checks = self.win.checks
        bad = sum(r["bad"] for r in checks)
        self.title.setText("Checking" if not checks else f"{bad} thing{'' if bad == 1 else 's'} to fix" if bad else "Everything looks good")
        self.ring.set(len(checks) - bad, len(checks))
        clear(self.rows)
        for r in checks:
            f = box()
            row = QHBoxLayout(f)
            row.setContentsMargins(14, 13, 14, 13)
            row.setSpacing(14)
            row.addWidget(Badge("alert" if r["bad"] else "check", WARN if r["bad"] else GOOD))
            words = QVBoxLayout()
            words.setSpacing(2)
            words.addWidget(label(r["title"], 11.5, 700, wrap=True))
            words.addWidget(label(r["text"], 10.5, role="muted", wrap=True))
            row.addLayout(words, 1)
            if r["bad"]:
                text = self.win.fix_text(r)
                if text:
                    row.addWidget(Btn(text, kind="primary", click=lambda r=r: self.win.fix(r)))
            self.rows.addWidget(f)


def when(stamp):
    day = time.strftime("%Y-%m-%d", time.localtime(stamp))
    clock = time.strftime("%H:%M", time.localtime(stamp))
    if day == time.strftime("%Y-%m-%d"):
        return f"Today, {clock}"
    if day == time.strftime("%Y-%m-%d", time.localtime(time.time() - 86400)):
        return f"Yesterday, {clock}"
    return time.strftime("%d %b %Y, ", time.localtime(stamp)) + clock


class Backups(Page):
    def __init__(self, win):
        super().__init__(win, "Backups")
        self.head.addWidget(Btn("Open folder", "folder", click=lambda: win.show_folder(win.store.backup_dir, True)))
        self.head.addWidget(Btn("Back up all projects", "archive", "primary", click=lambda: win.backup([p for p in win.projects if p.status != "missing"])))
        self.col.addWidget(label("A backup is a zip with your code and the list of packages. Restoring makes a new folder and never overwrites one.",
                                 10.5, role="muted", wrap=True))
        self.cards = self.flow(260, 10)
        self.col.addWidget(self.cards)
        self.none = label("No backups yet. Back up a project from its page, or all of them with the button above.", 11.5, role="muted", wrap=True)
        self.col.addWidget(self.none)
        self.col.addStretch(1)

    def render(self):
        items = self.win.load_backups()
        clear(self.cards.layout())
        self.none.setVisible(not items)
        self.cards.setVisible(bool(items))
        for b in items:
            f = box()
            col = QVBoxLayout(f)
            col.setContentsMargins(16, 15, 16, 15)
            col.setSpacing(12)
            top = QHBoxLayout()
            top.setSpacing(12)
            top.addWidget(Badge("archive", tones(".".join(b.python.split(".")[:2]))[0], 48))
            words = QVBoxLayout()
            words.setSpacing(1)
            words.addWidget(label(b.name, 12, 700, wrap=True))
            words.addWidget(label(when(b.made), 10.5, role="muted"))
            top.addLayout(words, 1)
            col.addLayout(top)
            col.addWidget(label((f"{len(b.pins)} packages, Python {b.python}, " if b.venv else "No .venv, ") + human(b.size), 10.5, wrap=True))
            row = QHBoxLayout()
            row.setSpacing(8)
            row.addWidget(Btn("Restore", "undo", click=lambda b=b: self.win.restore(b)), 1)
            row.addWidget(Btn("", "trash", "tool", "Move this backup to the Recycle Bin", lambda b=b: self.win.drop_backup(b)))
            col.addLayout(row)
            self.cards.layout().addWidget(f)
