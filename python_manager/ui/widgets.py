"""The custom pieces: cards, storage bar, package tiles, ring and messages."""
from __future__ import annotations

import math

from PySide6.QtCore import (Property, QEasingCurve, QEvent, QPoint, QPropertyAnimation, QRect, QRectF, QSize, Qt,
                            QVariantAnimation, Signal)
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractButton, QApplication, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel,
                               QLayout, QPushButton, QSizePolicy, QToolTip, QVBoxLayout, QWidget)

from ..core.files import human
from . import icons
from .theme import INK, font, theme

FOCUS = "#ff9d1c"


def motion() -> bool:
    """Follows the Windows setting 'Show animations'."""
    return QApplication.isEffectEnabled(Qt.UIEffect.UI_AnimateMenu) or QApplication.isEffectEnabled(Qt.UIEffect.UI_AnimateCombo)


def ms(n: int) -> int:
    return n if motion() else 0


def label(text="", size=10.5, weight=400, title=False, role="", wrap=False) -> QLabel:
    w = QLabel(text)
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setFont(font(size, weight, title))
    # The app style sheet would otherwise reset the font family.
    w.setStyleSheet(f"font-family: '{'Bricolage Grotesque' if title else 'Figtree'}'; font-size: {size}pt; font-weight: {weight};")
    if role:
        w.setProperty("role", role)
    w.setWordWrap(wrap)
    return w


class Btn(QPushButton):
    def __init__(self, text="", icon="", kind="", tip="", click=None):
        super().__init__()
        self.icon_name, self.kind = icon, kind
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setIconSize(QSize(18, 18))
        if kind:
            self.setProperty("kind", kind)
        if tip:
            self.setToolTip(tip)
        self.setText(text)
        self.setAccessibleName(text or tip)
        if click:
            self.clicked.connect(lambda *_: click())
        theme.changed.connect(self.tint)
        self.toggled.connect(self.tint)
        self.tint()

    def setText(self, text):
        # A style sheet cannot set the gap between icon and text.
        super().setText(f"  {text}" if text and self.icon_name else text)

    def set_icon(self, name):
        self.icon_name = name
        self.tint()

    def tint(self, *_):
        if not self.icon_name:
            return
        c = theme.c
        color = {"primary": c["on_blue"], "danger": c["on_red"], "outline": c["red"]}.get(self.kind, c["ink"])
        if self.kind == "nav" and self.isChecked():
            color = c["on_blue"]
        if not self.isEnabled():
            color = c["field"]
        self.setIcon(icons.icon(self.icon_name, color, 18))

    def changeEvent(self, e):
        if e.type() == QEvent.Type.EnabledChange:
            self.tint()
        super().changeEvent(e)


class NavBtn(Btn):
    """Sidebar button with an optional count."""
    count = 0

    def set_count(self, n):
        self.count = n
        self.update()

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.count:
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            r = QRectF(self.width() - 38, self.height() / 2 - 11, 26, 22)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#ffd24a"))
            p.drawRoundedRect(r, 11, 11)
            p.setPen(QColor(INK))
            p.setFont(font(9.5, 700))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, str(self.count))


class Tile(QAbstractButton):
    """Base for painted buttons: hover lift, focus ring and a pointer cursor."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._lift = 0.0
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._anim = QPropertyAnimation(self, b"lift", self)
        theme.changed.connect(self.update)

    def get_lift(self):
        return self._lift

    def set_lift(self, v):
        self._lift = v
        self.update()

    lift = Property(float, get_lift, set_lift)

    def _to(self, v):
        self._anim.stop()
        self._anim.setDuration(ms(130))
        self._anim.setEndValue(v)
        self._anim.start()

    def enterEvent(self, e):
        self._to(1.0)

    def leaveEvent(self, e):
        self._to(0.0)

    def body(self) -> QRectF:
        return QRectF(3, 5 - 3 * self._lift, self.width() - 6, self.height() - 8)

    def frame(self, p: QPainter, fill: str, edge: str | None, radius=16, dash=False):
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = self.body()
        color = FOCUS if self.hasFocus() else edge
        pen = QPen(QColor(color), 1.6 if dash and not self.hasFocus() else 3) if color else QPen(Qt.PenStyle.NoPen)
        if dash and not self.hasFocus():
            pen.setStyle(Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.setBrush(QColor(fill) if fill else Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r, radius, radius)
        return r

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()
        else:
            super().keyPressEvent(e)


def cut(text: str, f, width: float) -> str:
    return QFontMetricsF(f).elidedText(text, Qt.TextElideMode.ElideRight, max(0, width))


def draw(p, text, f, color, x, y, w, align=Qt.AlignmentFlag.AlignLeft):
    """Draw one line with its top at y. Returns the line height."""
    p.setFont(f)
    p.setPen(QColor(color))
    h = QFontMetricsF(f).height()
    p.drawText(QRectF(x, y, w, h), align | Qt.AlignmentFlag.AlignVCenter, cut(text, f, w))
    return h


class VersionCard(Tile):
    def __init__(self, title, color, icon, left, right, on, tip=""):
        super().__init__()
        self.d = (title, color, icon, left, right, on)
        self.setFixedHeight(112)
        self.setToolTip(tip)
        self.setAccessibleName(f"Python {title}, {left}, {right}")

    def paintEvent(self, _):
        title, color, icon, left, right, on = self.d
        p = QPainter(self)
        r = self.frame(p, color, theme.c["ink"] if on else None)
        big = font(27 if len(title) < 6 else 18, 800, True)
        draw(p, title, big, INK, r.x() + 16, r.y() + 8, r.width() - 64)
        icons.paint(p, icon, INK, r.right() - 40, r.y() + 18, 24)
        f = font(10.5, 600)
        half = QFontMetricsF(f).horizontalAdvance(right) + 6
        draw(p, left, f, INK, r.x() + 16, r.bottom() - 32, r.width() - 36 - half)
        draw(p, right, f, INK, r.right() - 16 - half, r.bottom() - 32, half, Qt.AlignmentFlag.AlignRight)


class ProjectCard(Tile):
    def __init__(self, name, note, icon, color, badge, on, tip=""):
        super().__init__()
        self.d = (name, note, icon, color, badge, on)
        self.setFixedHeight(122)
        self.setToolTip(tip)
        self.setAccessibleName(f"{name}, {note}")

    def paintEvent(self, _):
        name, note, icon, color, badge, on = self.d
        p = QPainter(self)
        r = self.frame(p, theme.c["soft"], theme.c["blue"] if on else None)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(color))
        p.drawRoundedRect(QRectF(r.x() + 14, r.y() + 13, 40, 40), 11, 11)
        icons.paint(p, icon, INK, r.x() + 24, r.y() + 23, 20)
        f = font(10, 700)
        w = QFontMetricsF(f).horizontalAdvance(badge) + 20
        b = QRectF(r.right() - 14 - w, r.y() + 20, w, 26)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(color))
        p.drawRoundedRect(b, 13, 13)
        p.setPen(QColor(INK))
        p.setFont(f)
        p.drawText(b, Qt.AlignmentFlag.AlignCenter, badge)
        draw(p, name, font(11.5, 700), theme.c["ink"], r.x() + 14, r.y() + 62, r.width() - 28)
        draw(p, note, font(10), theme.c["muted"], r.x() + 14, r.y() + 83, r.width() - 28)


class AddCard(Tile):
    def __init__(self, text, icon="folderPlus"):
        super().__init__()
        self.d = (text, icon)
        self.setFixedHeight(122)
        self.setAccessibleName(text)

    def paintEvent(self, _):
        p = QPainter(self)
        r = self.frame(p, theme.c["soft"] if self._lift > .5 else "", theme.c["field"], dash=True)
        icons.paint(p, self.d[1], theme.c["ink"], r.center().x() - 14, r.y() + 26, 28)
        draw(p, self.d[0], font(10.5, 600), theme.c["ink"], r.x() + 6, r.y() + 64, r.width() - 12, Qt.AlignmentFlag.AlignHCenter)


class Chip(Tile):
    """A coloured version chip."""

    def __init__(self, text, color, on=False, big=False, tip=""):
        super().__init__()
        self.d = (text, color, on)
        self.f = font(15 if big else 11, 700, big)
        self.setFixedSize(int(QFontMetricsF(self.f).horizontalAdvance(text)) + (48 if big else 34), 58 if big else 48)
        self.setAccessibleName(tip or text)
        self.setToolTip(tip)

    def paintEvent(self, _):
        p = QPainter(self)
        r = self.frame(p, self.d[1], theme.c["ink"] if self.d[2] else None, 12)
        p.setFont(self.f)
        p.setPen(QColor(INK))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, self.d[0])


class ActionTile(Tile):
    """Icon above a word."""

    def __init__(self, text, icon, click):
        super().__init__()
        self.d = (text, icon)
        self.setFixedHeight(80)
        self.setAccessibleName(text)
        self.clicked.connect(lambda *_: click())

    def paintEvent(self, _):
        p = QPainter(self)
        r = self.frame(p, theme.c["soft2" if self._lift > .5 else "soft"], None, 12)
        icons.paint(p, self.d[1], theme.c["ink"], r.center().x() - 12, r.y() + 13, 24)
        draw(p, self.d[0], font(10, 600), theme.c["ink"], r.x() + 4, r.y() + 42, r.width() - 8, Qt.AlignmentFlag.AlignHCenter)


class RowTile(Tile):
    """A row with a coloured icon and an arrow."""

    def __init__(self, text, icon, color, click):
        super().__init__()
        self.d = (text, icon, color)
        self.setFixedHeight(62)
        self.setAccessibleName(text)
        self.clicked.connect(lambda *_: click())

    def paintEvent(self, _):
        p = QPainter(self)
        r = self.frame(p, theme.c["soft"], None, 12)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self.d[2]))
        p.drawRoundedRect(QRectF(r.x() + 10, r.y() + 9, 36, 36), 10, 10)
        icons.paint(p, self.d[1], INK, r.x() + 18, r.y() + 17, 20)
        draw(p, self.d[0], font(10.5, 600), theme.c["ink"], r.x() + 58, r.y() + 18, r.width() - 94)
        icons.paint(p, "right", theme.c["ink"], r.right() - 28, r.y() + 18, 18)


class StorageBar(QWidget):
    picked = Signal(str)

    def __init__(self):
        super().__init__()
        self.setFixedHeight(28)
        self.setMouseTracking(True)
        self.parts, self.shown, self.start = [], [], {}
        self.anim = QVariantAnimation(self, startValue=0.0, endValue=1.0)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.anim.valueChanged.connect(lambda *_: self.update())
        theme.changed.connect(self.update)

    def set(self, parts):   # (key, color, size, tip)
        self.start = {k: s for k, _, s, _ in self.now()}
        self.parts = parts
        self.anim.stop()
        self.anim.setDuration(ms(450))
        self.anim.start()

    def now(self):
        t = self.anim.currentValue()
        t = 1.0 if t is None or self.anim.state() == QVariantAnimation.State.Stopped else t
        return [(k, c, self.start.get(k, 0) * (1 - t) + s * t, tip) for k, c, s, tip in self.parts]

    def rects(self):
        now = self.now()
        total, x, out = sum(s for _, _, s, _ in now) or 1, 0.0, []
        room = self.width() - 3 * (len(now) - 1) - 24 * len(now)
        for k, c, s, tip in now:
            w = 24 + max(0, room) * s / total
            out.append((QRectF(x, 0, w, self.height()), k, c, tip))
            x += w + 3
        return out

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()), 8, 8)
        p.setClipPath(clip)
        if not self.parts:
            p.fillRect(self.rect(), QColor(theme.c["soft"]))
        for r, _, c, _ in self.rects():
            p.fillRect(r, QColor(c))

    def mouseMoveEvent(self, e):
        hit = next((h for h in self.rects() if h[0].contains(e.position())), None)
        self.setCursor(Qt.CursorShape.PointingHandCursor if hit else Qt.CursorShape.ArrowCursor)
        if hit:
            QToolTip.showText(e.globalPosition().toPoint(), hit[3], self)

    def mousePressEvent(self, e):
        for r, k, _, _ in self.rects():
            if r.contains(e.position()):
                self.picked.emit(k)
                return


def split(items, x, y, w, h, out):
    """Lay out (key, weight) pairs, biggest first, as tiles that stay close to square."""
    if not items:
        return
    if len(items) == 1:
        out[items[0][0]] = QRectF(x, y, w, h)
        return
    total = sum(s for _, s in items)
    a, n = 0.0, 0
    while n < len(items) - 1 and (n == 0 or a + items[n][1] * .8 < total / 2):
        a += items[n][1]
        n += 1
    r = a / total
    if w > h * 1.15:
        split(items[:n], x, y, w * r, h, out)
        split(items[n:], x + w * r, y, w * (1 - r), h, out)
    else:
        split(items[:n], x, y, w, h * r, out)
        split(items[n:], x, y + h * r, w, h * (1 - r), out)


MORE, BACK = "\0more", "\0back"


class TreeMap(QWidget):
    """Packages as tiles. Click or use the arrow keys and Space to select."""
    selection = Signal()

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(360)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setAccessibleName("Packages as tiles. Use the list view for a screen reader.")
        self.pkgs, self.colors, self.updates = [], ("#ccc",) * 3, {}
        self.selected: set[str] = set()
        self.small = False
        self.rects, self.old, self.gone = {}, {}, {}
        self.hover = self.cursor_ = None
        self.anim = QVariantAnimation(self, startValue=0.0, endValue=1.0)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.anim.valueChanged.connect(lambda *_: self.update())
        theme.changed.connect(self.update)

    # ---- content
    def set(self, pkgs, colors, updates=None, fresh=False):
        """`fresh` means another Python or project, so nothing is carried over."""
        if fresh:
            self.small, self.selected = False, set()
        old_pkgs = {p.key: p for p in self.pkgs}
        self.pkgs, self.colors, self.updates = pkgs, colors, updates or {}
        self.selected &= {p.key for p in pkgs}
        self.place(True, {} if fresh else old_pkgs)

    def shown(self):
        """The tiles to draw, plus how many small packages are folded into one."""
        room = max(6, int(self.width() * self.height() / 9500))
        if len(self.pkgs) <= room:
            self.small = False
            return self.pkgs, 0
        head = self.pkgs[:room - 1]
        return (self.pkgs[room - 1:][:room * 3], 0) if self.small else (head, len(self.pkgs) - len(head))

    def place(self, animate, old_pkgs=None):
        pkgs, more = self.shown()
        top = math.sqrt(pkgs[0].size) if pkgs else 1
        # A project with two packages should not get two giant tiles.
        wide = self.width() * min(1.0, .3 + .16 * len(pkgs))
        area = max(1, wide * self.height())
        items = []
        for p in pkgs:
            items.append((p.key, max(math.sqrt(p.size) / top, .13 if len(pkgs) < 14 else .2)))
        if more:
            items.append((MORE, .34))
        if self.small:
            items.append((BACK, .5))
        items.sort(key=lambda i: -i[1])
        # A tile must be big enough to read and to click.
        for _ in range(4):
            total = sum(s for _, s in items) or 1
            items = [(k, max(s, total * 5200 / area)) for k, s in items]
        out = {}
        split(items, 0, 0, wide, self.height(), out)
        self.old = self.now() if animate else {}
        self.gone = {k: (r, old_pkgs[k]) for k, r in self.old.items() if k not in out and old_pkgs and k in old_pkgs} if animate else {}
        self.rects = out
        self.by_key = {p.key: p for p in self.pkgs}
        self.more_count = more
        self.anim.stop()
        self.anim.setDuration(ms(420) if animate else 0)
        self.anim.start()
        self.update()

    def progress(self):
        v = self.anim.currentValue()
        return 1.0 if self.anim.state() == QVariantAnimation.State.Stopped or v is None else v

    def now(self):
        t, out = self.progress(), {}
        for k, r in self.rects.items():
            o = self.old.get(k)
            if o is None:
                g = (1 - t) / 2
                out[k] = r.adjusted(r.width() * g, r.height() * g, -r.width() * g, -r.height() * g)
            else:
                out[k] = QRectF(o.x() + (r.x() - o.x()) * t, o.y() + (r.y() - o.y()) * t,
                                o.width() + (r.width() - o.width()) * t, o.height() + (r.height() - o.height()) * t)
        return out

    def resizeEvent(self, e):
        self.place(False)

    # ---- drawing
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        t = self.progress()
        if t < 1:
            for r, pkg in self.gone.values():
                p.setOpacity(1 - t)
                g = t / 2
                self.tile(p, pkg.key, r.adjusted(r.width() * g, r.height() * g, -r.width() * g, -r.height() * g), pkg, 0)
            p.setOpacity(1)
        for i, (k, r) in enumerate(self.now().items()):
            self.tile(p, k, r, self.by_key.get(k), i)

    def tile(self, p, key, r, pkg, i):
        r = r.adjusted(2, 2, -2, -2)
        if r.width() < 6 or r.height() < 6:
            return
        c = theme.c
        on = key in self.selected
        if key in (MORE, BACK):
            fill, ink = c["soft2"], c["ink"]
            name, note = (f"{self.more_count} more", "small ones") if key == MORE else ("Back", "to the big ones")
            icon = "tiles" if key == MORE else "left"
        else:
            fill, ink = (c["ink"], c["panel"]) if on else (self.colors[sum(map(ord, key)) % 3], INK)
            name, note = pkg.name, human(pkg.size)
            icon = "check" if on else icons.for_package(key)
        color = QColor(fill)
        if key == self.hover and not on:
            color = color.lighter(107) if not (theme.dark and key in (MORE, BACK)) else color.lighter(120)
        p.setPen(QPen(QColor(FOCUS), 3) if self.hasFocus() and key == self.cursor_ else Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawRoundedRect(r, 10, 10)
        p.save()
        p.setClipRect(r)
        big = r.width() > 150 and r.height() > 130
        pad = 14 if big else 8
        inner = r.width() - 2 * pad
        f = font(17 if big else 10.5 if r.width() > 84 else 9.5, 700)
        if QFontMetricsF(f).horizontalAdvance(name) > inner:
            f = font(12 if big else 8.5, 700)
        f2 = font(10 if r.width() > 84 else 9)
        h1, h2 = QFontMetricsF(f).height(), QFontMetricsF(f2).height()
        y = r.bottom() - pad - h1 - h2 + 1
        size = 36 if big else 20
        if y - r.y() > size + pad:
            icons.paint(p, icon, ink, r.x() + pad, r.y() + pad, size)
            if key in self.updates and not on and inner > size + 24:
                icons.paint(p, "up", ink, r.right() - pad - 16, r.y() + pad, 16)
        if y < r.y() + 2:
            y = r.center().y() - h1 / 2
            draw(p, name, f, ink, r.x() + pad, y, inner)
        else:
            draw(p, name, f, ink, r.x() + pad, y, inner)
            draw(p, note, f2, ink, r.x() + pad, y + h1 - 1, inner)
        p.restore()

    # ---- input
    def at(self, pos):
        return next((k for k, r in self.rects.items() if r.contains(pos)), None)

    def mouseMoveEvent(self, e):
        k = self.at(e.position())
        if k != self.hover:
            self.hover = k
            self.setCursor(Qt.CursorShape.PointingHandCursor if k else Qt.CursorShape.ArrowCursor)
            pkg = self.by_key.get(k)
            if pkg:
                new = self.updates.get(k)
                self.setToolTip(f"{pkg.name} {pkg.version}, {human(pkg.size)}" + (f"\nUpdate to {new}" if new else ""))
            else:
                self.setToolTip("")
            self.update()

    def leaveEvent(self, _):
        self.hover = None
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.press(self.at(e.position()))

    def press(self, k):
        if not k:
            return
        self.cursor_ = k
        if k in (MORE, BACK):
            self.small = k == MORE
            self.cursor_ = None
            self.place(True)
            return
        self.selected ^= {k}
        self.update()
        self.selection.emit()

    def focusInEvent(self, e):
        if self.cursor_ not in self.rects and e.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason):
            self.cursor_ = next(iter(self.rects), None)
        self.update()

    def focusOutEvent(self, _):
        self.update()

    def keyPressEvent(self, e):
        move = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}.get(e.key())
        if e.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.press(self.cursor_)
        elif e.key() == Qt.Key.Key_A and e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.selected = {p.key for p in self.pkgs}
            self.update()
            self.selection.emit()
        elif move and self.rects:
            here = self.rects.get(self.cursor_) or next(iter(self.rects.values()))
            best = None
            for k, r in self.rects.items():
                dx, dy = r.center().x() - here.center().x(), r.center().y() - here.center().y()
                along, side = dx * move[0] + dy * move[1], abs(dx * move[1]) + abs(dy * move[0])
                if along > 1 and (best is None or along + 2 * side < best[0]):
                    best = (along + 2 * side, k)
            if best:
                self.cursor_ = best[1]
                self.update()
        else:
            super().keyPressEvent(e)


class Ring(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(210, 210)
        self.good, self.total, self.v = 0, 1, 0.0
        self.anim = QVariantAnimation(self)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.anim.valueChanged.connect(self._step)
        theme.changed.connect(self.update)

    def _step(self, v):
        self.v = v
        self.update()

    def set(self, good, total):
        self.good, self.total = good, total
        self.setAccessibleName(f"{good} of {total} checks passed")
        self.anim.stop()
        self.anim.setStartValue(float(self.v))
        self.anim.setEndValue(good / max(1, total))
        self.anim.setDuration(ms(600))
        self.anim.start()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(16, 16, 178, 178)
        p.setPen(QPen(QColor(theme.c["soft2"]), 22))
        p.drawEllipse(r)
        color = "#3dbb82" if self.good == self.total else "#f5bd22"
        p.setPen(QPen(QColor(color), 22, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        if self.v > 0:
            p.drawArc(r, 90 * 16, int(-self.v * 360 * 16))
        draw(p, f"{self.good}/{self.total}", font(28, 800, True), theme.c["ink"], 30, 66, 150, Qt.AlignmentFlag.AlignHCenter)
        draw(p, "checks passed", font(10), theme.c["muted"], 30, 112, 150, Qt.AlignmentFlag.AlignHCenter)


class Badge(QWidget):
    """A coloured square with an icon."""

    def __init__(self, icon, color, size=44):
        super().__init__()
        self.d = (icon, color)
        self.setFixedSize(size, size)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self.d[1]))
        s = self.width()
        p.drawRoundedRect(QRectF(0, 0, s, s), s * .27, s * .27)
        icons.paint(p, self.d[0], INK, s * .27, s * .27, round(s * .46))


class IconLabel(QWidget):
    def __init__(self, icon, size=24, role="ink"):
        super().__init__()
        self.d = (icon, role)
        self.setFixedSize(size, size)
        theme.changed.connect(self.update)

    def paintEvent(self, _):
        icons.paint(QPainter(self), self.d[0], theme.c[self.d[1]], 0, 0, self.width())


class Flow(QLayout):
    """Equal cards that fill each row and wrap when the window gets narrow. `fit` keeps each item's own width."""

    def __init__(self, min_width=180, gap=8, fit=False):
        super().__init__()
        self.items, self.min_width, self.fit = [], min_width, fit
        self.setSpacing(gap)
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self.items.append(item)

    def count(self):
        return len(self.items)

    def itemAt(self, i):
        return self.items[i] if 0 <= i < len(self.items) else None

    def takeAt(self, i):
        return self.items.pop(i) if 0 <= i < len(self.items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._place(QRect(0, 0, w, 0), False)

    def setGeometry(self, r):
        super().setGeometry(r)
        self._place(r, True)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        h = max((i.minimumSize().height() for i in self.items), default=0)
        return QSize(self.min_width if not self.fit else 40, h)

    def _place(self, r, move):
        gap, x, y, row = self.spacing(), r.x(), r.y(), 0
        cols = max(1, (r.width() + gap) // (self.min_width + gap))
        if not self.fit and self.items:
            cols = min(cols, max(len(self.items), 3))
        width = (r.width() - gap * (cols - 1)) // cols
        for item in self.items:
            size = item.sizeHint()
            w = size.width() if self.fit else width
            h = item.heightForWidth(w) if item.hasHeightForWidth() else max(size.height(), item.minimumSize().height())
            if item.isEmpty():      # just added, so Qt still counts it as hidden
                kid = item.widget()
                w = max(kid.sizeHint().width(), kid.minimumWidth()) if self.fit else width
                h = kid.heightForWidth(w) if kid.hasHeightForWidth() else max(kid.sizeHint().height(), kid.minimumHeight())
            if x > r.x() and x + w > r.right() + 1:
                x, y, row = r.x(), y + row + gap, 0
            if move:
                item.setGeometry(QRect(QPoint(x, y), QSize(w, h)))
            x, row = x + w + gap, max(row, h)
        return y + row - r.y()


def clear(layout):
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().hide()
            item.widget().deleteLater()
        elif item.layout():
            clear(item.layout())


def box(name="soft") -> QFrame:
    f = QFrame()
    f.setObjectName(name)
    return f


def shadow(w):
    s = QGraphicsDropShadowEffect(w)
    s.setBlurRadius(40)
    s.setOffset(0, 10)
    s.setColor(QColor(0, 0, 0, 110))
    w.setGraphicsEffect(s)


class Bar(QFrame):
    """The dark strip at the bottom: a running job with Cancel, or a result with Undo."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("bar")
        self.setStyleSheet("#bar{background:#14202e;border-radius:16px;border:1px solid #3a4c62}"
                           "#bar QLabel{color:#ffffff}"
                           "#bar QPushButton{background:#2b3c50;border:0;color:#ffffff}"
                           "#bar QPushButton:hover{background:#3a4e66}"
                           "#bar QPushButton[kind=undo]{background:#ffd24a;color:#14202e}"
                           "#bar QPushButton:focus{border:2px solid #ff9d1c}"
                           "#bar QProgressBar{background:#2b3c50}#bar QProgressBar::chunk{background:#7ab8f5}")
        from PySide6.QtWidgets import QProgressBar
        row = QHBoxLayout(self)
        row.setContentsMargins(18, 9, 9, 9)
        row.setSpacing(12)
        self.mark = QLabel()
        self.text = label("", 10.5, 600, wrap=True)
        self.prog = QProgressBar()
        self.prog.setTextVisible(False)
        mid = QVBoxLayout()
        mid.setSpacing(7)
        mid.addWidget(self.text)
        mid.addWidget(self.prog)
        self.act = QPushButton()
        self.act.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_ = QPushButton()
        self.close_.setFixedWidth(40)
        self.close_.setIcon(icons.icon("x", "#ffffff", 16))
        self.close_.setAccessibleName("Dismiss")
        self.close_.clicked.connect(self.hide)
        row.addWidget(self.mark)
        row.addLayout(mid, 1)
        row.addWidget(self.act)
        row.addWidget(self.close_)
        self.go = None
        self.act.clicked.connect(self._act)
        shadow(self)
        self.hide()

    def _act(self):
        if self.go:
            self.go()

    def _show(self, icon, color, text, act, go, busy):
        self.mark.setPixmap(icons.pixmap(icon, color, 20))
        self.text.setText(text)
        self.act.setText(act or "")
        self.act.setVisible(bool(act))
        self.act.setProperty("kind", "undo" if act == "Undo" else "")
        self.act.style().polish(self.act)
        self.go = go
        self.prog.setVisible(busy)
        self.close_.setVisible(not busy)
        self.place()
        self.show()
        self.raise_()

    def busy(self, text, cancel):
        self.prog.setRange(0, 0)
        self._show("refresh", "#7ab8f5", text, "Cancel", cancel, True)

    def progress(self, text, pct):
        self.text.setText(text)
        self.prog.setRange(0, 100 if pct >= 0 else 0)
        if pct >= 0:
            self.prog.setValue(pct)
        self.place()

    def result(self, text, undo=None):
        self._show("check", "#74d6a7", text, "Undo" if undo else "", undo, False)

    def error(self, text):
        self._show("alert", "#ffb3a8", text, "", None, False)

    def place(self):
        parent = self.parentWidget()
        w = min(560, parent.width() - 40)
        self.setFixedWidth(w)
        h = max(62, self.layout().heightForWidth(w) if self.layout().hasHeightForWidth() else self.sizeHint().height())
        self.setGeometry((parent.width() - w) // 2, parent.height() - h - 22, w, h)
