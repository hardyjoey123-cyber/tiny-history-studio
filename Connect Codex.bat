@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" -m toon connect-codex
if errorlevel 1 pause
