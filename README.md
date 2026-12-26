# Python Manager

A Windows app that shows every Python on your PC, what is inside it, and which projects use it. No terminal needed.

![The Versions page: every Python, its size and its packages](docs/versions.png)

## What it does

- **Versions**: finds every Python, shows its size, and removes one without touching the others. Afterwards it starts the remaining ones to check them.
- **Install**: type `3.15`, `3.13.1` or `newest`, pick one, and the app downloads it, installs it and deletes the installer.
- **Packages**: every package as a tile sized by its disk space, or as a list. Install, update or uninstall one or many. The app warns you when another package needs the one you are removing.
- **Projects**: shows which Python each `.venv` uses. Create, move or delete a `.venv`, and open the project in VS Code, CMD or PowerShell with it turned on.
- **Health**: finds projects that lost their Python, dead PATH entries, missing packages and old pip downloads.
- **Backups**: zips your code and its package list, and restores it to a new folder.

Most changes have an Undo button. Deleted `.venv` folders and backups go to the Recycle Bin.

![The Projects page in dark mode](docs/projects.png)

## Get it

Download it from [Releases](https://github.com/kacem001/Python-Manager/releases/latest).

- **Setup**: run `Python-Manager-0.1.0-Setup.exe`. It installs for you only, so it needs no administrator, and adds a Start menu entry. Remove it from Windows Settings, Apps.
- **Portable**: run `Python-Manager-0.1.0-Portable.exe` from any folder or USB stick. It keeps its settings in a `Python Manager data` folder next to it.

You do not need Python for either of them. The files are not signed yet, so Windows may show "Windows protected your PC" the first time. Press **More info**, then **Run anyway**.

To run it from the source code, double-click `Python Manager.bat`. That needs Python 3.10 or newer, and the internet the first time.

## Shortcuts

| Key | Action |
|---|---|
| Ctrl+1 to 4 | Switch page |
| Ctrl+N | Install a version |
| Ctrl+F | Find a package |
| Ctrl+A | Select all packages |
| Delete | Uninstall what is selected |
| Ctrl+Z | Undo the last change |
| Ctrl+D | Light or dark mode |
| F5 | Scan again |

You can also drop project folders, or a `requirements.txt`, on the window.

## Limits

- Windows only.
- Pythons from the Microsoft Store, conda and similar tools are shown, but some can only be removed by the program that installed them.
- Python stops making `.exe` installers from version 3.16. Newer versions need Python's own install manager.

## For developers

```powershell
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m pytest -m "not net"
```

To make the setup and portable files, install [NSIS](https://nsis.sourceforge.io) and run:

```powershell
.venv\Scripts\python packaging\build.py
```

They appear in `dist`. The version number is in `python_manager/__init__.py`.

`python_manager/core` does the work and has no window code. `python_manager/ui` is the window. Tests marked `net` use the internet and temporary folders.

## Licence

[MIT](LICENSE). You can use, change and share the code.

The app also includes parts by other people, listed in [THIRD-PARTY.txt](packaging/THIRD-PARTY.txt). Fonts: Bricolage Grotesque and Figtree, both under the SIL Open Font License.
