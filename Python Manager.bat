@echo off
rem Starts the app. The first time, it makes a private .venv and downloads what the app needs.
cd /d "%~dp0"
".venv\Scripts\python.exe" -c "import PySide6, packaging" 2>nul && goto run
echo Setting up Python Manager. This happens only once.
where py >nul 2>nul && (py -m venv .venv) || (python -m venv .venv)
if errorlevel 1 goto bad
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check "PySide6-Essentials>=6.7" "packaging>=23"
if errorlevel 1 goto bad
:run
start "" ".venv\Scripts\pythonw.exe" -m python_manager
exit /b 0
:bad
echo.
echo Setup did not finish. You need Python 3.10 or newer and an internet connection.
pause
exit /b 1
