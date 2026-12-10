@echo off
cd /d "%~dp0"
where py >nul 2>&1
if not errorlevel 1 (
  py -3 setup_windows.py
) else (
  python setup_windows.py
)
if errorlevel 1 pause
