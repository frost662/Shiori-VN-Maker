@echo off
rem Opens the sample story "Rainy Station" in the editor, so you can see how it is built.
cd /d "%~dp0"
call "%~dp0_setup.bat"
if errorlevel 1 exit /b 1
start "" ".venv\Scripts\pythonw.exe" -m vnmaker edit "samples\rainy_station\story.vnproj"
