@echo off
REM Plane Comms Tracker launcher.
REM Starts the FastAPI server with the venv that already has all deps, then
REM opens the GUI in the default browser.
set PY=C:\Users\mwsan\HackRF\aetherlink-venv\Scripts\python.exe
cd /d "%~dp0"
start "" http://127.0.0.1:8000
"%PY%" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
