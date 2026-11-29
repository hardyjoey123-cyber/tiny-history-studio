@echo off
rem Stops the Cartoon Studio. Unfinished work continues from its last checkpoint next time it starts.
cd /d "%~dp0"
".venv\Scripts\python.exe" -m toon stop
timeout /t 3 >nul
exit /b
