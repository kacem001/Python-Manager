"""Makes the setup .exe and the portable .exe in the dist folder.

Run:  .venv\\Scripts\\python packaging\\build.py
Needs PyInstaller (pip install pyinstaller) and NSIS (https://nsis.sourceforge.io).
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DIST = os.path.join(ROOT, "dist")
VERSION = re.search(r'__version__ = "(.+?)"', open(os.path.join(ROOT, "python_manager", "__init__.py"), encoding="utf-8").read()).group(1)


def makensis() -> str:
    places = [shutil.which("makensis"), r"C:\Program Files (x86)\NSIS\makensis.exe", r"C:\Program Files\NSIS\makensis.exe",
              os.path.expandvars(r"%LOCALAPPDATA%\tauri\NSIS-3.13\makensis.exe"), os.path.expandvars(r"%LOCALAPPDATA%\tauri\NSIS\makensis.exe")]
    found = next((p for p in places if p and os.path.isfile(p)), None)
    if not found:
        sys.exit("NSIS is missing. Get it from https://nsis.sourceforge.io, then run this again.")
    return found


def main() -> None:
    nsis = makensis()
    os.makedirs(DIST, exist_ok=True)
    # Built in the temp folder: a synced folder such as OneDrive makes this many times slower.
    work = tempfile.mkdtemp(prefix="pm-build-")
    try:
        print("Building both versions", flush=True)
        jobs = [subprocess.Popen([sys.executable, "-m", "PyInstaller", os.path.join(HERE, "app.spec"), "--noconfirm", "--log-level", "ERROR",
                                  "--distpath", os.path.join(work, kind), "--workpath", os.path.join(work, "work-" + kind)],
                                 cwd=ROOT, env={**os.environ, "PM_BUILD": kind}, stdin=subprocess.DEVNULL) for kind in ("folder", "portable")]
        if any([job.wait() for job in jobs]):
            sys.exit("The build failed. The reason is above.")
        portable = os.path.join(DIST, f"Python-Manager-{VERSION}-Portable.exe")
        shutil.copyfile(os.path.join(work, "portable", "Python Manager Portable.exe"), portable)
        setup = os.path.join(DIST, f"Python-Manager-{VERSION}-Setup.exe")
        print("Building setup", flush=True)
        subprocess.run([nsis, "/NOCONFIG", "/V2", "/INPUTCHARSET", "UTF8", f"/DVERSION={VERSION}", f"/DOUT={setup}",
                        f"/DFILES={os.path.join(work, 'folder', 'Python Manager')}",
                        f"/DICON={os.path.join(ROOT, 'python_manager', 'assets', 'icon.ico')}", os.path.join(HERE, "setup.nsi")], check=True)
        for path in (setup, portable):
            print(f"{os.path.getsize(path) / 1048576:.1f} MB  {path}")
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
