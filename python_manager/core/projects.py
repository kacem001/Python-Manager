"""Projects and their .venvs."""
from __future__ import annotations

import ast
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field

from . import files, packages
from .shell import AppError, Ctx, clean_env, run
from .store import documents_dir

MARKS = {"requirements.txt", "pyproject.toml", "setup.py", "pipfile", "manage.py", "main.py", "app.py", "bot.py"}
SKIP = {"node_modules", "site-packages", "appdata", "__pycache__", "windows", "$recycle.bin", "dist", "build",
        "program files", "program files (x86)", "programdata", "lib", "env", "venv"}


@dataclass
class Project:
    path: str
    venv: str = ""
    version: str = ""
    home: str = ""
    status: str = "none"          # none, ok, broken, missing
    packages: list = field(default_factory=list)
    size: int = 0

    @property
    def name(self) -> str:
        return os.path.basename(self.path.rstrip("\\/")) or self.path

    @property
    def short(self) -> str:
        return ".".join(self.version.split(".")[:2])

    @property
    def exe(self) -> str:
        return os.path.join(self.venv, "Scripts", "python.exe")

    @property
    def venv_name(self) -> str:
        return os.path.basename(self.venv) or ".venv"


def find_venv(path: str) -> str:
    for name in (".venv", "venv", "env", ".env"):
        if os.path.isfile(os.path.join(path, name, "pyvenv.cfg")):
            return os.path.join(path, name)
    try:
        for e in os.scandir(path):
            if e.is_dir(follow_symlinks=False) and os.path.isfile(os.path.join(e.path, "pyvenv.cfg")):
                return e.path
    except OSError:
        pass
    return ""


def read_cfg(venv: str) -> dict[str, str]:
    out = {}
    try:
        with open(os.path.join(venv, "pyvenv.cfg"), encoding="utf-8", errors="replace") as f:
            for line in f:
                k, eq, v = line.partition("=")
                if eq:
                    out[k.strip().lower()] = v.strip()
    except OSError:
        pass
    return out


def load(path: str, ctx: Ctx | None = None) -> Project:
    p = Project(os.path.normpath(path))
    if not os.path.isdir(p.path):
        p.status = "missing"
        return p
    p.venv = find_venv(p.path)
    if not p.venv:
        return p
    cfg = read_cfg(p.venv)
    m = re.match(r"\d+\.\d+(\.\d+)?", cfg.get("version") or cfg.get("version_info") or "")
    p.version, p.home = m.group(0) if m else "", cfg.get("home", "")
    base = os.path.join(p.home, "python.exe")
    p.status = "ok" if os.path.isfile(p.exe) and os.path.lexists(base) else "broken"
    sizes = files.file_sizes(p.venv, ctx)
    p.packages = packages.read(packages.site_dirs(p.venv), ctx, sizes, p.version)
    p.size = sum(sizes.values())
    return p


def looks_like_project(path: str) -> bool:
    try:
        names = [e.name.lower() for e in os.scandir(path)]
    except OSError:
        return False
    return bool(MARKS & set(names)) or any(
        os.path.isfile(os.path.join(path, n, "pyvenv.cfg")) for n in names if "env" in n)


def places() -> list[str]:
    home = os.path.expanduser("~")
    one = os.environ.get("OneDrive", "")
    names = ["Desktop", "Documents", "Projects", "projects", "source\\repos", "repos", "dev", "code", "PycharmProjects", "Downloads"]
    out = [documents_dir()] + [os.path.join(b, n) for b in (home, one) if b for n in names]
    seen, result = set(), []
    for p in out:
        if os.path.isdir(p) and files.norm(p) not in seen:
            seen.add(files.norm(p))
            result.append(p)
    return result


def discover(ctx: Ctx, roots: list[str] | None = None, depth: int = 4) -> list[str]:
    found: list[str] = []
    stack = [(r, 0) for r in reversed(roots if roots is not None else places())]
    seen = set()
    while stack:
        ctx.check()
        path, level = stack.pop()
        key = os.path.normcase(path)
        if key in seen:
            continue
        seen.add(key)
        if level and looks_like_project(path):
            found.append(path)
            ctx.say(f"Found {os.path.basename(path)}")
            continue
        if level >= depth:
            continue
        try:
            for e in os.scandir(path):
                if e.is_dir(follow_symlinks=False) and not e.name.startswith((".", "$")) \
                        and e.name.lower() not in SKIP and not files.is_link(e.path):
                    stack.append((e.path, level + 1))
        except OSError:
            pass
    return sorted(found, key=lambda p: os.path.basename(p).lower())


def imports(path: str, limit: int = 300) -> list[str]:
    """Packages the code imports. Only well-known names, so a typo is never suggested."""
    names, local, count = set(), set(), 0
    for root, dirs, fs in os.walk(path):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in SKIP
                   and not os.path.isfile(os.path.join(root, d, "pyvenv.cfg"))]
        local.update(dirs)
        for f in fs:
            if not f.endswith(".py") or count >= limit:
                continue
            count += 1
            local.add(f[:-3])
            try:
                full = os.path.join(root, f)
                if os.path.getsize(full) > 2_000_000:
                    continue
                with open(full, encoding="utf-8", errors="replace") as src:
                    tree = ast.parse(src.read())
            except (OSError, SyntaxError, ValueError, RecursionError, MemoryError):
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names.update(a.name.split(".")[0] for a in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                    names.add(node.module.split(".")[0])
    known = {n.lower(): n for n in packages.POPULAR}
    out = set()
    for n in names - local - set(sys.stdlib_module_names):
        pick = packages.IMPORTS.get(n) or known.get(n.lower())
        if pick:
            out.add(pick)
    return sorted(out)


def missing_imports(p: Project) -> list[str]:
    have = {k.key for k in p.packages}
    return [n for n in imports(p.path) if packages.canonicalize_name(n) not in have]


# ---------------------------------------------------------------- changing a .venv

def create(ctx: Ctx, path: str, python: str, name: str = ".venv", with_requirements: bool = True) -> None:
    target = os.path.join(path, name)
    if os.path.lexists(target):
        raise AppError(f"{name} already exists in this project.")
    ctx.say("Creating the .venv")
    try:
        run([python, "-m", "venv", target], ctx)
        req = os.path.join(path, "requirements.txt")
        if with_requirements and os.path.isfile(req):
            ctx.say("Installing requirements.txt")
            packages.install(ctx, os.path.join(target, "Scripts", "python.exe"), [], requirements=req)
    except BaseException:
        if os.path.isfile(os.path.join(target, "pyvenv.cfg")):
            shutil.rmtree(target, ignore_errors=True)   # ours, made seconds ago
        raise


def guard(p: Project) -> None:
    """Refuse to delete anything that is not clearly this project's own .venv."""
    if not p.venv or not os.path.isfile(os.path.join(p.venv, "pyvenv.cfg")):
        raise AppError("This project has no .venv to delete.")
    if files.is_link(p.venv) or os.path.dirname(os.path.normpath(p.venv)) != os.path.normpath(p.path):
        raise AppError("This .venv is a link to another folder, so it was left alone.")


def delete_venv(ctx: Ctx, p: Project) -> None:
    guard(p)
    ctx.say("Moving the .venv to the Recycle Bin")
    files.recycle(p.venv)


def rebuild(ctx: Ctx, p: Project, python: str) -> None:
    """Move a project to another Python with the same packages. The old .venv returns if anything fails."""
    guard(p)
    keep = packages.pins(p.packages)
    old = p.venv + "-before"
    n = 2
    while os.path.lexists(old):
        old, n = f"{p.venv}-before{n}", n + 1
    try:
        os.rename(p.venv, old)
    except OSError:
        raise AppError("The .venv is in use. Close terminals and editors that use this project, then try again.") from None
    try:
        create(ctx, p.path, python, p.venv_name, with_requirements=False)
        if keep:
            ctx.say(f"Installing {len(keep)} packages")
            exe = os.path.join(p.venv, "Scripts", "python.exe")
            try:
                packages.install(ctx, exe, keep)
            except AppError:
                # The pinned builds may not exist for the new Python, so take versions that do.
                ctx.say("Choosing versions that fit the new Python")
                packages.install(ctx, exe, [k.split("==")[0] for k in keep])
    except BaseException:
        shutil.rmtree(p.venv, ignore_errors=True)
        os.rename(old, p.venv)
        raise
    try:
        files.recycle(old)
    except AppError:
        pass


# ---------------------------------------------------------------- opening

def vscode() -> str | None:
    for base in (os.environ.get("LOCALAPPDATA", "") + r"\Programs", os.environ.get("ProgramFiles", "")):
        exe = os.path.join(base, "Microsoft VS Code", "Code.exe")
        if os.path.isfile(exe):
            return exe
    return None


def open_in(p: Project, what: str) -> None:
    if not os.path.isdir(p.path):
        raise AppError("This project's folder is gone.")
    if what == "folder":
        os.startfile(p.path)
        return
    env = clean_env()
    for k in ("NO_COLOR", "PIP_NO_INPUT", "PIP_NO_COLOR", "PYTHONIOENCODING", "PYTHONUTF8", "PIP_DISABLE_PIP_VERSION_CHECK"):
        if k not in os.environ:
            env.pop(k, None)
    if what == "code":
        exe = vscode()
        if not exe:
            raise AppError("VS Code is not installed. You can get it from code.visualstudio.com.")
        subprocess.Popen([exe, p.path], env=env, close_fds=True)
        return
    scripts = os.path.join(p.venv, "Scripts") if p.venv else ""
    new = subprocess.CREATE_NEW_CONSOLE
    if what == "cmd":
        cmd = "cmd.exe /k"
        if scripts:
            rel = os.path.join(p.venv_name, "Scripts", "activate.bat")
            cmd += f' ".\\{rel}"' if " " not in rel else f' "".\\{rel}""'
        subprocess.Popen(cmd, cwd=p.path, env=env, creationflags=new)
    elif what == "powershell":
        args = ["powershell.exe", "-NoExit", "-ExecutionPolicy", "RemoteSigned"]
        if scripts:
            args += ["-File", os.path.join(scripts, "Activate.ps1")]
        subprocess.Popen(args, cwd=p.path, env=env, creationflags=new)
