@echo off
rem Double-click to start the platform. The first start installs everything.
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe py -3.12 -m venv .venv
if not exist .venv\installed (
  .venv\Scripts\python -m pip install -r requirements.txt || (pause & exit /b 1)
  echo done > .venv\installed
)
.venv\Scripts\python run.py
pause
