@echo off
rem Double-click to open the Shiori VN Maker editor (the projects window comes first).
rem Tip: drag a story file (story.vnproj) onto this file to open that story directly.
title Shiori VN Maker
cd /d "%~dp0"
call "%~dp0_setup.bat"
if errorlevel 1 exit /b 1
start "" ".venv\Scripts\pythonw.exe" -m vnmaker edit %*
