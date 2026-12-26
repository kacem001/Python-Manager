"""Reading, installing and removing packages in any Python or .venv."""
from __future__ import annotations

import csv
import json
import os
import re
from dataclasses import dataclass, field
from importlib import metadata

from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name

from . import files
from .shell import AppError, Ctx, run

POPULAR = """numpy pandas requests matplotlib flask django pillow scipy scikit-learn jupyter fastapi
beautifulsoup4 selenium opencv-python pygame torch tensorflow pyside6 pyqt6 sqlalchemy pytest black ruff
openpyxl python-dotenv discord.py aiohttp httpx uvicorn pydantic streamlit plotly seaborn rich typer click
pyinstaller lxml cryptography paramiko psutil tqdm pyyaml jinja2 redis celery boto3 transformers nltk spacy
sympy networkx notebook jupyterlab ipython customtkinter pyautogui keyboard pywin32 yt-dlp moviepy
python-docx reportlab pypdf gradio polars virtualenv poetry""".split()

# Import names that differ from the package name.
IMPORTS = {"cv2": "opencv-python", "PIL": "pillow", "sklearn": "scikit-learn", "bs4": "beautifulsoup4",
           "yaml": "pyyaml", "dotenv": "python-dotenv", "discord": "discord.py", "docx": "python-docx",
           "PySide6": "pyside6", "PyQt6": "pyqt6", "win32api": "pywin32", "win32con": "pywin32",
           "win32gui": "pywin32", "IPython": "ipython", "yt_dlp": "yt-dlp"}
CORE = {"pip", "setuptools", "wheel"}


@dataclass
class Package:
    name: str
    version: str
    size: int
    requires: list[str] = field(default_factory=list)

    @property
    def key(self) -> str:
        return canonicalize_name(self.name)


def site_dirs(prefix: str, short: str | None = None) -> list[str]:
    """Where packages live. `short` ("3.12") also adds the per-user folder of a real Python."""
    dirs = [os.path.join(prefix, "Lib", "site-packages")]
    if short:
        dirs.append(user_dir(short))
    return [d for d in dirs if os.path.isdir(d)]


def user_dir(short: str) -> str:
    return os.path.join(os.environ.get("APPDATA", ""), "Python", "Python" + short.replace(".", ""), "site-packages")


def _size(dist, sizes: dict[str, int]) -> int:
    """Add up the files a package lists as its own, using sizes already read from disk."""
    text = dist.read_text("RECORD")
    root = str(dist.locate_file(""))
    if not text:
        return sum(sizes.get(os.path.normcase(os.path.normpath(os.path.join(root, str(f)))), 0) for f in dist.files or [])
    total = 0
    for row in csv.reader(text.splitlines()):
        if not row:
            continue
        if len(row) > 2 and row[2].isdigit():
            total += int(row[2])
        else:
            total += sizes.get(os.path.normcase(os.path.normpath(os.path.join(root, row[0]))), 0)
    return total


def read(dirs: list[str], ctx: Ctx | None = None, sizes: dict[str, int] | None = None,
         python: str = "") -> list[Package]:
    """List packages straight from disk, so it works even when the Python itself is gone.

    `python` is the version that owns them, because what a package needs depends on it.
    """
    env = {"extra": ""}
    if m := re.match(r"(\d+\.\d+)", python):
        env.update(python_version=m.group(1), python_full_version=python)
    if sizes is None:
        sizes = {}
        for d in dirs:
            sizes.update(files.file_sizes(d, ctx))
    found: dict[str, Package] = {}
    for dist in metadata.distributions(path=dirs):
        if ctx:
            ctx.check()
        try:
            name = dist.metadata["Name"]
            if not name:
                continue
            key = canonicalize_name(name)
            if key in found:
                continue
            needs = []
            for text in dist.requires or []:
                try:
                    req = Requirement(text)
                    if not req.marker or req.marker.evaluate(env):
                        needs.append(canonicalize_name(req.name))
                except Exception:  # one badly written package must not hide the others
                    pass
            found[key] = Package(name, dist.version or "?", _size(dist, sizes), needs)
        except Exception:
            continue
    return sorted(found.values(), key=lambda p: -p.size)


def needed_by(packages: list[Package], removing: set[str]) -> dict[str, list[str]]:
    """Which packages that stay need one that is being removed."""
    out: dict[str, list[str]] = {}
    for p in packages:
        if p.key not in removing:
            for need in p.requires:
                if need in removing:
                    out.setdefault(need, []).append(p.name)
    return out


def parse_specs(text: str) -> list[str]:
    """'numpy, pandas==2.2' -> ['numpy', 'pandas==2.2']. Rejects options and links."""
    text = re.sub(r"^\s*(python\s+-m\s+|py\s+-m\s+)?pip3?\s+install\s+", "", text.strip())
    text = re.sub(r"\s*(==|>=|<=|~=|!=|<|>)\s*", r"\1", text)
    parts = [p for p in re.split(r"\s+|,(?![<>=!~])", text) if p]
    if not parts:
        raise AppError("Type a package name first, like numpy.")
    for part in parts:
        try:
            req = Requirement(part)
        except InvalidRequirement:
            raise AppError(f"“{part}” is not a package name. Try something like numpy or pandas==2.2.3.") from None
        if req.url:
            raise AppError("Type a package name, not a link.")
    return parts


def suggest(text: str, have: set[str], limit: int = 4) -> list[str]:
    q = text.strip().lower().split(" ")[-1].split(",")[-1]
    pool = [n for n in POPULAR if canonicalize_name(n) not in have]
    starts = [n for n in pool if n.startswith(q)]
    return (starts + [n for n in pool if q and q in n and n not in starts])[:limit]


def pip_command(exe: str, helper: str | None = None) -> list[str]:
    """`python -m pip`, or another Python's pip aimed at `exe` when that one has none."""
    prefix = os.path.dirname(exe)
    if os.path.basename(prefix).lower() == "scripts":
        prefix = os.path.dirname(prefix)
    has_pip = os.path.isdir(os.path.join(prefix, "Lib", "site-packages", "pip"))
    if not has_pip and helper:
        return [helper, "-m", "pip", "--python", exe]
    return [exe, "-m", "pip"]


def _watch(ctx: Ctx):
    def line(text: str) -> None:
        t = text.strip()
        if m := re.match(r"Collecting (\S+)", t):
            ctx.say(f"Finding {m.group(1)}")
        elif m := re.match(r"Downloading (\S+?)-[\d.]\S* \(([^)]+)\)", t):
            ctx.say(f"Downloading {m.group(1)}, {m.group(2)}")
        elif t.startswith("Installing collected"):
            ctx.say("Installing")
        elif t.startswith("Building wheel"):
            ctx.say("Building, this can take a while")
        elif m := re.match(r"Uninstalling (\S+?)-\d", t):
            ctx.say(f"Removing {m.group(1)}")
    return line


def install(ctx: Ctx, exe: str, specs: list[str], upgrade: bool = False, helper: str | None = None,
            requirements: str | None = None) -> None:
    cmd = pip_command(exe, helper) + ["install", "--progress-bar", "off"]
    if upgrade:
        cmd.append("--upgrade")
    if requirements:
        cmd += ["-r", requirements]
    cwd = os.path.dirname(requirements) if requirements else None
    run(cmd + (["--", *specs] if specs else []), ctx, _watch(ctx), cwd=cwd)


def uninstall(ctx: Ctx, exe: str, names: list[str], helper: str | None = None) -> None:
    run(pip_command(exe, helper) + ["uninstall", "-y", "--", *names], ctx, _watch(ctx))


def outdated(ctx: Ctx, exe: str, helper: str | None = None) -> dict[str, str]:
    text = run(pip_command(exe, helper) + ["list", "--outdated", "--format=json"], ctx, timeout=120)
    start = text.find("[")
    try:
        rows, _ = json.JSONDecoder().raw_decode(text[start:]) if start >= 0 else ([], 0)
    except ValueError:
        rows = []
    return {canonicalize_name(r["name"]): r["latest_version"] for r in rows}


def pins(packages: list[Package], skip_core: bool = True) -> list[str]:
    return [f"{p.name}=={p.version}" for p in sorted(packages, key=lambda p: p.key)
            if not (skip_core and p.key in CORE)]
