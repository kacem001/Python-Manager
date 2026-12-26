"""Draws every picture in the README. The Pythons and projects shown are made up.

Run:  .venv\\Scripts\\python docs\\make_images.py
"""
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ["PYTHON_MANAGER_DATA"] = tempfile.mkdtemp(prefix="pm-docs-")

from PySide6.QtCore import QPointF
from PySide6.QtGui import QFontMetricsF, QPainterPath
from PySide6.QtWidgets import QApplication

from python_manager.core import packages, projects, releases, versions
from python_manager.core.store import Store
from python_manager.ui import icons, sheets
from python_manager.ui.theme import DARK, GOOD, INK, LIGHT, VERSION, font, theme
from python_manager.ui.window import Window


# ---------------------------------------------------------------- drawings
def text(words, x, y, size, color, weight=600, title=False, right=False):
    """Text as outlines, so the app's own fonts show on GitHub too."""
    f = font(10, weight, title)
    f.setPixelSize(size)
    if right:
        x -= QFontMetricsF(f).horizontalAdvance(words)
    path = QPainterPath()
    path.addText(QPointF(x, y), f, words)
    out, i = [], 0
    while i < path.elementCount():
        e = path.elementAt(i)
        if e.isCurveTo():
            a, b = path.elementAt(i + 1), path.elementAt(i + 2)
            out.append(f"C{e.x:.1f} {e.y:.1f} {a.x:.1f} {a.y:.1f} {b.x:.1f} {b.y:.1f}")
            i += 3
        else:
            out.append(f"{'M' if e.isMoveTo() else 'L'}{e.x:.1f} {e.y:.1f}")
            i += 1
    return f'<path fill="{color}" d="{"".join(out)}"/>'


def icon(name, x, y, size, color, width=2):
    return (f'<path transform="translate({x} {y}) scale({size / 24})" d="{icons.PATHS[name]}" fill="none" stroke="{color}" '
            f'stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"/>')


def rect(x, y, w, h, r, color, more=""):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{color}" {more}/>'


def save(name, w, h, title, body):
    with open(os.path.join(HERE, name), "w", encoding="utf-8", newline="\n") as f:
        f.write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img">'
                f"<title>{title}</title>{''.join(body)}</svg>\n")


def tile(x, y, version, size, note, mark, color, ink=INK):
    return "".join((rect(x, y, 206, 142, 24, color), text(version, x + 20, y + 58, 46, ink, 800, True), icon(mark, x + 156, y + 20, 30, ink),
                    text(note, x + 20, y + 118, 20, ink), text(size, x + 186, y + 118, 20, ink, right=True)))


def banner(name, c):
    logo = rect(64, 62, 46, 46, 13, "#2f7fd1") + rect(87, 85, 46, 46, 13, "#ffd24a") + \
        '<path d="M100.500 108 L108 115.500 L121.500 100.500" fill="none" stroke="#14202e" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>'
    body = [rect(0, 0, 1200, 420, 34, c["bg"]), rect(640, 24, 536, 372, 28, c["panel"]), logo,
            text("Python", 62, 222, 82, c["ink"], 800, True), text("Manager", 62, 300, 82, c["ink"], 800, True),
            text("Remove one Python.", 64, 350, 25, c["muted"]), text("The others stay untouched.", 64, 382, 25, c["muted"]),
            tile(676, 62, "3.15", "2.4 GB", "Stays", "shield", VERSION["3.15"][0]),
            tile(902, 62, "3.14", "1.4 GB", "Stays", "shield", VERSION["3.14"][0]),
            tile(676, 224, "3.13", "880 MB", "Stays", "shield", VERSION["3.13"][0]),
            rect(903.5, 225.5, 203, 139, 23, "none", f'stroke="{c["field"]}" stroke-width="3" stroke-dasharray="9 9"'),
            f'<g transform="rotate(7 1040 300)">{tile(934, 236, "3.12", "1.2 GB", "Goes", "trash", c["red"], c["on_red"])}</g>']
    save(name, 1200, 420, "Python Manager. Remove one Python. The others stay untouched.", body)


def button(name, title, small, mark, color, ink):
    save(name, 330, 84, f"{title}, {small}", [rect(0, 0, 330, 84, 20, color), icon(mark, 24, 24, 36, ink), text(title, 78, 40, 24, ink, 700),
                                              text(small, 78, 64, 16, ink, 500)])


def drawings():
    banner("banner-light.svg", LIGHT)
    banner("banner-dark.svg", DARK)
    button("get-setup.svg", "Download Setup", "Installs the app, 18 MB", "down", "#1f66b0", "#ffffff")
    button("get-portable.svg", "Download Portable", "Nothing to install, 25 MB", "box", "#ffd24a", INK)
    for name, mark, color in (("versions", "layers", VERSION["3.15"][0]), ("install", "down", VERSION["3.12"][0]), ("packages", "grid", GOOD),
                              ("projects", "folder", VERSION["3.13"][0]), ("health", "pulse", VERSION["3.11"][0]),
                              ("backups", "archive", VERSION["3.10"][0])):
        save(f"icon-{name}.svg", 56, 56, name, [rect(0, 0, 56, 56, 16, color), icon(mark, 14, 14, 28, INK)])


# ---------------------------------------------------------------- screenshots
def pk(rows):
    return [packages.Package(n, v, int(mb * 1048576)) for n, v, mb in rows]


def project(name, version, rows, status="ok"):
    path = "C:\\Code\\" + name
    p = projects.Project(path, path + "\\.venv" if status != "none" else "", version, "C:\\Python\\" + version, status, pk(rows), 0)
    p.size, p.wanted = sum(x.size for x in p.packages), []
    return p


def screenshots(app):
    big = pk([("torch", "2.9.1", 520), ("scipy", "1.17.0", 118), ("opencv-python", "4.12.0", 108), ("pandas", "2.3.3", 70), ("sympy", "1.14.0", 70),
              ("plotly", "6.5.0", 56), ("numpy", "2.3.5", 52), ("scikit-learn", "1.8.0", 41), ("jupyterlab", "4.5.0", 38), ("matplotlib", "3.10.8", 31),
              ("SQLAlchemy", "2.0.44", 20), ("fonttools", "4.61.0", 17), ("pillow", "12.0.0", 16), ("networkx", "3.6", 16), ("pip", "25.3", 12),
              ("Flask", "3.1.2", 3), ("rich", "14.2.0", 3), ("requests", "2.32.5", 2)])
    w = Window(Store(), autostart=False)
    w.resize(1240, 800)
    w.starting = False
    w.versions = [versions.PyVersion(v, "C:\\Python\\" + v, "x", "manager", tag=v, default=i == 0, size=mb * 1048576, packages=big[i:])
                  for i, (v, mb) in enumerate((("3.14.1", 1420), ("3.13.11", 880), ("3.12.10", 640), ("3.11.9", 410)))]
    w.projects = [project("chat-bot", "3.14.1", [("aiogram", "3.23.0", 6), ("pip", "25.3", 12)]),
                  project("homework", "", [], "none"),
                  project("old-game", "3.11.9", [("pygame", "2.6.1", 28), ("pip", "25.3", 12)]),
                  project("sales-report", "3.14.1", [("pandas", "2.3.3", 70), ("numpy", "2.3.5", 52), ("matplotlib", "3.10.8", 31), ("pillow", "12.0.0", 16),
                                                     ("fonttools", "4.61.0", 17), ("pip", "25.3", 12), ("openpyxl", "3.1.5", 2), ("pytz", "2025.2", 1)]),
                  project("web-shop", "3.13.11", [("Django", "5.2.9", 30), ("pillow", "12.0.0", 16), ("pip", "25.3", 12), ("sqlparse", "0.5.4", 1)])]
    w.releases = [releases.Release(v, v + "-64", False) for v in
                  ("3.14.3", "3.14.2", "3.14.1", "3.13.12", "3.13.11", "3.13.10", "3.12.10", "3.12.9", "3.11.9", "3.10.11")]
    w.checks = [dict(id="cache", bad=True, title="640 MB of old downloads", text="pip keeps copies of what it downloaded. They are safe to delete."),
                dict(id="needs", bad=True, title="web-shop is missing asgiref", text="Django needs it to work."),
                dict(id="venv", bad=False, title="Every project has its Python", text="All .venvs can start."),
                dict(id="path", bad=False, title="PATH is clean", text="Every Python entry leads to a real folder."),
                dict(id="pip", bad=False, title="pip is ready", text="You can install packages in every version.")]
    w.nav["health"].set_count(2)
    w.ver, w.proj = w.versions[0].key, w.projects[3].path
    w.show()

    def snap(name, close_up=False):
        end = time.time() + .9
        while time.time() < end:
            app.processEvents()
        picture = w.grab()
        if close_up:    # just the sheet, in the same shape as the other pictures
            r = w.sheet.area.geometry()
            high = max(r.height() + 60, round((r.width() + 60) * 800 / 1240))
            wide = round(high * 1240 / 800)
            k = picture.devicePixelRatio()
            picture = picture.copy(*(round(n * k) for n in (r.center().x() - wide / 2, r.center().y() - high / 2, wide, high)))
        picture.save(os.path.join(HERE, name + ".png"))

    for mode in ("light", "dark"):
        w.set_theme(mode)
        w.go("versions")
        snap(f"versions-{mode}")
        w.go("projects")
        snap(f"projects-{mode}")
    w.set_theme("light")
    w.go("versions")
    sheets.Install(w, "3.1").open()
    snap("install", True)
    w.sheet.close_()
    old = w.versions[3]
    sheets.Uninstall(w, old, [w.projects[2]], w.versions[0]).open()
    snap("uninstall", True)
    w.sheet.close_()
    w.set_theme("dark")
    w.go("health")
    snap("health")
    w.close()


if __name__ == "__main__":
    app = QApplication([])
    app.setStyle("Fusion")
    theme.start("light")
    drawings()
    screenshots(app)
