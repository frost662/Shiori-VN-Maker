@echo off
rem Internal helper used by the other .bat files.
rem Finds Python, builds a private environment (.venv) on the first run,
rem and installs what Shiori VN Maker needs into it. Nothing else on your PC is touched.
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" goto have_env

set "PYCMD="
py -3 --version >nul 2>&1
if not errorlevel 1 set "PYCMD=py -3"
if defined PYCMD goto check_version
python --version >nul 2>&1
if not errorlevel 1 set "PYCMD=python"
if not defined PYCMD goto no_python

:check_version
%PYCMD% -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)"
if errorlevel 1 goto old_python

echo.
echo First run: setting things up. This takes a few minutes and only happens once.
echo.
%PYCMD% -m venv .venv
if errorlevel 1 goto failed

:have_env
".venv\Scripts\python.exe" -c "import PySide6, PyInstaller" >nul 2>&1
if not errorlevel 1 goto check_maker
echo Downloading what Shiori VN Maker needs: the window toolkit (PySide6) and the program builder
echo (PyInstaller, which makes the game's .exe). This is a few hundred MB, please wait...
echo.
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed

:check_maker
".venv\Scripts\python.exe" -c "import vnmaker.editor.window, vnmaker.player"
if errorlevel 1 goto failed
exit /b 0

:no_python
echo.
echo Python was not found on this computer.
echo.
echo 1. Download Python from https://www.python.org/downloads/
echo 2. In the installer, TICK the box "Add python.exe to PATH"
echo 3. Run this file again.
echo.
pause
exit /b 1

:old_python
echo.
echo Your Python is too old. Shiori VN Maker needs Python 3.9 or newer.
echo Download a current version from https://www.python.org/downloads/
echo.
pause
exit /b 1

:failed
echo.
echo Something went wrong during setup. The message above says what.
echo Common fixes: check your internet connection and try again, or install
echo Python 3.12 from https://www.python.org/downloads/ and delete the .venv folder here.
echo.
pause
exit /b 1
