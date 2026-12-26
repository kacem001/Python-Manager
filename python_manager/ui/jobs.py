"""Slow work runs here, off the window's thread, so the window never freezes."""
from __future__ import annotations

import threading
import traceback

from PySide6.QtCore import QObject, Qt, Signal, Slot

from ..core.shell import AppError, Cancelled, Ctx


class Job(QObject):
    _said = Signal(str, int, int)
    _ended = Signal(str, object)

    def __init__(self, parent, work, say=None, done=None, failed=None, stopped=None):
        super().__init__(parent)
        self.calls = {"say": say, "done": done, "failed": failed, "stopped": stopped}
        self.work, self.ctx, self.running = work, Ctx(self._from_thread), True
        self._said.connect(self._on_said, Qt.ConnectionType.QueuedConnection)
        self._ended.connect(self._on_ended, Qt.ConnectionType.QueuedConnection)
        self.thread_ = threading.Thread(target=self._run, daemon=True)
        self.thread_.start()

    def _from_thread(self, text, step, pct):
        self._emit(self._said, text, step, pct)

    @staticmethod
    def _emit(signal, *args):
        try:
            signal.emit(*args)
        except RuntimeError:    # the window closed while this was running
            pass

    def _run(self):
        try:
            self._emit(self._ended, "done", self.work(self.ctx))
        except Cancelled:
            self._emit(self._ended, "stopped", None)
        except AppError as exc:
            self._emit(self._ended, "stopped" if self.ctx.cancelled else "failed", str(exc))
        except Exception as exc:
            traceback.print_exc()
            self._emit(self._ended, "stopped" if self.ctx.cancelled else "failed", f"Something unexpected went wrong: {exc}")

    @Slot(str, int, int)
    def _on_said(self, text, step, pct):
        if self.running and self.calls["say"]:
            self.calls["say"](text, step, pct)

    @Slot(str, object)
    def _on_ended(self, how, value):
        self.running = False
        call = self.calls[how]
        if call:
            call() if how == "stopped" else call(value)
        self.deleteLater()

    def cancel(self):
        threading.Thread(target=self.ctx.cancel, daemon=True).start()
