"""Zip backups of a project, with its package list. The .venv itself is rebuilt, not copied."""
from __future__ import annotations

import json
import os
import re
import time
import zipfile
from dataclasses import dataclass

from . import files, packages
from .projects import Project, create
from .shell import AppError, Ctx

INFO = "python-manager-backup.json"
SKIP = {"__pycache__", "node_modules", ".mypy_cache", ".pytest_cache", ".ruff_cache"}


@dataclass
class Backup:
    file: str
    name: str
    made: float
    python: str
    pins: list
    source: str
    venv: bool
    size: int


def make(ctx: Ctx, p: Project, folder: str) -> str:
    os.makedirs(folder, exist_ok=True)
    stamp = time.strftime("%Y-%m-%d %H-%M-%S")
    out = os.path.join(folder, re.sub(r'[<>:"/\\|?*]', "_", f"{p.name} {stamp}") + ".zip")
    info = {"name": p.name, "made": time.time(), "python": p.version, "pins": packages.pins(p.packages),
            "source": p.path, "venv": bool(p.venv)}
    skipped, count = [], 0
    try:
        with zipfile.ZipFile(out + ".part", "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as z:
            z.writestr(INFO, json.dumps(info, indent=2))
            for root, dirs, names in os.walk(p.path):
                dirs[:] = [d for d in dirs if d not in SKIP and not files.is_link(os.path.join(root, d))
                           and not os.path.isfile(os.path.join(root, d, "pyvenv.cfg"))
                           and not files.same(os.path.join(root, d), folder)]
                rel = os.path.relpath(root, p.path)
                if not dirs and not names and rel != ".":
                    z.write(root, "project/" + rel.replace("\\", "/") + "/")
                for n in names:
                    ctx.check()
                    full = os.path.join(root, n)
                    try:
                        z.write(full, "project/" + os.path.relpath(full, p.path).replace("\\", "/"))
                    except OSError:
                        skipped.append(n)
                        continue
                    count += 1
                    if count % 25 == 0:
                        ctx.say(f"Backing up {p.name}, {count} files")
        os.replace(out + ".part", out)
    except BaseException:
        if os.path.exists(out + ".part"):
            os.remove(out + ".part")
        raise
    if skipped:
        raise AppError(f"Backed up, but {len(skipped)} open or locked files were skipped, such as {skipped[0]}.")
    return out


def listing(folder: str) -> list[Backup]:
    out = []
    try:
        names = [n for n in os.listdir(folder) if n.lower().endswith(".zip")]
    except OSError:
        return []
    for n in names:
        path = os.path.join(folder, n)
        try:
            with zipfile.ZipFile(path) as z:
                d = json.loads(z.read(INFO))
            out.append(Backup(path, str(d["name"]), float(d["made"]), str(d["python"]), [str(x) for x in d["pins"]],
                              str(d["source"]), bool(d["venv"]), os.path.getsize(path)))
        except (OSError, KeyError, ValueError, TypeError, zipfile.BadZipFile):
            continue
    return sorted(out, key=lambda b: -b.made)


def free_path(path: str) -> str:
    if not os.path.lexists(path):
        return path
    n = 1
    while True:
        new = f"{path}-restored" + (f"-{n}" if n > 1 else "")
        if not os.path.lexists(new):
            return new
        n += 1


def restore(ctx: Ctx, b: Backup, python: str | None) -> str:
    """Unpack next to the original. Never writes over a folder that exists."""
    parent = os.path.dirname(b.source)
    if not os.path.isdir(parent):
        parent = os.path.join(os.path.dirname(b.file), "Restored")
        os.makedirs(parent, exist_ok=True)
    target = free_path(os.path.join(parent, re.sub(r'[<>:"/\\|?*]', "_", os.path.basename(b.source) or b.name)))
    root = os.path.abspath(target)
    ctx.say(f"Restoring {b.name}")
    with zipfile.ZipFile(b.file) as z:
        for item in z.infolist():
            ctx.check()
            if not item.filename.startswith("project/"):
                continue
            rel = item.filename[len("project/"):]
            dest = os.path.abspath(os.path.join(root, rel))
            if dest != root and not dest.startswith(root + os.sep):
                raise AppError("This backup contains unsafe paths, so it was not restored.")
            if item.is_dir():
                os.makedirs(dest, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with z.open(item) as src, open(dest, "wb") as out:
                while chunk := src.read(1048576):
                    out.write(chunk)
    os.makedirs(target, exist_ok=True)
    if b.venv and python:
        create(ctx, target, python, with_requirements=False)
        if b.pins:
            ctx.say(f"Installing {len(b.pins)} packages")
            packages.install(ctx, os.path.join(target, ".venv", "Scripts", "python.exe"), b.pins)
    return target
