@echo off
setlocal enabledelayedexpansion
title ChatBI - Installer
cd /d "%~dp0"

echo ================================================
echo   ChatBI - Local Conversational BI
echo   Installer / Launcher
echo ================================================
echo.

REM ---------------------------------------------------------------------
REM 0. If ChatBI is already running, don't start a second copy - just open
REM    the browser to it.
REM ---------------------------------------------------------------------
if exist chatbi.pid (
    set /p EXISTING_PID=<chatbi.pid
    tasklist /FI "PID eq !EXISTING_PID!" 2>nul | find /I "!EXISTING_PID!" >nul
    if not errorlevel 1 (
        echo ChatBI already appears to be running.
        echo Opening it in your browser...
        start "" http://127.0.0.1:5000
        echo.
        echo If a page doesn't load, run close.bat first, then run this file again.
        pause
        exit /b 0
    )
)

REM ---------------------------------------------------------------------
REM 1. Check Python is installed and on PATH
REM ---------------------------------------------------------------------
where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python was not found on this computer.
    echo.
    echo Please install Python 3.10 or newer from:
    echo     https://www.python.org/downloads/
    echo.
    echo IMPORTANT: on the first install screen, tick the box that says
    echo "Add python.exe to PATH" before clicking Install.
    echo.
    echo Once Python is installed, double-click this file again.
    echo.
    pause
    exit /b 1
)

for /f "tokens=2 delims= " %%v in ('python --version 2^>^&1') do set PY_VERSION=%%v
echo Found Python %PY_VERSION%
echo.

REM ---------------------------------------------------------------------
REM 2. Create a private virtual environment (first run only)
REM ---------------------------------------------------------------------
if not exist venv (
    echo Setting up ChatBI for the first time - this only happens once...
    python -m venv venv
    if errorlevel 1 (
        echo [ERROR] Could not create the Python environment.
        pause
        exit /b 1
    )
)

REM ---------------------------------------------------------------------
REM 3. Install / update required packages
REM ---------------------------------------------------------------------
echo Installing required packages ^(this can take a few minutes the first time^)...
venv\Scripts\python.exe -m pip install --upgrade pip --quiet
venv\Scripts\python.exe -m pip install -r requirements.txt --quiet
if errorlevel 1 (
    echo.
    echo [ERROR] Something went wrong installing the required packages.
    echo Check your internet connection and try running this file again.
    echo.
    pause
    exit /b 1
)
echo Packages ready.
echo.

REM ---------------------------------------------------------------------
REM 4. Start the ChatBI server in its own window, in the background
REM ---------------------------------------------------------------------
if exist chatbi.pid del chatbi.pid >nul 2>nul

echo Starting ChatBI...
start "ChatBI Server" /min cmd /c "venv\Scripts\python.exe app.py > chatbi_server.log 2>&1"

REM Wait for the server to write its PID file and come up
set WAIT_COUNT=0
:WAIT_FOR_PID
if exist chatbi.pid goto :PID_FOUND
set /a WAIT_COUNT+=1
if !WAIT_COUNT! GEQ 30 goto :PID_TIMEOUT
timeout /t 1 /nobreak >nul
goto :WAIT_FOR_PID

:PID_TIMEOUT
echo [WARNING] ChatBI is taking longer than expected to start.
echo Check chatbi_server.log for details if the browser page doesn't load.
goto :OPEN_BROWSER

:PID_FOUND
timeout /t 1 /nobreak >nul

:OPEN_BROWSER
start "" http://127.0.0.1:5000

echo.
echo ================================================
echo   ChatBI is running at http://127.0.0.1:5000
echo   It should now be open in your browser.
echo.
echo   A window titled "ChatBI Server" is running
echo   in the background - you can minimize it,
echo   but don't close it directly.
echo.
echo   To stop ChatBI, double-click close.bat
echo ================================================
echo.
pause
