"""Running other programs safely: no console flashes, cancellable, with readable errors."""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import threading

NO_WINDOW = 0x08000000


class AppError(Exception):
    """A problem we can explain to the user in one sentence."""


class Cancelled(Exception):
    pass


class Ctx:
    """Carries progress out of a job, and a cancel request into it."""

    def __init__(self, on_say=None):
        self._on_say = on_say
        self._stop = threading.Event()
        self._proc: subprocess.Popen | None = None
        self._lock = threading.Lock()

    def say(self, text: str, step: int = -1, pct: int = -1) -> None:
        if self._on_say:
            self._on_say(text, step, pct)

    def check(self) -> None:
        if self._stop.is_set():
            raise Cancelled()

    @property
    def cancelled(self) -> bool:
        return self._stop.is_set()

    def cancel(self) -> None:
        self._stop.set()
        with self._lock:
            proc = self._proc
        if proc and proc.poll() is None:
            # /T also stops the children, such as pip's build processes.
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                           capture_output=True, creationflags=NO_WINDOW)

    def _track(self, proc) -> None:
        with self._lock:
            self._proc = proc


def clean_env() -> dict[str, str]:
    """The user's environment without anything that would confuse another Python."""
    env = {k: v for k, v in os.environ.items()
           if k.upper() not in {"PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "__PYVENV_LAUNCHER__",
                                "TCL_LIBRARY", "TK_LIBRARY", "QT_PLUGIN_PATH"} and not k.startswith("_PYI")
           and k != "_MEIPASS2"}
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        parts = env.get("PATH", "").split(os.pathsep)
        env["PATH"] = os.pathsep.join(p for p in parts if not p.lower().startswith(bundle.lower()))
    env.update(PYTHONUTF8="1", PYTHONIOENCODING="utf-8", PIP_DISABLE_PIP_VERSION_CHECK="1",
               PIP_NO_INPUT="1", PIP_NO_COLOR="1", NO_COLOR="1")
    return env


def neutral_dir() -> str:
    """An empty folder to run in, so a project's own files (say, json.py) are never imported by pip."""
    path = os.path.join(tempfile.gettempdir(), "python-manager-run")
    os.makedirs(path, exist_ok=True)
    return path


def run(cmd, ctx: Ctx | None = None, on_line=None, cwd: str | None = None,
        ok=(0,), timeout: float | None = None, stdin_text: str | None = None) -> str:
    """Run a program, return its output. Raises AppError when it fails, Cancelled when stopped."""
    ctx = ctx or Ctx()
    ctx.check()
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                stdin=subprocess.PIPE if stdin_text is not None else subprocess.DEVNULL,
                                cwd=cwd or neutral_dir(), env=clean_env(), creationflags=NO_WINDOW,
                                encoding="utf-8", errors="replace")
    except FileNotFoundError:
        raise AppError("A program this needs was not found. Scan again and retry.") from None
    except OSError as exc:
        raise AppError(f"Windows could not start it: {exc.strerror or exc}") from None
    ctx._track(proc)
    timer = None
    if timeout:
        timer = threading.Timer(timeout, proc.kill)
        timer.daemon = True
        timer.start()
    lines: list[str] = []
    try:
        if stdin_text is not None:
            proc.stdin.write(stdin_text)
            proc.stdin.close()
        for line in proc.stdout:
            line = line.rstrip()
            lines.append(line)
            if on_line and line:
                on_line(line)
        code = proc.wait()
    finally:
        if timer:
            timer.cancel()
        ctx._track(None)
    ctx.check()
    text = "\n".join(lines)
    if code not in ok:
        raise AppError(explain(text, code))
    return text


def explain(text: str, code: int) -> str:
    """Turn a wall of tool output into one useful sentence."""
    low = text.lower()
    found = re.search(r"no matching distribution found for ([^\s(]+)", text, re.I)
    if "getaddrinfo" in low or "newconnectionerror" in low or "temporary failure in name" in low \
            or "connection broken" in low or "max retries exceeded" in low:
        return "Could not reach the internet. Check your connection and try again."
    if found:
        return f"No version of {found.group(1)} works with this Python. Check the spelling, or try another Python version."
    if "winerror 32" in low or "being used by another process" in low:
        return "Some files are in use. Close programs that use this Python, then try again."
    if "winerror 5" in low or "access is denied" in low or "permission denied" in low:
        return "Windows blocked the change. Close programs that use this Python, then try again."
    if "no space left" in low or "winerror 112" in low:
        return "The disk is full. Free some space and try again."
    if "no module named pip" in low:
        return "This Python has no pip. Use Repair to add it."
    if "microsoft visual c++" in low:
        return "This package must be built from source and needs Microsoft C++ Build Tools. An older Python version may have a ready-made one."
    errors = [ln for ln in text.splitlines() if re.match(r"\s*(\[?error\]?)[:\s]", ln, re.I)]
    last = (errors or [ln for ln in text.splitlines() if ln.strip()] or [""])[-1].strip()
    last = re.sub(r"^\[?error\]?:?\s*", "", last, flags=re.I)
    return (last[:220] or "It stopped without saying why") + f" (code {code})"
