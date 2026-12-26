<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/banner-dark.svg">
    <img src="docs/banner-light.svg" width="100%" alt="Python Manager. Remove one Python. The others stay untouched.">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/kacem001/Python-Manager/releases/latest"><img src="https://img.shields.io/github/v/release/kacem001/Python-Manager?style=flat-square&label=release&color=1f66b0" alt="Latest release"></a>
  <a href="https://github.com/kacem001/Python-Manager/releases"><img src="https://img.shields.io/github/downloads/kacem001/Python-Manager/total?style=flat-square&label=downloads&color=16734a" alt="Total downloads"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/kacem001/Python-Manager?style=flat-square&label=licence&color=7a5cc9" alt="MIT licence"></a>
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-0078d4?style=flat-square" alt="Windows 10 and 11">
  <img src="https://img.shields.io/badge/Python-3.10%2B-ffd24a?style=flat-square&logo=python&logoColor=white" alt="Source code needs Python 3.10 or newer">
  <img src="https://img.shields.io/badge/PySide6-Qt%206-41cd52?style=flat-square&logo=qt&logoColor=white" alt="Made with PySide6 and Qt 6">
</p>

<p align="center">
  <b>See every Python on your Windows PC, what is inside it, and which projects use it.</b><br>
  Install, update and remove versions, packages and <code>.venv</code> folders with a click. No terminal needed.
</p>

<p align="center">
  <a href="https://github.com/kacem001/Python-Manager/releases/download/v0.1.1/Python-Manager-0.1.1-Setup.exe"><img src="docs/get-setup.svg" height="62" alt="Download Setup"></a>
  &nbsp;
  <a href="https://github.com/kacem001/Python-Manager/releases/download/v0.1.1/Python-Manager-0.1.1-Portable.exe"><img src="docs/get-portable.svg" height="62" alt="Download Portable"></a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/versions-dark.png">
    <img src="docs/versions-light.png" width="100%" alt="The Versions page: four Python versions, their sizes, and the packages in the selected one drawn as tiles">
  </picture>
</p>

> [!NOTE]
> You do not need Python to use the app. The files are not signed yet, so Windows may show "Windows protected your PC". Press **More info**, then **Run anyway**.

## What it does

<table>
  <tr>
    <td width="72" align="center"><img src="docs/icon-versions.svg" width="44" alt=""></td>
    <td><b>Clean uninstall</b><br>Removes one Python with its packages, PATH entries and leftovers. Then it starts the others to check that they still work.</td>
  </tr>
  <tr>
    <td align="center"><img src="docs/icon-install.svg" width="44" alt=""></td>
    <td><b>Easy install</b><br>Type <code>3.13</code>, <code>3.13.1</code> or <code>newest</code> and pick one. The app downloads it, installs it and deletes the installer.</td>
  </tr>
  <tr>
    <td align="center"><img src="docs/icon-packages.svg" width="44" alt=""></td>
    <td><b>Packages you can see</b><br>Every package is a tile sized by its disk space. Install, update or remove one or many. You get a warning when another package needs it.</td>
  </tr>
  <tr>
    <td align="center"><img src="docs/icon-projects.svg" width="44" alt=""></td>
    <td><b>Projects and .venv</b><br>Shows which Python each project uses. Create, move or delete a <code>.venv</code>, and open the project in VS Code, CMD or PowerShell with it turned on.</td>
  </tr>
  <tr>
    <td align="center"><img src="docs/icon-health.svg" width="44" alt=""></td>
    <td><b>Health check</b><br>Finds projects that lost their Python, missing packages, dead PATH entries and old downloads. Most have a button that fixes them.</td>
  </tr>
  <tr>
    <td align="center"><img src="docs/icon-backups.svg" width="44" alt=""></td>
    <td><b>Backups</b><br>Zips your code with its package list. Restoring makes a new folder and never overwrites one.</td>
  </tr>
</table>

Most changes have an **Undo** button, and deleted `.venv` folders go to the Recycle Bin.

## See it

<table>
  <tr>
    <td width="50%"><img src="docs/uninstall.png" alt="The uninstall window shows which versions stay and which one is removed"><br><b>Uninstall:</b> see what stays and what goes</td>
    <td width="50%"><img src="docs/install.png" alt="The install window with a search for 3.1 and matching versions"><br><b>Install:</b> type a version and pick it</td>
  </tr>
  <tr>
    <td><picture><source media="(prefers-color-scheme: dark)" srcset="docs/projects-dark.png"><img src="docs/projects-light.png" alt="The Projects page with five projects and the packages of one"></picture><br><b>Projects:</b> every <code>.venv</code> and its packages</td>
    <td><img src="docs/health.png" alt="The Health page in dark mode with two things to fix"><br><b>Health:</b> problems with a button to fix them</td>
  </tr>
</table>

## Get started

1. Download **Setup** or **Portable** with the buttons above.
2. Open the app. It finds your Pythons and projects by itself.
3. Click a version or a project to see what is inside.

| | Setup | Portable |
|---|---|---|
| **Best for** | Your own PC | A USB stick, or trying it out |
| **Start menu entry** | Yes | No |
| **Administrator needed** | No | No |
| **Settings are kept in** | Your Windows profile | A folder next to the app |

You can also drop project folders, or a `requirements.txt`, on the window.

<details>
<summary><b>Keyboard shortcuts</b></summary>
<br>

| Key | Action |
|---|---|
| <kbd>Ctrl</kbd> + <kbd>1</kbd> to <kbd>4</kbd> | Switch page |
| <kbd>Ctrl</kbd> + <kbd>N</kbd> | Install a version |
| <kbd>Ctrl</kbd> + <kbd>F</kbd> | Find a package |
| <kbd>Ctrl</kbd> + <kbd>A</kbd> | Select all packages |
| <kbd>Delete</kbd> | Uninstall what is selected |
| <kbd>Ctrl</kbd> + <kbd>Z</kbd> | Undo the last change |
| <kbd>Ctrl</kbd> + <kbd>D</kbd> | Light or dark mode |
| <kbd>F5</kbd> | Scan again |

</details>

<details>
<summary><b>Limits</b></summary>
<br>

- Windows only.
- Pythons from the Microsoft Store, conda and similar tools are shown, but some can only be removed by the program that installed them.
- Python stops making `.exe` installers from version 3.16. Newer versions need Python's own install manager.

</details>

## Built with

<p>
  <img src="https://img.shields.io/badge/Python-3776ab?style=for-the-badge&logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/PySide6-41cd52?style=for-the-badge&logo=qt&logoColor=white" alt="PySide6">
  <img src="https://img.shields.io/badge/pytest-0a9edc?style=for-the-badge&logo=pytest&logoColor=white" alt="pytest">
  <img src="https://img.shields.io/badge/PyInstaller-4a5d71?style=for-the-badge" alt="PyInstaller">
  <img src="https://img.shields.io/badge/NSIS-1f66b0?style=for-the-badge" alt="NSIS">
</p>

| Library | What it does here |
|---|---|
| [PySide6](https://doc.qt.io/qtforpython-6/) (Qt 6) | The window, the drawing and the Recycle Bin |
| [packaging](https://packaging.pypa.io) | Compares versions and reads what packages need |
| [pytest](https://pytest.org) | The tests |
| [PyInstaller](https://pyinstaller.org) | Turns the code into an `.exe` |
| [NSIS](https://nsis.sourceforge.io) | Makes the Setup file |
| [Bricolage Grotesque](https://github.com/ateliertriay/bricolage) and [Figtree](https://github.com/erikdkennedy/figtree) | The fonts |

Everything else, such as downloads and reading the registry, uses Python's standard library.

<details>
<summary><b>Run or build it from the source code</b></summary>
<br>

To run it, double-click `Python Manager.bat`. That needs Python 3.10 or newer, and the internet the first time.

To run the tests:

```powershell
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m pytest -m "not net"
```

To make the Setup and Portable files, install [NSIS](https://nsis.sourceforge.io) and run this. They appear in `dist`.

```powershell
.venv\Scripts\python packaging\build.py
```

`python_manager/core` does the work and has no window code. `python_manager/ui` is the window. `docs/make_images.py` draws the pictures on this page.

</details>

## Help and licence

Found a bug or have an idea? [Open an issue](https://github.com/kacem001/Python-Manager/issues).

Python Manager uses the [MIT licence](LICENSE): you can use, change and share it. It includes parts by other people, listed in [THIRD-PARTY.txt](packaging/THIRD-PARTY.txt).
