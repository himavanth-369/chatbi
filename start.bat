@echo off
setlocal enabledelayedexpansion
title ChatBI
cd /d "%~dp0"

echo Starting ChatBI...
echo.

REM ---------------------------------------------------------------------
REM 0. Has install.bat been run at all?
REM ---------------------------------------------------------------------
if not exist venv\Scripts\python.exe (
    echo ChatBI has not been set up yet.
    echo Run install.bat first, then use this file from now on.
    echo.
    pause
    exit /b 1
)

venv\Scripts\python.exe -c "import flask, pandas" >nul 2>nul
if errorlevel 1 (
    echo The installed environment looks incomplete or broken.
    echo Run install.bat again to repair it.
    echo.
    pause
    exit /b 1
)

REM ---------------------------------------------------------------------
REM 1. Already running? Just open the browser.
REM ---------------------------------------------------------------------
if exist chatbi.pid (
    set /p EXISTING_PID=<chatbi.pid
    tasklist /FI "PID eq !EXISTING_PID!" 2>nul | find /I "!EXISTING_PID!" >nul
    if not errorlevel 1 (
        echo ChatBI is already running.
        start "" http://127.0.0.1:5000
        exit /b 0
    )
    REM stale pid file left over from a previous crash - clean it up
    del chatbi.pid >nul 2>nul
)

REM ---------------------------------------------------------------------
REM 2. Start the server in the background, without a visible console
REM ---------------------------------------------------------------------
if not exist logs mkdir logs
start "ChatBI Server" /min cmd /c "venv\Scripts\python.exe app.py > chatbi_server.log 2>&1"

REM ---------------------------------------------------------------------
REM 3. Wait for it to actually respond, rather than guessing with a fixed
REM    sleep. Checks the real HTTP endpoint, up to ~15 seconds.
REM ---------------------------------------------------------------------
set "READY=0"
for /l %%i in (1,1,30) do (
    if "!READY!"=="0" (
        for /f "delims=" %%s in ('powershell -NoProfile -Command "try { (Invoke-WebRequest -Uri 'http://127.0.0.1:5000/' -UseBasicParsing -TimeoutSec 2).StatusCode } catch { 0 }"') do set "HTTP_STATUS=%%s"
        if "!HTTP_STATUS!"=="200" (
            set "READY=1"
        ) else (
            timeout /t 1 /nobreak >nul
        )
    )
)

if "%READY%"=="0" (
    echo.
    echo ChatBI did not respond in time. It may still be starting, or it
    echo may have failed. Check chatbi_server.log for the reason - look
    echo near the end of the file for the most recent error.
    echo.
    pause
    exit /b 1
)

start "" http://127.0.0.1:5000
echo ChatBI is running at http://127.0.0.1:5000
echo Use stop.bat to shut it down.
echo.
