"""Checks for common Python problems, and their fixes."""
from __future__ import annotations

import ctypes
import os
import winreg

from . import files, packages
from .shell import Ctx, run


def _read_path() -> tuple[str, int]:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            text, kind = winreg.QueryValueEx(key, "Path")
            return str(text), kind
    except OSError:
        return "", winreg.REG_EXPAND_SZ


def user_path() -> list[str]:
    return [p for p in _read_path()[0].split(";") if p.strip()]


def path_text() -> str:
    return _read_path()[0]


def first_python() -> str | None:
    """The folder that answers when a new terminal runs "python"."""
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment") as key:
            machine = str(winreg.QueryValueEx(key, "Path")[0])
    except OSError:
        machine = ""
    for p in (machine + ";" + path_text()).split(";"):
        folder = os.path.expandvars(p.strip().strip('"'))
        if folder and os.path.lexists(os.path.join(folder, "python.exe")):
            return folder
    return None


def write_path(parts: list[str]) -> str:
    """Save the user's PATH and tell Windows. Returns the old text, for undo."""
    old, kind = _read_path()
    from .store import data_dir
    with open(os.path.join(data_dir(), "path-before-last-change.txt"), "w", encoding="utf-8") as f:
        f.write(old)
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, "Path", 0, kind, ";".join(parts))
    ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, "Environment", 2, 2000, None)
    return old


def drop_from_path(entries: list[str]) -> str:
    return write_path([p for p in user_path() if p not in entries])


def put_first_on_path(folders: list[str]) -> str:
    rest = [p for p in user_path() if not any(files.same(os.path.expandvars(p), f) for f in folders)]
    return write_path(folders + rest)


def dead_path_entries(parts: list[str] | None = None) -> list[str]:
    out = []
    for p in user_path() if parts is None else parts:
        full = os.path.expandvars(p.strip().strip('"'))
        drive = os.path.splitdrive(full)[0]
        # An unplugged drive or network share is not proof that the folder is gone.
        if "python" in full.lower() and "%" not in full and os.path.exists(drive + os.sep) and not os.path.isdir(full):
            out.append(p)
    return out


def pip_cache_dir() -> str:
    return os.environ.get("PIP_CACHE_DIR") or os.path.join(os.environ.get("LOCALAPPDATA", ""), "pip", "cache")


def clear_pip_cache(ctx: Ctx, exe: str) -> None:
    ctx.say("Deleting old downloads")
    run([exe, "-m", "pip", "cache", "purge"], ctx, timeout=300)


def broken_needs(pkgs: list[packages.Package]) -> dict[str, list[str]]:
    """Packages that need something which is not installed."""
    have = {p.key for p in pkgs}
    out = {}
    for p in pkgs:
        gone = [n for n in p.requires if n not in have]
        if gone:
            out[p.name] = gone
    return out


def check(ctx: Ctx, versions, projects) -> list[dict]:
    ctx.say("Checking")
    rows = []
    for p in projects:
        if p.status == "broken":
            rows.append({"id": "venv", "project": p.path, "bad": True, "title": f"{p.name} lost its Python",
                         "text": f"It needs Python {p.version or '?'}, which is not on this PC."})
    if not rows:
        rows.append({"id": "venv", "bad": False, "title": "Every project has its Python", "text": "All .venvs can start."})
    dead = dead_path_entries()
    rows.append({"id": "path", "bad": bool(dead), "entries": dead,
                 "title": f"PATH has {len(dead)} dead {'entry' if len(dead) == 1 else 'entries'}" if dead else "PATH is clean",
                 "text": dead[0] if dead else "Every Python entry leads to a real folder."})
    cache = files.folder_size(pip_cache_dir(), ctx)
    big = cache > 200 * 1048576
    rows.append({"id": "cache", "bad": big and bool(versions), "title": f"{files.human(cache)} of old downloads" if big else "Few old downloads",
                 "text": "pip keeps copies of what it downloaded. They are safe to delete."})
    for v in versions:
        if v.kind in ("manager", "installer") and not any(p.key == "pip" for p in v.packages):
            rows.append({"id": "pip", "version": v.key, "bad": True, "title": f"Python {v.label} has no pip",
                         "text": "Without pip it cannot install packages."})
    if not any(r["id"] == "pip" for r in rows):
        rows.append({"id": "pip", "bad": False, "title": "pip is ready", "text": "You can install packages in every version."})
    holders = [(f"Python {v.label}", v.packages, "version", v.key) for v in versions] + \
              [(p.name, p.packages, "project", p.path) for p in projects if p.status == "ok"]
    for name, pkgs, kind, key in holders:
        gone = broken_needs(pkgs)
        if gone:
            who = next(iter(gone))
            names = sorted({n for needs in gone.values() for n in needs})
            rows.append({"id": "needs", kind: key, "names": names, "bad": True, "title": f"{name} is missing {', '.join(names[:3])}",
                         "text": f"{who} needs it to work."})
    return sorted(rows, key=lambda r: not r["bad"])
