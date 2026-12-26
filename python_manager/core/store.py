"""Settings and remembered projects, saved as one JSON file."""
from __future__ import annotations

import json
import os
import sys


def data_dir() -> str:
    """Next to the exe for the portable version, otherwise the user's AppData."""
    override = os.environ.get("PYTHON_MANAGER_DATA")
    if override:
        base = override
    else:
        base = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "PythonManager")
        if os.path.exists(os.path.join(getattr(sys, "_MEIPASS", ""), "portable.txt")) and getattr(sys, "frozen", False):
            beside = os.path.join(os.path.dirname(sys.executable), "Python Manager data")
            try:
                os.makedirs(beside, exist_ok=True)
                with open(os.path.join(beside, ".try"), "w"):
                    pass
                os.remove(os.path.join(beside, ".try"))
                return beside
            except OSError:     # a read-only place, such as a locked USB stick
                pass
    os.makedirs(base, exist_ok=True)
    return base


def documents_dir() -> str:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            return os.path.expandvars(winreg.QueryValueEx(k, "Personal")[0])
    except (ImportError, OSError):
        return os.path.join(os.path.expanduser("~"), "Documents")


DEFAULTS = {"theme": "system", "projects": [], "hidden": [], "scanned": False, "installer": "auto",
            "backup_dir": "", "geometry": "", "page": "versions"}


class Store:
    def __init__(self, folder: str | None = None):
        self.folder = folder or data_dir()
        self.path = os.path.join(self.folder, "settings.json")
        self.data = json.loads(json.dumps(DEFAULTS))
        try:
            with open(self.path, encoding="utf-8") as f:
                loaded = json.load(f)
            self.data.update({k: v for k, v in loaded.items()
                              if k in DEFAULTS and isinstance(v, type(DEFAULTS[k]))})
        except (OSError, ValueError, AttributeError):
            pass

    def __getitem__(self, key):
        return self.data[key]

    def __setitem__(self, key, value):
        self.data[key] = value
        self.save()

    def save(self) -> None:
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2)
        os.replace(tmp, self.path)

    @property
    def backup_dir(self) -> str:
        return self.data["backup_dir"] or os.path.join(documents_dir(), "Python Manager Backups")
