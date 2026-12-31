@echo off
title SafeSweep
cd /d "%~dp0"
set "APP_PY=.venv\Scripts\python.exe"

if not exist "app.py" goto notextracted
if exist "%APP_PY%" goto check
echo First start: setting up SafeSweep. This can take a few minutes.
py -3 -m venv .venv >nul 2>nul
if not exist "%APP_PY%" python -m venv .venv
if not exist "%APP_PY%" goto nopython

:check
"%APP_PY%" -c "import sys; sys.exit(sys.version_info < (3, 11))"
if errorlevel 1 goto nopython
"%APP_PY%" -c "import streamlit, psutil, rich, pandas, mcp" >nul 2>nul
if not errorlevel 1 goto run
"%APP_PY%" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed

:run
echo Opening SafeSweep...
"%APP_PY%" launcher.py
if errorlevel 1 pause
exit /b

:nopython
echo Python 3.11 or newer is needed. Install it from https://www.python.org/downloads/
echo Tick "Add python.exe to PATH" during installation. Delete the .venv folder here if it exists, then try again.
pause
exit /b 1

:failed
echo The setup did not finish. Check your internet connection and try again.
pause
exit /b 1

:notextracted
echo Extract the ZIP first: right-click it, choose Extract All, then open the extracted folder.
pause
exit /b 1
