@echo off
rem Double-click start for Windows: runs start.ps1 without the script execution policy block.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1"
echo.
echo BookForge has stopped. Press any key to close this window.
pause >nul
