@echo off
rem Doppelklick-Start fuer Windows: ruft start.ps1 ohne Skript-Sperre auf.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1"
echo.
echo BookForge wurde beendet. Fenster schliessen mit einer beliebigen Taste.
pause >nul
