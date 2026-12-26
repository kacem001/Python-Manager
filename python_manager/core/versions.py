"""Finding every Python on the PC, and installing or removing exactly one of them."""
from __future__ import annotations

import glob
import json
import os
import re
import shutil
import tempfile
import urllib.error
import urllib.request
import winreg
from dataclasses import dataclass, field

from packaging.version import InvalidVersion, Version

from . import files, packages
from .releases import Release, machine_suffix
from .shell import AppError, Cancelled, Ctx, run

KINDS = {"manager": "Python install manager", "installer": "python.org installer", "store": "Microsoft Store",
         "uv": "uv", "pyenv": "pyenv", "other": "another program"}
CAN_REMOVE = {"manager", "installer", "store", "uv", "pyenv"}


@dataclass
class PyVersion:
    version: str
    prefix: str
    exe: str
    kind: str
    tag: str = ""
    arch: str = ""
    company: str = "PythonCore"
    default: bool = False
    remove_cmd: str = ""
    size: int = 0
    packages: list = field(default_factory=list)

    @property
    def key(self) -> str:
        return files.norm(self.prefix)

    @property
    def short(self) -> str:
        return ".".join(self.version.split(".")[:2])

    @property
    def label(self) -> str:
        extra = " 32-bit" if self.arch == "32" else ""
        return self.short + extra

    @property
    def sites(self) -> list[str]:
        return packages.site_dirs(self.prefix, self.short if self.kind != "store" else None)

    @property
    def order(self):
        try:
            return Version(self.version)
        except InvalidVersion:
            return Version("0")


# ---------------------------------------------------------------- finding

def manager_exe() -> str | None:
    for path in (os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WindowsApps", "pymanager.exe"),
                 os.path.join(os.environ.get("ProgramFiles", ""), "PyManager", "pymanager.exe")):
        if os.path.lexists(path):
            return path
    return shutil.which("pymanager")


def _from_manager(ctx: Ctx) -> list[PyVersion]:
    exe = manager_exe()
    if not exe:
        return []
    try:
        text = run([exe, "list", "--only-managed", "--format=json"], ctx, timeout=30)
        rows = json.loads(text[text.index("{"):])["versions"]
    except (AppError, ValueError, KeyError):
        return []
    out = []
    for r in rows:
        prefix, path = r.get("prefix"), r.get("executable")
        if prefix and path and os.path.isfile(path):
            out.append(PyVersion(r["sort-version"], prefix, path, "manager", tag=r["id"],
                                 arch="32" if r["id"].endswith("-32") else "64",
                                 company=r.get("company", ""), default=bool(r.get("default"))))
    return out


HIVES = [(winreg.HKEY_CURRENT_USER, 0), (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_64KEY),
         (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_32KEY)]


def _subkeys(hive, path, view):
    try:
        with winreg.OpenKey(hive, path, 0, winreg.KEY_READ | view) as key:
            return [winreg.EnumKey(key, i) for i in range(winreg.QueryInfoKey(key)[0])]
    except OSError:
        return []


def _value(hive, path, view, name):
    try:
        with winreg.OpenKey(hive, path, 0, winreg.KEY_READ | view) as key:
            return winreg.QueryValueEx(key, name)[0]
    except OSError:
        return None


def _from_registry() -> list[PyVersion]:
    out = []
    for hive, view in HIVES:
        for company in _subkeys(hive, r"Software\Python", view):
            if company == "PyLauncher":
                continue
            for tag in _subkeys(hive, rf"Software\Python\{company}", view):
                base = rf"Software\Python\{company}\{tag}"
                prefix = _value(hive, base + r"\InstallPath", view, None)
                exe = _value(hive, base + r"\InstallPath", view, "ExecutablePath")
                exe = exe or (os.path.join(prefix, "python.exe") if prefix else None)
                if not exe or not os.path.isfile(exe):
                    continue
                version = _value(hive, base, view, "Version") or _value(hive, base, view, "SysVersion") or tag
                arch = (_value(hive, base, view, "SysArchitecture") or ("32bit" if tag.endswith("-32") else "64bit"))[:2]
                kind = "installer" if company == "PythonCore" else "uv" if company == "Astral" else "other"
                out.append(PyVersion(str(version), prefix or os.path.dirname(exe), exe, kind, arch=arch, company=company))
    return out


def _from_folders() -> list[PyVersion]:
    local, home = os.environ.get("LOCALAPPDATA", ""), os.path.expanduser("~")
    found = []
    for exe in glob.glob(os.path.join(local, "Microsoft", "WindowsApps", "PythonSoftwareFoundation.Python.3*", "python.exe")):
        m = re.search(r"Python\.(3\.\d+)_", exe)
        if m:
            found.append((exe, "store"))
    for pattern, kind in ((os.path.join(os.environ.get("APPDATA", ""), "uv", "python", "cpython-*", "python.exe"), "uv"),
                          (os.path.join(home, ".pyenv", "pyenv-win", "versions", "*", "python.exe"), "pyenv"),
                          (os.path.join(local, "Programs", "Python", "Python3*", "python.exe"), "installer"),
                          (r"C:\Python3*\python.exe", "installer"),
                          (os.path.join(os.environ.get("ProgramFiles", ""), "Python3*", "python.exe"), "installer")):
        found += [(exe, kind) for exe in glob.glob(pattern)]
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        exe = os.path.join(folder.strip('"'), "python.exe")
        if folder and "windowsapps" not in folder.lower() and os.path.isfile(exe) \
                and os.path.isfile(os.path.join(folder, "Lib", "os.py")):
            found.append((exe, "other"))
    return [PyVersion("", os.path.dirname(exe), exe, kind) for exe, kind in found]


def _ask(v: PyVersion, ctx: Ctx) -> bool:
    """Ask the Python itself for its version and real folder."""
    try:
        text = run([v.exe, "-I", "-c", "import sys,json;print(json.dumps(['%d.%d.%d'%sys.version_info[:3],"
                    "sys.base_prefix,'64' if sys.maxsize>2**32 else '32',sys.prefix!=sys.base_prefix]))"], ctx, timeout=20)
        version, prefix, v.arch, is_venv = json.loads(text.strip().splitlines()[-1])
    except (AppError, ValueError, IndexError):
        return False
    v.version = version
    if v.kind != "store":
        v.prefix = prefix
    return not is_venv


def _uninstallers() -> list[tuple[str, str, str]]:
    """(version, bits, command) for every python.org installer Windows knows about."""
    out, base = [], r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
    for hive, view in HIVES:
        for name in _subkeys(hive, base, view):
            path = rf"{base}\{name}"
            m = re.fullmatch(r"Python (3\.\d+\.\d+\S*) \((64|32)-bit\)", _value(hive, path, view, "DisplayName") or "")
            cmd = _value(hive, path, view, "QuietUninstallString")
            if m and cmd:
                out.append((m.group(1), m.group(2), cmd))
    return out


def scan(ctx: Ctx, details: bool = True) -> list[PyVersion]:
    ctx.say("Looking for Python")
    found: dict[str, PyVersion] = {}
    for v in _from_manager(ctx) + _from_registry():
        found.setdefault(v.key, v)
    for v in _from_folders():
        if v.key not in found and _ask(v, ctx) and v.key not in found:
            found[v.key] = v
    removers = _uninstallers()
    for v in found.values():
        if v.kind == "installer":
            if not re.fullmatch(r"\d+\.\d+\.\d+\S*", v.version):
                _ask(v, ctx)
            v.remove_cmd = next((c for ver, bits, c in removers if ver == v.version and bits == (v.arch or "64")), "")
    result = sorted(found.values(), key=lambda v: v.order, reverse=True)
    from . import health
    first = files.norm(health.first_python() or "")
    typed = next((v for v in result if v.key == first and v.kind != "manager"), None)
    if typed:       # it comes before the install manager on PATH
        for v in result:
            v.default = v is typed
    if result and not any(v.default for v in result):
        first = shutil.which("python")
        folder = files.norm(os.path.dirname(first)) if first else ""
        next((v for v in result if v.key == folder), result[0]).default = True
    if details:
        for v in result:
            measure(v, ctx)
    return result


def measure(v: PyVersion, ctx: Ctx) -> None:
    ctx.say(f"Measuring Python {v.label}")
    sizes = files.file_sizes(v.prefix, ctx) if v.kind != "store" else {}
    user = packages.user_dir(v.short)
    if user in v.sites:
        sizes.update(files.file_sizes(os.path.dirname(user), ctx))
    v.size = sum(sizes.values())
    v.packages = packages.read(v.sites, ctx, sizes if v.kind != "store" else None, v.version)


# ---------------------------------------------------------------- installing

def install(ctx: Ctx, release: Release, mode: str = "auto", upgrade: bool = False) -> None:
    """Steps reported: 0 download, 1 install, 2 clean up."""
    manager = manager_exe()
    if manager and mode != "exe":
        def line(text: str) -> None:
            low = text.lower()
            # Each line arrives once that part is finished.
            if low.startswith("downloading"):
                ctx.say("Installing", 1)
            elif low.startswith("extracting"):
                ctx.say("Setting up shortcuts", 1)
        ctx.say("Downloading from python.org", 0)
        run([manager, "install", "--yes", *(["--update"] if upgrade else []), release.tag], ctx, line)
        ctx.say("Cleaning up", 2)
        return
    _install_exe(ctx, release)


def exe_url(release: Release) -> str:
    base = re.match(r"\d+\.\d+\.\d+", release.version).group(0)
    end = {"-64": "-amd64", "-arm64": "-arm64", "-32": ""}[machine_suffix()]
    return f"https://www.python.org/ftp/python/{base}/python-{release.version}{end}.exe"


def download_installer(ctx: Ctx, release: Release, folder: str) -> str:
    url = exe_url(release)
    path = os.path.join(folder, url.rsplit("/", 1)[1])
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "python-manager"})
        with urllib.request.urlopen(req, timeout=30) as src, open(path, "wb") as out:
            total, done = int(src.headers.get("Content-Length") or 0), 0
            while chunk := src.read(262144):
                ctx.check()
                out.write(chunk)
                done += len(chunk)
                ctx.say(f"Downloading, {files.human(done)}" + (f" of {files.human(total)}" if total else ""),
                        0, int(done * 100 / total) if total else -1)
            if total and done != total:
                raise AppError("The download stopped early. Check your internet and try again.")
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise AppError(f"python.org has no .exe installer for {release.version}. "
                           "Get the free “Python Install Manager” from the Microsoft Store, then try again.") from None
        raise AppError(f"python.org answered with an error ({exc.code}). Try again later.") from None
    except OSError as exc:
        raise AppError(f"The download failed: {exc}") from None
    return path


def check_signature(ctx: Ctx, path: str) -> None:
    """Only run an installer that Windows confirms was signed by the Python Software Foundation."""
    script = ("$s = Get-AuthenticodeSignature -LiteralPath $env:PM_FILE; "
              "Write-Output \"$($s.Status)|$($s.SignerCertificate.Subject)\"")
    os.environ["PM_FILE"] = path
    try:
        text = run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], ctx, timeout=60)
    finally:
        os.environ.pop("PM_FILE", None)
    status, _, who = text.strip().splitlines()[-1].partition("|")
    if status != "Valid" or "O=Python Software Foundation" not in who:
        raise AppError("The installer's signature is not from the Python Software Foundation, so it was not run.")


def _install_exe(ctx: Ctx, release: Release) -> None:
    folder = tempfile.mkdtemp(prefix="python-manager-")
    try:
        path = download_installer(ctx, release, folder)
        ctx.say("Checking the signature", 1)
        check_signature(ctx, path)
        ctx.say("Installing", 1)
        run([path, "/quiet", "InstallAllUsers=0", "PrependPath=0", "Include_launcher=0", "Include_test=0"],
            ctx, ok=(0, 3010))
    finally:
        ctx._on_say and ctx.say("Deleting the installer", 2)
        shutil.rmtree(folder, ignore_errors=True)


# ---------------------------------------------------------------- removing

def uninstall(ctx: Ctx, target: PyVersion, everything: list[PyVersion]) -> dict:
    """Remove one version and its leftovers. Checks that every other version is still there."""
    others = [v for v in everything if v.key != target.key]
    for v in others:
        if files.inside(v.prefix, target.prefix):
            raise AppError(f"Python {v.label} is stored inside this one's folder, so removing it is not safe.")
    ctx.say(f"Uninstalling Python {target.label}")
    if target.kind == "manager":
        # Typing "py" downloads a missing default again, so it must stop being the default first.
        state = default_state()
        forget_default(target)
        try:
            run([manager_exe(), "uninstall", "--yes", "--by-id", target.tag], ctx)
        except (AppError, Cancelled):
            if os.path.isfile(target.exe):
                restore_default(state)
            raise
    elif target.kind == "installer":
        if not target.remove_cmd:
            raise AppError("Windows has no uninstaller for this Python. Its setup record is missing.")
        run(target.remove_cmd, ctx, ok=(0, 3010))
    elif target.kind == "store":
        name = f"PythonSoftwareFoundation.Python.{target.short}"
        run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
             f"$ErrorActionPreference='Stop'; Get-AppxPackage -Name '{name}' | Remove-AppxPackage"], ctx)
    elif target.kind == "uv" and shutil.which("uv"):
        run([shutil.which("uv"), "python", "uninstall", os.path.basename(target.prefix)], ctx)
    elif target.kind == "pyenv" and shutil.which("pyenv"):
        run([shutil.which("pyenv"), "uninstall", "-f", os.path.basename(target.prefix)], ctx)
    else:
        raise AppError(f"This Python belongs to {KINDS[target.kind]}. Remove it from there.")
    if target.kind != "store" and os.path.isfile(target.exe):
        raise AppError(f"Python {target.label} is still there. Close programs that use it, then try again.")
    ctx.say("Removing leftovers")
    cleaned = clean_leftovers(target, others)
    hurt = [v.label for v in others if not os.path.lexists(v.exe)]
    return {"cleaned": cleaned, "hurt": hurt}


def still_working(ctx: Ctx, others: list[PyVersion]) -> list[str]:
    """Start every other Python for real. Returns the labels of any that fail."""
    bad = []
    for v in others:
        ctx.say(f"Checking Python {v.label}")
        try:
            run([v.exe, "-I", "-c", "import ssl"], ctx, timeout=60)
        except AppError:
            bad.append(v.label)
    return bad


def looks_like_python_folder(path: str) -> bool:
    """A strict test, because this folder is about to go to the Recycle Bin."""
    full = os.path.abspath(path)
    drive, rest = os.path.splitdrive(full)
    depth = [p for p in rest.split(os.sep) if p]
    if not depth or files.is_link(full) or not re.search(r"python|cpython|^3\.\d+", depth[-1], re.I):
        return False
    home = os.path.expanduser("~")
    if files.inside(home, full):
        return False
    known = {"lib", "scripts", "dlls", "include", "libs", "tcl", "tools", "doc", "share", "etc", "__pycache__"}
    try:
        left = {e.name.lower() for e in os.scandir(full)}
    except OSError:
        return False
    return left <= known


def clean_leftovers(target: PyVersion, others: list[PyVersion]) -> list[str]:
    done = []
    if target.kind == "manager":
        for path in glob.glob(os.path.join(glob.escape(os.path.dirname(target.prefix)), "_cache", glob.escape(target.tag) + "-*.zip")):
            try:
                os.remove(path)     # the install manager's download, which it can always get again
                done.append("download")
            except OSError:
                pass
    if target.kind != "store" and os.path.isdir(target.prefix) and looks_like_python_folder(target.prefix) \
            and not any(files.inside(v.prefix, target.prefix) for v in others):
        try:
            files.recycle(target.prefix)
            done.append("folder")
        except AppError:
            pass
    user = os.path.dirname(packages.user_dir(target.short))
    if os.path.isdir(user) and not any(v.short == target.short for v in others):
        try:
            files.recycle(user)
            done.append("user packages")
        except AppError:
            pass
    if target.kind != "store":
        from . import health
        gone = [p for p in health.user_path() if files.inside(os.path.expandvars(p), target.prefix)]
        if gone:
            health.drop_from_path(gone)
            done.append("PATH")
    return done


# ---------------------------------------------------------------- default and repair

def config_path() -> str:
    return os.path.join(os.environ["APPDATA"], "Python", "pymanager.json")


def default_state() -> tuple[str, str | None]:
    """Everything set_default can change, for an exact undo."""
    from . import health
    try:
        with open(config_path(), encoding="utf-8-sig") as f:
            return health.path_text(), f.read()
    except OSError:
        return health.path_text(), None


def restore_default(state: tuple[str, str | None]) -> None:
    from . import health
    path_text, config = state
    if health.path_text() != path_text:
        health.write_path(path_text.split(";"))
    if config is not None:
        with open(config_path(), "w", encoding="utf-8") as f:
            f.write(config)
    elif os.path.exists(config_path()):
        os.remove(config_path())


def forget_default(target: PyVersion, path: str | None = None) -> None:
    path = path or config_path()
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
        tag = str(data["default_tag"])
    except (OSError, ValueError, KeyError, TypeError):
        return
    if not re.fullmatch(re.escape(target.short) + r"(\.\d+\S*)?(-\w+)?", tag.rpartition("\\")[2]):
        return
    del data["default_tag"]
    if data:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    else:
        os.remove(path)


def set_default(ctx: Ctx, target: PyVersion, path: str | None = None) -> None:
    from . import health
    if target.kind != "manager":
        folders = [target.prefix, os.path.join(target.prefix, "Scripts")]
        health.put_first_on_path(folders)
        return
    path = path or config_path()
    data = {}
    if os.path.isfile(path):
        try:
            with open(path, encoding="utf-8-sig") as f:
                data = json.load(f)
        except ValueError:
            raise AppError("The install manager's settings file is damaged, so it was left alone.") from None
    data["default_tag"] = target.short + ("-32" if target.arch == "32" else "")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(path + ".tmp", path)
    # Another Python earlier on PATH would still answer when the user types "python".
    first, shortcuts = health.first_python(), os.path.join(os.path.dirname(target.prefix), "bin")
    if path == config_path() and first and os.path.isfile(os.path.join(first, "Lib", "os.py")) and os.path.isdir(shortcuts):
        health.put_first_on_path([shortcuts])


def repair(ctx: Ctx, target: PyVersion) -> str:
    ctx.say(f"Checking Python {target.label}")
    test = ("import ssl, sqlite3, ctypes, json, venv, ensurepip, asyncio, email, urllib.request, zipfile, logging; "
            "ssl.create_default_context, sqlite3.connect, ctypes.c_int, json.loads, venv.create, ensurepip.version, asyncio.run, "
            "email.message_from_string, urllib.request.urlopen, zipfile.ZipFile, logging.getLogger; print('fine')")
    try:
        run([target.exe, "-I", "-c", test], ctx, timeout=60)
    except Cancelled:
        raise
    except AppError:
        if target.kind != "manager":
            raise AppError(f"Python {target.label} is damaged. Uninstall it here, then install it again.") from None
        keep = packages.pins(target.packages)
        ctx.say("Reinstalling it")
        # Not --by-id: the install manager 26.5 crashes when that is combined with --repair.
        end = re.search(r"-(arm64|64|32)$", target.tag)
        run([manager_exe(), "install", "--yes", "--repair", target.version + (end.group(0) if end else "")], ctx)
        if keep:
            packages.install(ctx, target.exe, keep)
        return f"Python {target.label} was damaged and is reinstalled"
    if not any(p.key == "pip" for p in packages.read(target.sites, ctx)):
        ctx.say("Adding pip")
        run([target.exe, "-m", "ensurepip", "--upgrade"], ctx, timeout=180)
        return f"pip was missing from Python {target.label} and is back"
    return f"Python {target.label} works, nothing to repair"


def update(ctx: Ctx, target: PyVersion, release: Release, mode: str = "auto") -> None:
    """Move to a newer patch release (3.15.0 to 3.15.3) and make sure no package is lost."""
    keep = packages.pins(target.packages)
    if target.kind not in ("manager", "installer"):
        raise AppError(f"This Python belongs to {KINDS[target.kind]}. Update it from there.")
    install(ctx, release, "exe" if target.kind == "installer" else "auto", upgrade=True)
    have = set(packages.pins(packages.read(target.sites, ctx)))
    lost = [k for k in keep if k not in have]
    if lost:
        ctx.say(f"Putting back {len(lost)} packages", 2)
        packages.install(ctx, target.exe, lost)
