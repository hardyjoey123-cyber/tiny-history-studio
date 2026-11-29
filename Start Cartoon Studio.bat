@echo off
rem Cartoon Studio - double-click to start. It runs in the background (no window stays open) and opens the status page.
rem If it is already running, this just opens the status page.
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    echo The studio's Python environment is missing. Ask Claude to set up the Cartoon Studio again.
    pause
    exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" -m toon run
exit /b
