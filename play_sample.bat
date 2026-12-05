@echo off
rem Plays the sample story "Rainy Station" in the player.
cd /d "%~dp0"
call "%~dp0_setup.bat"
if errorlevel 1 exit /b 1
start "" ".venv\Scripts\pythonw.exe" -m vnmaker play "samples\rainy_station\story.vnproj"
