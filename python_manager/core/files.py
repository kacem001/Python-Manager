"""Folder sizes and safe deletion."""
from __future__ import annotations

import os
import stat
from concurrent.futures import ThreadPoolExecutor


def is_link(path: str) -> bool:
    """True for symlinks and junctions, which must never be followed when deleting."""
    try:
        info = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_reparse_tag", 0) == 0xA0000003)


def _list(path: str) -> tuple[list[str], dict[str, int]]:
    folders, sizes = [], {}
    try:
        with os.scandir(path) as entries:
            for e in entries:
                try:
                    if e.is_dir(follow_symlinks=False):
                        if not e.is_junction() if hasattr(e, "is_junction") else not is_link(e.path):
                            folders.append(e.path)
                    else:
                        sizes[os.path.normcase(e.path)] = e.stat(follow_symlinks=False).st_size
                except OSError:
                    pass
    except OSError:
        pass
    return folders, sizes


def file_sizes(path: str, ctx=None) -> dict[str, int]:
    """Every file under a folder with its size. Reads folders in parallel, since the disk is the slow part."""
    out: dict[str, int] = {}
    level = [path]
    with ThreadPoolExecutor(8) as pool:
        while level:
            if ctx:
                ctx.check()
            next_level = []
            for folders, sizes in pool.map(_list, level, chunksize=1):
                next_level += folders
                out.update(sizes)
            level = next_level
    return out


def folder_size(path: str, ctx=None) -> int:
    return sum(file_sizes(path, ctx).values())


def recycle(path: str) -> None:
    """Move to the Recycle Bin. Never deletes for good."""
    from PySide6.QtCore import QFile

    from .shell import AppError
    if not os.path.lexists(path):
        return
    done = QFile.moveToTrash(path)
    if not (done[0] if isinstance(done, tuple) else done):
        raise AppError(f"Could not move {os.path.basename(path)} to the Recycle Bin. "
                       "Close programs that use it, then try again.")


def human(size: float) -> str:
    mb = size / 1048576
    if mb >= 1000:
        return f"{mb / 1024:.1f} GB"
    if mb >= 10:
        return f"{mb:.0f} MB"
    if mb >= 0.1:
        return f"{mb:.1f} MB"
    return f"{max(1, round(size / 1024))} KB"


def same(a: str, b: str) -> bool:
    return norm(a) == norm(b)


def norm(path: str) -> str:
    return os.path.normcase(os.path.realpath(path)).rstrip("\\/")


def inside(child: str, parent: str) -> bool:
    c, p = norm(child), norm(parent)
    return c == p or c.startswith(p + os.sep)
