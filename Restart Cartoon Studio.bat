@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" -m toon connect-codex
if errorlevel 1 (
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m toon restart
if errorlevel 1 pause
