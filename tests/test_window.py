"""Drives the real window. Python versions are pretend here; projects are real but live in a temp folder."""
import os
import shutil
import sys
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QMimeData, QPoint, Qt, QUrl
from PySide6.QtGui import QDropEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton

from python_manager.core import files, health, packages, projects, releases, versions
from python_manager.core.releases import Release
from python_manager.core.store import Store
from python_manager.ui import sheets
from python_manager.ui.theme import theme
from python_manager.ui.window import Window

BASE = sys._base_executable
RELS = [Release(v, v + "-64", False) for v in ("3.15.3", "3.15.0", "3.13.17", "3.12.10")]


@pytest.fixture(scope="session")
def app():
    a = QApplication.instance() or QApplication([])
    a.setStyle("Fusion")
    theme.start("light")
    return a


@pytest.fixture
def pc(monkeypatch, tmp_path):
    """A pretend PC with 3.15.0 and 3.12.10. `log` records what would have been run."""
    log = []

    def make(v, default=False):
        folder = tmp_path / f"python{v}"
        folder.mkdir(exist_ok=True)
        pk = [packages.Package("pip", "25", 9_000_000), packages.Package("numpy", "2.1", 60_000_000),
              packages.Package("pandas", "2.2", 50_000_000, ["numpy"])]
        return versions.PyVersion(v, str(folder), BASE, "manager", tag=v, default=default, size=300_000_000, packages=pk)
    here = [make("3.15.0", True), make("3.12.10")]
    monkeypatch.setattr(versions, "scan", lambda ctx, details=True: list(here))
    monkeypatch.setattr(versions, "measure", lambda v, ctx: None)
    monkeypatch.setattr(versions, "still_working", lambda ctx, others: [])
    monkeypatch.setattr(releases, "fetch", lambda ctx=None: RELS)
    monkeypatch.setattr(projects, "discover", lambda ctx, *_: [])
    monkeypatch.setattr(health, "dead_path_entries", lambda parts=None: [])
    monkeypatch.setattr(health, "pip_cache_dir", lambda: str(tmp_path / "cache"))
    monkeypatch.setattr(files, "recycle", lambda p: shutil.rmtree(p) if os.path.isdir(p) else os.remove(p))

    def uninstall(ctx, target, everything):
        log.append(("uninstall", target.version))
        here[:] = [v for v in here if v.key != target.key]
        return {"cleaned": [], "hurt": []}

    def install(ctx, r, mode="auto", upgrade=False):
        log.append(("install", r.version))
        ctx.say("Downloading", 0, 50)
        here.append(make(r.version))
    monkeypatch.setattr(versions, "uninstall", uninstall)
    monkeypatch.setattr(versions, "install", install)
    monkeypatch.setattr(versions, "default_state", lambda: ("before", None))
    monkeypatch.setattr(versions, "restore_default", lambda state: log.append(("restore", state[0])))
    monkeypatch.setattr(versions, "set_default", lambda ctx, v: log.append(("default", v.version)))
    return log


@pytest.fixture
def win(app, pc, tmp_path):
    store = Store(str(tmp_path / "data2") if os.makedirs(tmp_path / "data2", exist_ok=True) is None else "")
    store.data["backup_dir"] = str(tmp_path / "backups")
    w = Window(store)
    w.show()
    wait(lambda: w.checks and w.releases and w.store["scanned"])
    yield w
    w.close()


def wait(ready, seconds=60):
    end = time.time() + seconds
    while not ready():
        assert time.time() < end, "took too long"
        QApplication.processEvents()
        time.sleep(.005)


def idle(w):
    wait(lambda: not w.job)


def button(parent, text):
    got = [b for b in parent.findChildren(QPushButton) if b.text().strip() == text and b.isVisibleTo(parent)]
    assert got, f"no button {text!r}"
    QTest.mouseClick(got[0], Qt.MouseButton.LeftButton)


def test_uninstall_one_version_and_undo(win, pc):
    win.pick_version(win.versions[1].key)
    win.uninstall_version(win.versions[1], [], None)
    idle(win)
    assert pc == [("uninstall", "3.12.10")] and [v.version for v in win.versions] == ["3.15.0"]
    assert "3.15 checked, still working" in win.bar.text.text()
    assert win.bar.act.text() == "Undo"


def test_never_says_removed_when_it_came_back(win, pc, monkeypatch):
    monkeypatch.setattr(versions, "uninstall", lambda *a: {"cleaned": [], "hurt": []})
    win.uninstall_version(win.versions[1], [], None)
    idle(win)
    assert "installed it again" in win.bar.text.text()


def test_uninstall_sheet_and_self_protection(win, pc, monkeypatch):
    v = win.versions[1]
    monkeypatch.setattr(sys, "base_prefix", v.prefix)
    win.ask_uninstall(v)
    assert win.sheet is None and "running on Python 3.12" in win.bar.text.text()
    monkeypatch.setattr(sys, "base_prefix", r"C:\elsewhere")
    win.ask_uninstall(v)
    assert not win.root.isEnabled()
    QTest.keyClick(win.sheet, Qt.Key.Key_Escape)
    assert win.sheet is None and win.root.isEnabled() and pc == []


def test_install_by_typing(win, pc):
    win.open_install()
    win.sheet.find.setText("python 3.13")
    QTest.keyClick(win.sheet.find, Qt.Key.Key_Return)
    idle(win)
    assert pc == [("install", "3.13.17")] and win.version().version == "3.13.17" and win.sheet is None


def test_default_and_undo(win, pc):
    win.make_default(win.versions[1])
    idle(win)
    win.undo_()
    idle(win)
    assert pc == [("default", "3.12.10"), ("restore", "before")]
    assert [v.version for v in win.versions if v.default] == ["3.15.0"]


def test_removing_a_needed_package_asks_first(win, pc):
    m = win.panel().map
    m.press("numpy")
    win.panel().remove()
    assert isinstance(win.sheet, sheets.Confirm) and win.job is None
    win.sheet.close_()


def test_tiles_and_list_share_the_selection(win):
    p = win.panel()
    spot = p.map.rects["numpy"].center().toPoint()
    QTest.mouseClick(p.map, Qt.MouseButton.LeftButton, pos=spot)
    assert [x.name for x in p.chosen()] == ["numpy"] and p.rows.currentIndex() == 1
    p.view.setChecked(True)
    assert len(p.table.selectionModel().selectedRows()) == 1
    p.table.selectAll()
    assert len(p.chosen()) == 3
    p.view.setChecked(False)
    p.clear()
    assert p.rows.currentIndex() == 0


def test_every_page_in_both_modes(win):
    for mode in ("dark", "light"):
        win.set_theme(mode)
        assert theme.dark == (mode == "dark")
        for page in win.pages:
            win.go(page)
            QApplication.processEvents()
    assert Store(win.store.folder)["theme"] == "light"


def test_many_packages_fold_into_one_tile(win):
    m = win.panel().map
    m.set([packages.Package(f"pkg{i}", "1", 10_000_000 // (i + 1)) for i in range(200)], ("#ccc",) * 3)
    assert "\0more" in m.rects and len(m.rects) < 60
    m.press("\0more")
    assert "\0back" in m.rects
    m.press("\0back")
    assert "pkg0" in m.rects


def test_nothing_is_cut_off_in_the_smallest_window(win):
    win.resize(win.minimumSize())
    for name in win.pages:
        win.go(name)
        QApplication.processEvents()
        page = win.pages[name]
        assert page.widget().minimumSizeHint().width() <= page.viewport().width(), name
    for sheet in (sheets.Settings(win), sheets.Install(win, "3")):
        sheet.open()
        QApplication.processEvents()
        assert win.base.rect().contains(sheet.area.geometry())
        sheet.close_()


def test_install_progress_is_not_squashed(win, monkeypatch):
    stop = []

    def slow(ctx, r, mode="auto", upgrade=False):
        ctx.say("Installing, and this line is long enough to need a second row in the window " * 2, 1)
        while not stop:
            ctx.check()
            time.sleep(.01)
    monkeypatch.setattr(versions, "install", slow)
    win.open_install()
    QApplication.processEvents()
    win.sheet.find.setText("3.13")
    QTest.keyClick(win.sheet.find, Qt.Key.Key_Return)
    sheet = win.sheet
    wait(lambda: sheet.note.text().startswith("Installing"))
    for _ in range(20):
        QApplication.processEvents()
    parts = [sheet.title, sheet.steps, sheet.prog, sheet.note, next(b for b in sheet.findChildren(QPushButton) if b.text().strip() == "Cancel")]
    spots = [w.rect().translated(w.mapTo(sheet, QPoint(0, 0))) for w in parts]
    assert sheet.steps.height() == 120
    for above, below in zip(spots, spots[1:]):
        assert above.bottom() < below.top()
    assert sheet.area.geometry().contains(spots[-1])
    stop.append(1)
    idle(win)


def test_closing_during_a_task_asks(win):
    stop = []
    win.do("Waiting", lambda ctx: [time.sleep(.01) or ctx.check() for _ in iter(lambda: bool(stop), True)], lambda _: "Done")
    assert not win.close() and isinstance(win.sheet, sheets.Confirm)
    win.sheet.close_()
    stop.append(1)
    idle(win)


@pytest.mark.net
def test_a_project_from_drop_to_undo(win, tmp_path):
    p = tmp_path / "my shop"
    p.mkdir()
    (p / "main.py").write_text("import requests")
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(p))])
    win.dropEvent(QDropEvent(QPoint(5, 5), Qt.DropAction.CopyAction, data, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
    idle(win)
    pr = win.project()
    assert pr.name == "my shop" and pr.status == "none" and pr.wanted == ["requests"]
    win.create_venv(pr, win.versions[1])
    idle(win)
    assert win.project().status == "ok", win.bar.text.text()
    win.panel().field.setText("six==1.16.0")
    button(win.panel(), "Install")
    idle(win)
    assert "six" in {k.key for k in win.project().packages}, win.bar.text.text()
    win.panel().map.press("six")
    button(win.panel(), "Uninstall")
    idle(win)
    assert "six" not in {k.key for k in win.project().packages}
    win.undo_()
    idle(win)
    assert "six" in {k.key for k in win.project().packages}
    win.backup([win.project()])
    idle(win)
    assert len(win.load_backups()) == 1
    win.delete_venv(win.project())
    idle(win)
    assert win.project().status == "none" and (p / "main.py").exists()


@pytest.mark.net
def test_cancel_leaves_no_half_made_venv(win, tmp_path):
    p = tmp_path / "slow"
    p.mkdir()
    win.add_paths([str(p)])
    idle(win)
    win.create_venv(win.project(), win.versions[0])
    wait(lambda: (p / ".venv" / "pyvenv.cfg").exists())
    button(win.bar, "Cancel")
    idle(win)
    assert not (p / ".venv").exists() and win.bar.text.text() == "Cancelled"
