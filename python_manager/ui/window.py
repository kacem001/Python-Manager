"""The main window. Holds what is on screen and runs every action as a background job."""
from __future__ import annotations

import dataclasses
import os
import sys

from PySide6.QtCore import QByteArray, Qt, QTimer
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QMainWindow, QStackedWidget, QVBoxLayout, QWidget

from ..core import backups, files, health, packages, projects, releases, versions
from ..core.shell import AppError
from ..core.store import Store
from . import sheets
from .jobs import Job
from .pages import Backups, Health, Projects, Versions
from .theme import theme
from .widgets import Bar, NavBtn, box, label

NAV = [("versions", "Versions", "layers"), ("projects", "Projects", "folder"), ("health", "Health", "pulse"), ("backups", "Backups", "archive")]


class Window(QMainWindow):
    def __init__(self, store: Store | None = None, autostart=True):
        super().__init__()
        self.store = store or Store()
        self.versions, self.projects, self.releases, self.checks = [], [], [], []
        self.updates: dict[str, dict] = {}
        self.ver, self.proj, self.sheet, self.job, self.undo_ = "", "", None, None, None
        self.release_error, self.starting, self.gen, self.quiet, self.leaving = "", True, 0, set(), False
        self.setWindowTitle("Python Manager")
        self.setWindowIcon(QIcon(os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets", "icon.png")))
        self.setMinimumSize(1000, 560)
        self.resize(1240, 860)
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.base = QWidget()
        self.setCentralWidget(self.base)
        self.root = QWidget(self.base)
        self.root.setObjectName("root")
        self.root.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        row = QHBoxLayout(self.root)
        row.setContentsMargins(0, 10, 10, 10)
        row.setSpacing(0)
        row.addWidget(self._sidebar())
        panel = box("panel")
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(2, 6, 4, 6)
        self.stack = QStackedWidget()
        lay.addWidget(self.stack)
        row.addWidget(panel, 1)
        self.pages = {"versions": Versions(self), "projects": Projects(self), "health": Health(self), "backups": Backups(self)}
        for p in self.pages.values():
            self.stack.addWidget(p)
        self.bar = Bar(self.base)
        self._keys()
        theme.changed.connect(self._theme_changed)
        self._theme_changed()
        self.go(self.store["page"] if self.store["page"] in self.pages else "versions")
        if self.store["geometry"]:
            self.restoreGeometry(QByteArray.fromBase64(self.store["geometry"].encode()))
        if autostart:
            QTimer.singleShot(0, self.start)

    # ------------------------------------------------------------ frame
    def _sidebar(self):
        side = QWidget()
        side.setFixedWidth(204)
        col = QVBoxLayout(side)
        col.setContentsMargins(14, 12, 14, 8)
        col.setSpacing(6)
        top = QHBoxLayout()
        top.setContentsMargins(6, 0, 0, 14)
        top.setSpacing(11)
        logo = label("")
        logo.setPixmap(QIcon(os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets", "icon.png")).pixmap(38, 38))
        top.addWidget(logo)
        top.addWidget(label("Python\nManager", 14, 800, True), 1)
        col.addLayout(top)
        self.nav = {}
        for i, (key, text, icon) in enumerate(NAV):
            b = NavBtn(text, icon, "nav", f"Ctrl+{i + 1}", lambda k=key: self.go(k))
            b.setCheckable(True)
            b.setAccessibleName(text)
            self.nav[key] = b
            col.addWidget(b)
        col.addStretch(1)
        self.lamp = NavBtn("", "moon", "nav", "Ctrl+D", self.flip_theme)
        col.addWidget(self.lamp)
        col.addWidget(NavBtn("Settings", "gear", "nav", click=lambda: sheets.Settings(self).open()))
        return side

    def _keys(self):
        def key(seq, go):
            QShortcut(QKeySequence(seq), self, activated=lambda: None if self.sheet and self.sheet.locked else go())
        for i, (k, _, _) in enumerate(NAV):
            key(f"Ctrl+{i + 1}", lambda k=k: self.go(k))
        key("F5", self.rescan)
        key("Ctrl+N", self.open_install)
        key("Ctrl+D", self.flip_theme)
        key("Ctrl+Z", lambda: self.undo_ and not self.job and not self.sheet and self.undo_())
        key("Ctrl+F", lambda: self.panel() and self.panel().find.setFocus())
        key("Delete", lambda: self.panel() and not self.sheet and self.panel().remove())

    def panel(self):
        page = self.stack.currentWidget()
        return getattr(page, "panel", None)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.root.setGeometry(self.base.rect())
        self.bar.place()

    def showEvent(self, e):
        super().showEvent(e)
        self.root.setGeometry(self.base.rect())
        self.setFocus()

    def closeEvent(self, e):
        if self.job and not self.leaving:
            e.ignore()
            if self.sheet and self.sheet.locked:
                self.bar.error("Press Cancel first, then close the window.")
            else:
                sheets.Confirm(self, "Stop and close?", "A task is still running. Closing now cancels it.", "Stop and close",
                               self.leave, "x", keep="Keep going").open()
            return
        if self.job:
            self.job.cancel()
            self.job.thread_.join(8)    # lets a half-done rebuild put the old .venv back
        for j in list(self.quiet):
            j.ctx.cancel()
        self.store["geometry"] = bytes(self.saveGeometry().toBase64()).decode()
        super().closeEvent(e)

    def leave(self):
        self.leaving = True
        self.close()

    def go(self, page):
        if self.sheet:
            self.sheet.close_()
        for k, b in self.nav.items():
            b.setChecked(k == page)
        self.stack.setCurrentWidget(self.pages[page])
        self.store["page"] = page
        self.pages[page].render()

    def render(self):
        self.stack.currentWidget().render()
        self.nav["health"].set_count(sum(r["bad"] for r in self.checks))

    def set_theme(self, mode):
        self.store["theme"] = mode
        theme.set(mode)

    def flip_theme(self):
        self.set_theme("light" if theme.dark else "dark")

    def _theme_changed(self):
        self.lamp.setText("Light mode" if theme.dark else "Dark mode")
        self.lamp.setAccessibleName(self.lamp.text())
        self.lamp.set_icon("sun" if theme.dark else "moon")

    # ------------------------------------------------------------ jobs
    def do(self, text, work, done, undo=None, say=None, end=None):
        """Run one change at a time. `work(ctx)` runs in the background; `done(result)` returns the message."""
        if self.job:
            self.bar.error("Wait until the current task is finished, or cancel it.")
            QTimer.singleShot(2500, lambda: self.job and not say and self.bar.busy(text, self.cancel))
            return False
        self.gen += 1
        self.undo_ = None
        if not say:
            self.bar.busy(text, self.cancel)
        else:
            self.bar.hide()

        def finish(show):
            self.job = None
            self.gen += 1
            if end:
                end()
            show()

        def ok(result):
            def show():
                message = done(result)
                self.undo_ = undo(result) if undo else None
                if message:
                    self.bar.result(message, self.undo_)
                else:
                    self.bar.hide()
                self.render()
                self.refresh_health()
            finish(show)
        self.job = Job(self, work, say or (lambda t, _, pct: self.bar.progress(t, pct)), ok,
                       lambda msg: finish(lambda: (self.bar.error(msg), self.reload())),
                       lambda: finish(lambda: (self.bar.result("Cancelled"), self.reload())))
        return True

    def cancel(self):
        if self.job:
            self.job.cancel()

    def look(self, work, done, failed=None):
        """Read-only work. Its answer is dropped if something changed meanwhile."""
        gen = self.gen

        def ok(result):
            self.quiet.discard(job)
            if gen == self.gen:
                done(result)
            elif not self.job:
                self.look(work, done, failed)

        def bad(msg=""):
            self.quiet.discard(job)
            if failed:
                failed(msg)
        job = Job(self, work, None, ok, bad, bad)
        self.quiet.add(job)

    # ------------------------------------------------------------ reading the PC
    def start(self):
        self.projects = [projects.Project(p, status="wait") for p in self.store["projects"]]
        self.reload()
        self.look(releases.fetch, self._got_releases, self._no_releases)

    def _got_releases(self, got):
        self.releases = got
        if isinstance(self.sheet, sheets.Install) and not self.sheet.locked:
            self.sheet.fill()
        if self.store["page"] == "versions":
            self.render()

    def _no_releases(self, msg):
        self.release_error = msg
        if isinstance(self.sheet, sheets.Install):
            self.sheet.fill()

    def reload(self):
        def found(vs):
            old = {v.key: v for v in self.versions}
            for v in vs:
                if v.key in old:
                    v.size, v.packages = old[v.key].size, old[v.key].packages
            self.versions, self.starting = vs, False
            if not self.version():
                self.ver = vs[0].key if vs else ""
            self.render()

            def measure(ctx):
                out = [dataclasses.replace(v) for v in vs]
                for v in out:
                    versions.measure(v, ctx)
                return out
            self.look(measure, self._got_versions)
        self.look(lambda ctx: versions.scan(ctx, details=False), found)
        self.read_projects()

    def _got_versions(self, vs):
        self.versions = vs
        self.render()
        self.refresh_health()

    def read_projects(self):
        first, known, hidden = not self.store["scanned"], list(self.store["projects"]), {files.norm(p) for p in self.store["hidden"]}

        def work(ctx):
            paths = list(known)
            if first:
                have = {files.norm(p) for p in paths}
                paths += [p for p in projects.discover(ctx) if files.norm(p) not in have | hidden]
            return [self._load(ctx, p) for p in paths]
        self.look(work, self._got_projects)

    @staticmethod
    def _load(ctx, path):
        p = projects.load(path, ctx)
        p.wanted = projects.missing_imports(p) if p.status != "missing" else []
        return p

    def _got_projects(self, got):
        self.projects = sorted(got, key=lambda p: p.name.lower())
        self.store.data["scanned"] = True
        self.save_projects()
        if not self.project():
            self.proj = next((p.path for p in self.projects if p.status == "ok"), self.projects[0].path if self.projects else "")
        self.render()
        self.refresh_health()

    def save_projects(self):
        self.store["projects"] = [p.path for p in self.projects]

    def refresh_health(self):
        if any(not v.size and v.kind != "store" for v in self.versions) or any(p.status == "wait" for p in self.projects):
            return

        def got(rows):
            self.checks = rows
            self.render()
        self.look(lambda ctx: health.check(ctx, list(self.versions), list(self.projects)), got)

    def rescan(self):
        if self.job:
            return
        before = {v.key for v in self.versions}
        if self.do("Scanning this PC", lambda ctx: versions.scan(ctx),
                   lambda vs: (self._got_versions(vs), self.read_projects(),
                               f"Found {len(vs)} Python version{'' if len(vs) == 1 else 's'}"
                               + (f", {len({v.key for v in vs} - before)} new" if {v.key for v in vs} - before else ""))[-1]):
            self.release_error = ""
            self.look(releases.fetch, self._got_releases, self._no_releases)

    # ------------------------------------------------------------ small lookups
    def version(self):
        return next((v for v in self.versions if v.key == self.ver), None)

    def project(self):
        return next((p for p in self.projects if p.path == self.proj), None)

    def users(self, v):
        home = v.key
        return [p for p in self.projects if p.status == "ok" and (files.norm(p.home) == home or (v.kind == "store" and p.short == v.short))]

    def newer(self, v):
        if v.kind not in ("manager", "installer"):
            return None
        return next((r for r in self.releases if r.short == v.short and not r.early and releases.Version(r.version) > v.order), None)

    def best(self, but=None):
        good = [v for v in self.versions if v is not but and not v.order.is_prerelease]
        return next((v for v in good if v.default), good[0] if good else None)

    def helper(self):
        return next((v.exe for v in self.versions if any(p.key == "pip" for p in v.packages)), None)

    def project_icon(self, p):
        have = {k.key for k in p.packages} | {packages.canonicalize_name(n) for n in getattr(p, "wanted", [])}
        for names, icon in (({"discord-py", "python-telegram-bot", "aiogram", "telethon"}, "chat"), ({"pygame"}, "game"),
                            ({"flask", "django", "fastapi", "streamlit"}, "globe"), ({"torch", "tensorflow", "transformers", "scikit-learn"}, "brain"),
                            ({"pyside6", "pyside6-essentials", "pyqt6", "pyqt5", "customtkinter"}, "window"), ({"pandas", "matplotlib"}, "chart"),
                            ({"pillow", "opencv-python"}, "image")):
            if names & have:
                return icon
        return "folder"

    def pick_version(self, key):
        self.ver = key
        self.go("versions")

    def pick_project(self, path):
        self.proj = path
        self.go("projects")

    def show_folder(self, path, make=False):
        if make:
            os.makedirs(path, exist_ok=True)
        if os.path.isdir(path):
            os.startfile(path)
        else:
            self.bar.error("That folder does not exist any more.")

    # ------------------------------------------------------------ versions
    def open_install(self):
        if not self.job:
            sheets.Install(self).open()

    def install_version(self, release, mine=None, sheet=None):
        mode = self.store["installer"]
        if self.job:
            return
        sheet = sheet or sheets.Install(self).open()

        def work(ctx):
            if mine:
                versions.update(ctx, mine, release, mode)
            else:
                versions.install(ctx, release, mode)
            return versions.scan(ctx)

        def done(vs):
            got = next((v for v in vs if v.version == release.version), None)
            self.versions = vs
            if got:
                self.ver = got.key
            self.go("versions")
            return f"Python {release.version} is ready" if got else f"Python {release.version} was installed, but Windows does not list it yet. Scan again."

        def undo(vs):
            got = next((v for v in vs if v.version == release.version), None)
            return (lambda: self.uninstall_version(got, [], None)) if got and not mine else None
        sheet.begin(f"{'Updating to' if mine else 'Installing'} Python {release.version}")
        self.do("", work, done, undo, sheet.say, sheet.end)

    def ask_uninstall(self, v):
        if self.job:
            return
        if not getattr(sys, "frozen", False) and files.inside(sys.base_prefix, v.prefix):
            self.bar.error(f"Python Manager itself is running on Python {v.label}, so it cannot remove it. Use the .exe version of this app for that.")
            return
        sheets.Uninstall(self, v, self.users(v), self.best(v)).open()

    def uninstall_version(self, v, move, heir):
        everything, pins = list(self.versions), packages.pins(v.packages)
        paths = [p.path for p in self.projects]

        def work(ctx):
            for p in move:
                ctx.say(f"Rebuilding {p.name}")
                try:
                    projects.rebuild(ctx, p, heir.exe)
                except AppError as exc:
                    raise AppError(f"{p.name} could not be rebuilt, so nothing was uninstalled. {exc}") from None
            result = versions.uninstall(ctx, v, everything)
            result["hurt"] = versions.still_working(ctx, [x for x in everything if x is not v])
            now = versions.scan(ctx)
            if any(x.key == v.key for x in now):
                raise AppError(f"Python {v.label} was removed, but another program installed it again. Close your editors and terminals, then try again.")
            return result, now, [self._load(ctx, p) for p in paths]

        def done(got):
            result, self.versions, found = got
            self.projects = sorted(found, key=lambda p: p.name.lower())
            if not self.version():
                self.ver = self.versions[0].key if self.versions else ""
            left = [x.label for x in self.versions]
            if result["hurt"]:
                return f"Python {v.label} is removed, but {', '.join(result['hurt'])} did not start. Open it and press Repair."
            return f"Python {v.label} is removed. " + (f"{', '.join(left)} checked, still working." if left else "")

        def undo(_):
            r = next((r for r in self.releases if r.version == v.version), None)
            return (lambda: self.bring_back(r, pins)) if r and v.kind in ("manager", "installer") else None
        self.do(f"Uninstalling Python {v.label}", work, done, undo)

    def bring_back(self, release, pins):
        def work(ctx):
            versions.install(ctx, release, self.store["installer"])
            got = next((x for x in versions.scan(ctx, False) if x.version == release.version), None)
            if got and pins:
                ctx.say(f"Installing {len(pins)} packages")
                packages.install(ctx, got.exe, pins)
            return versions.scan(ctx)

        def done(vs):
            self.versions = vs
            self.ver = next((v.key for v in vs if v.version == release.version), self.ver)
            self.read_projects()
            return f"Python {release.version} is back with its packages"
        self.do(f"Bringing back Python {release.version}", work, done)

    def make_default(self, v):
        flags = {x.key: x.default for x in self.versions}

        def work(ctx):
            state = versions.default_state()
            versions.set_default(ctx, v)
            return state

        def mark(which):
            for x in self.versions:
                x.default = which.get(x.key, False)

        def undo(state):
            return lambda: self.do("Undoing", lambda ctx: versions.restore_default(state),
                                   lambda _: (mark(flags), "The default is back the way it was")[-1])

        def done(_):
            mark({v.key: True})
            return f"Python {v.label} is now the default. Open a new terminal to use it."
        self.do("Changing the default", work, done, undo)

    def repair(self, v):
        def work(ctx):
            text = versions.repair(ctx, v)
            return text, versions.scan(ctx)

        def done(got):
            self.versions = got[1]
            return got[0]
        self.do(f"Checking Python {v.label}", work, done)

    # ------------------------------------------------------------ packages
    def _fresh(self, ctx, owner):
        if isinstance(owner, versions.PyVersion):
            new = dataclasses.replace(owner)
            versions.measure(new, ctx)
            return new
        return self._load(ctx, owner.path)

    def _swap(self, new):
        if isinstance(new, versions.PyVersion):
            self.versions = [new if v.key == new.key else v for v in self.versions]
        else:
            self.projects = [new if p.path == new.path else p for p in self.projects]

    @staticmethod
    def _name(owner):
        return f"Python {owner.label}" if isinstance(owner, versions.PyVersion) else owner.name

    def _usable(self, owner):
        if isinstance(owner, projects.Project) and owner.status != "ok":
            self.bar.error("This project's Python is missing. Pick another Python for it first.")
            return False
        return True

    def _change(self, owner, text, work, message, undo=None):
        def all_(ctx):
            work(ctx)
            return self._fresh(ctx, owner)

        def done(new):
            self._swap(new)
            return message(new) if callable(message) else message
        return self.do(text, all_, done, undo)

    def install_packages(self, owner, text):
        if not self._usable(owner):
            return
        try:
            specs = packages.parse_specs(text)
        except AppError as exc:
            self.bar.error(str(exc))
            return
        before = {p.key: p for p in owner.packages}
        helper = self.helper()

        def message(new):
            added = [p.name for p in new.packages if p.key not in before]
            if not added:
                return "Already installed"
            extra = len(added) - len(specs)
            return f"{', '.join(specs[:3])} installed in {self._name(owner)}" + (f", with {extra} it needs" if extra > 0 else "")
        if self._change(owner, f"Installing {', '.join(specs[:3])}", lambda ctx: packages.install(ctx, owner.exe, specs, helper=helper),
                        message, lambda new: self._undo_to(new, before)):
            self.panel().field.clear()

    def _undo_to(self, new, before):
        """Undo for installs and updates: drop what is new, put changed versions back."""
        now = {p.key: p for p in new.packages}
        added = [p.name for k, p in now.items() if k not in before]
        changed = [f"{p.name}=={p.version}" for k, p in before.items() if k not in now or now[k].version != p.version]
        if not added and not changed:
            return None

        def work(ctx):
            if added:
                packages.uninstall(ctx, new.exe, added, self.helper())
            if changed:
                packages.install(ctx, new.exe, changed, helper=self.helper())
        return lambda: self._change(new, "Undoing", work, "Put back the way it was")

    def update_packages(self, owner, chosen):
        if not self._usable(owner) or not chosen:
            return
        before = {p.key: p for p in owner.packages}
        names, helper = [p.name for p in chosen], self.helper()

        def message(new):
            n = sum(1 for p in new.packages if p.key in before and before[p.key].version != p.version)
            self.updates.get(getattr(new, "key", None) or new.path, {}).clear()
            return f"{n} package{'' if n == 1 else 's'} updated" if n else "Already up to date"
        self._change(owner, f"Updating {', '.join(names[:3])}", lambda ctx: packages.install(ctx, owner.exe, names, True, helper),
                     message, lambda new: self._undo_to(new, before))

    def check_updates(self, owner):
        if not owner or not self._usable(owner):
            return
        key = getattr(owner, "key", None) or owner.path

        def done(got):
            self.updates[key] = got
            n = len([k for k in got if any(p.key == k for p in owner.packages)])
            return f"{n} package{'' if n == 1 else 's'} can be updated. Look for the arrow." if n else "Every package is up to date"
        self.do(f"Checking for updates in {self._name(owner)}", lambda ctx: packages.outdated(ctx, owner.exe, self.helper()), done)

    def remove_packages(self, owner, chosen):
        if self.job or not self._usable(owner):
            return
        keys = {p.key for p in chosen}
        needed = packages.needed_by(owner.packages, keys)

        def go():
            pins = [f"{p.name}=={p.version}" for p in chosen]
            names, size, helper = [p.name for p in chosen], sum(p.size for p in chosen), self.helper()
            text = ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")

            def undo(new):
                return lambda: self._change(new, f"Putting back {text}",
                                            lambda ctx: packages.install(ctx, new.exe, pins, helper=self.helper()), f"{text} is back")
            self._change(owner, f"Uninstalling {text}", lambda ctx: packages.uninstall(ctx, owner.exe, names, helper),
                         f"{text} uninstalled, {files.human(size)} freed", undo)
        if needed or "pip" in keys:
            lines = [f"{next(p.name for p in chosen if p.key == k)} is needed by {', '.join(who[:4])}" + (f" and {len(who) - 4} more" if len(who) > 4 else "") + "."
                     for k, who in list(needed.items())[:4]]
            if "pip" in keys:
                lines.append("pip is the tool that installs packages. Without it you cannot add new ones until you press Repair.")
            sheets.Confirm(self, "Other packages need this", "\n".join(lines) + "\nThey may stop working.", "Uninstall anyway", go).open()
        elif len(chosen) > 5:
            sheets.Confirm(self, f"Uninstall {len(chosen)} packages?", f"This frees {files.human(sum(p.size for p in chosen))} in {self._name(owner)}. "
                           "You can undo it afterwards.", f"Uninstall {len(chosen)}", go, keep="Keep them").open()
        else:
            go()

    # ------------------------------------------------------------ projects
    def add_folder(self):
        path = QFileDialog.getExistingDirectory(self, "Choose a project folder", os.path.dirname(self.proj) if self.proj else os.path.expanduser("~"))
        if path:
            self.add_paths([path])

    def add_paths(self, paths):
        have = {files.norm(p.path) for p in self.projects}
        new = []
        for p in paths:
            p = os.path.normpath(p if os.path.isdir(p) else os.path.dirname(p))
            if os.path.isfile(os.path.join(p, "pyvenv.cfg")):    # the .venv itself was dropped
                p = os.path.dirname(p)
            if files.norm(p) not in have:
                have.add(files.norm(p))
                new.append(p)
            else:
                self.proj = next(x.path for x in self.projects if files.norm(x.path) == files.norm(p))
        if not new:
            self.pick_project(self.proj)
            self.bar.result("That project is already in the list")
            return
        self.store.data["hidden"] = [h for h in self.store["hidden"] if files.norm(h) not in {files.norm(p) for p in new}]

        def done(got):
            self.projects = sorted(self.projects + got, key=lambda p: p.name.lower())
            self.save_projects()
            self.pick_project(got[0].path)
            return f"{got[0].name} added" if len(got) == 1 else f"{len(got)} projects added"
        self.do("Reading the folder", lambda ctx: [self._load(ctx, p) for p in new], done)

    def find_projects(self):
        have = {files.norm(p.path) for p in self.projects} | {files.norm(p) for p in self.store["hidden"]}

        def done(got):
            self.projects = sorted(self.projects + got, key=lambda p: p.name.lower())
            self.save_projects()
            return f"{len(got)} new project{'' if len(got) == 1 else 's'} found" if got else "No new projects in your usual folders"
        self.do("Looking for projects", lambda ctx: [self._load(ctx, p) for p in projects.discover(ctx) if files.norm(p) not in have], done)

    def forget(self, p):
        if self.job:
            return
        keep = list(self.projects)
        self.projects = [x for x in self.projects if x.path != p.path]
        self.store.data["hidden"] = self.store["hidden"] + [p.path]
        self.proj = self.projects[0].path if self.projects else ""
        self.save_projects()
        self.gen += 1

        def back():
            self.projects, self.proj, self.undo_ = keep, p.path, None
            self.store.data["hidden"] = [h for h in self.store["hidden"] if h != p.path]
            self.save_projects()
            self.bar.result(f"{p.name} is back in the list")
            self.render()
        self.undo_ = back
        self.bar.result(f"{p.name} is off the list. Its files were not touched.", back)
        self.render()

    def _reload_project(self, ctx, p):
        return self._load(ctx, p.path)

    def create_venv(self, p, v):
        def work(ctx):
            projects.create(ctx, p.path, v.exe)
            return self._load(ctx, p.path)

        def done(new):
            self._swap(new)
            return f".venv created with Python {v.label}" + (", and requirements.txt installed" if len(new.packages) > 2 else "")

        def undo(new):
            return lambda: self.delete_venv(new)
        self.do(f"Creating a .venv for {p.name}", work, done, undo)

    def ask_rebuild(self, p, v):
        if not self.job:
            n = len(packages.pins(p.packages))
            sheets.Confirm(self, f"Move {p.name} to Python {v.label}?", f"This makes a new .venv and installs its {n} packages again. "
                           "The old one comes back by itself if anything fails.", f"Move to {v.label}", lambda: self.rebuild(p, v),
                           "refresh", "primary", "Not now").open()

    def rebuild(self, p, v):
        old = next((x for x in self.versions if x.short == p.short), None)

        def work(ctx):
            projects.rebuild(ctx, p, v.exe)
            return self._load(ctx, p.path)

        def done(new):
            self._swap(new)
            return f"{p.name} now uses Python {v.label}"
        self.do(f"Moving {p.name} to Python {v.label}", work, done, lambda new: (lambda: self.rebuild(new, old)) if old and p.status == "ok" else None)

    def ask_delete_venv(self, p):
        if not self.job:
            sheets.Confirm(self, f"Delete the .venv of {p.name}?", f"This moves its {len(p.packages)} packages ({files.human(p.size)}) to the Recycle Bin. "
                           "Your code is not touched.", "Delete .venv", lambda: self.delete_venv(p)).open()

    def delete_venv(self, p):
        base = next((v for v in self.versions if v.short == p.short), None)
        pins = packages.pins(p.packages)

        def work(ctx):
            projects.delete_venv(ctx, p)
            return self._load(ctx, p.path)

        def done(new):
            self._swap(new)
            return "The .venv is in the Recycle Bin. Your code is untouched."

        def undo(_):
            def again(ctx):
                projects.create(ctx, p.path, base.exe, p.venv_name, with_requirements=False)
                if pins:
                    ctx.say(f"Installing {len(pins)} packages")
                    packages.install(ctx, p.exe, pins)
                return self._load(ctx, p.path)
            return (lambda: self.do("Rebuilding the .venv", again, lambda new: (self._swap(new), "The .venv is back")[-1])) if base else None
        self.do("Deleting the .venv", work, done, undo)

    def open_project(self, p, what):
        try:
            projects.open_in(p, what)
        except AppError as exc:
            self.bar.error(str(exc))
        except OSError as exc:
            self.bar.error(f"Windows could not open it: {exc.strerror}")

    def how_to(self, p):
        sheets.HowTo(self, p).open()

    def export(self, p):
        path, _ = QFileDialog.getSaveFileName(self, "Save the package list", os.path.join(p.path, "requirements.txt"), "Text (*.txt)")
        if path:
            try:
                with open(path, "w", encoding="utf-8") as f:
                    f.write("\n".join(packages.pins(p.packages)) + "\n")
                self.bar.result(f"Saved {os.path.basename(path)}")
            except OSError as exc:
                self.bar.error(f"Could not save it: {exc.strerror}")

    # ------------------------------------------------------------ backups
    def load_backups(self):
        return backups.listing(self.store.backup_dir)

    def backup(self, items):
        if not items:
            self.bar.error("There are no projects to back up yet.")
            return
        folder = self.store.backup_dir

        def work(ctx):
            notes = []
            for p in items:
                ctx.say(f"Backing up {p.name}")
                try:
                    backups.make(ctx, p, folder)
                except AppError as exc:
                    notes.append(f"{p.name}: {exc}")
            return notes
        self.do("Backing up", work, lambda notes: notes[0] if notes else
                f"{items[0].name} is backed up" if len(items) == 1 else f"{len(items)} projects are backed up")

    def restore(self, b):
        short = ".".join(b.python.split(".")[:2])
        v = next((x for x in self.versions if x.short == short), None) or self.best()

        def work(ctx):
            return self._load(ctx, backups.restore(ctx, b, v.exe if v else None))

        def done(p):
            self.projects = sorted(self.projects + [p], key=lambda x: x.name.lower())
            self.save_projects()
            self.pick_project(p.path)
            return f"Restored to {p.path}"
        self.do(f"Restoring {b.name}", work, done)

    def drop_backup(self, b):
        self.do("Moving the backup to the Recycle Bin", lambda ctx: files.recycle(b.file), lambda _: "The backup is in the Recycle Bin")

    # ------------------------------------------------------------ health
    def fix_text(self, r):
        best = self.best()
        return {"venv": f"Move to {best.label}" if best else "", "path": "Remove", "cache": "Clean up", "pip": "Add pip",
                "needs": "Install"}.get(r["id"], "")

    def fix(self, r):
        if r["id"] == "venv":
            p = next(x for x in self.projects if x.path == r["project"])
            self.rebuild(p, self.best())
        elif r["id"] == "path":
            old = health.user_path()
            self.do("Cleaning PATH", lambda ctx: health.drop_from_path(r["entries"]), lambda _: "Dead PATH entries removed",
                    lambda _: lambda: self.do("Undoing", lambda ctx: health.write_path(old), lambda _: "PATH is back the way it was"))
        elif r["id"] == "cache":
            exe = self.helper()
            if exe:
                self.do("Deleting old downloads", lambda ctx: health.clear_pip_cache(ctx, exe), lambda _: "Old downloads deleted")
        elif r["id"] == "pip":
            self.repair(next(v for v in self.versions if v.key == r["version"]))
        elif r["id"] == "needs":
            owner = next((v for v in self.versions if v.key == r.get("version")), None) or next(p for p in self.projects if p.path == r.get("project"))
            helper = self.helper()
            self._change(owner, f"Installing {', '.join(r['names'][:3])}", lambda ctx: packages.install(ctx, owner.exe, r["names"], helper=helper),
                         f"{', '.join(r['names'][:3])} installed")

    # ------------------------------------------------------------ drag and drop
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and any(u.isLocalFile() for u in e.mimeData().urls()) and not self.sheet:
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        lists = [p for p in paths if os.path.basename(p).lower().startswith("requirements") and p.lower().endswith(".txt")]
        panel = self.panel()
        if lists and panel and panel.owner and panel.isVisible():
            owner, before, helper = panel.owner, {p.key: p for p in panel.owner.packages}, self.helper()
            if self._usable(owner):
                self._change(owner, "Installing from requirements.txt",
                             lambda ctx: packages.install(ctx, owner.exe, [], helper=helper, requirements=os.path.normpath(lists[0])),
                             f"Installed the list in {self._name(owner)}", lambda new: self._undo_to(new, before))
        elif paths:
            self.add_paths(paths)
