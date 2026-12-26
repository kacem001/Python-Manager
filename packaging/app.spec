# Builds two things: a folder (for the setup .exe) and one portable .exe.
import os
import re
import sys

from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct,
                                                 VSVersionInfo)

ROOT = os.path.dirname(SPECPATH)
VERSION = re.search(r'__version__ = "(.+?)"', open(os.path.join(ROOT, "python_manager", "__init__.py"), encoding="utf-8").read()).group(1)
PORTABLE = os.environ.get("PM_BUILD") == "portable"
nums = tuple(int(x) for x in (VERSION.split(".") + ["0"] * 4)[:4])
info = VSVersionInfo(ffi=FixedFileInfo(filevers=nums, prodvers=nums), kids=[
    StringFileInfo([StringTable("040904B0", [StringStruct("FileDescription", "Python Manager"), StringStruct("ProductName", "Python Manager"),
                                             StringStruct("FileVersion", VERSION), StringStruct("ProductVersion", VERSION)])]),
    VarFileInfo([VarStruct("Translation", [1033, 1200])])])

datas = [(os.path.join(ROOT, "python_manager", "assets"), "python_manager/assets"), (os.path.join(SPECPATH, "THIRD-PARTY.txt"), ".")]
if PORTABLE:
    datas.append((os.path.join(SPECPATH, "portable.txt"), "."))
a = Analysis([os.path.join(SPECPATH, "start.py")], pathex=[ROOT], datas=datas,
             excludes=["tkinter", "unittest", "pydoc", "pytest", "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtTest"])
# Big Qt parts this app never uses.
skip = re.compile(r"opengl32sw|Qt6(Network|Qml|Quick|Pdf|VirtualKeyboard|OpenGL)|translations|plugins.(tls|networkinformation|platforminputcontexts|generic)|"
                  r"imageformats.(?!qsvg|qico)|platforms.(qminimal|qoffscreen|qdirect2d)", re.I)
a.binaries = [b for b in a.binaries if not skip.search(b[0])]
a.datas = [d for d in a.datas if not skip.search(d[0])]
pyz = PYZ(a.pure)
common = dict(console=False, icon=os.path.join(ROOT, "python_manager", "assets", "icon.ico"), version=info, upx=False)
if PORTABLE:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, name="Python Manager Portable", **common)
else:
    exe = EXE(pyz, a.scripts, exclude_binaries=True, name="Python Manager", **common)
    COLLECT(exe, a.binaries, a.datas, name="Python Manager", upx=False)
