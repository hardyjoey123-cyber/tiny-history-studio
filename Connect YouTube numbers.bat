@echo off
rem One-time: lets Tiny History read its own watch-time numbers from YouTube (read-only, free). See README "YouTube watch-time numbers".
cd /d "%~dp0"
.venv\Scripts\python.exe -m toon connect-youtube
pause
