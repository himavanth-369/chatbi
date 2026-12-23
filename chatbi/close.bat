@echo off
setlocal enabledelayedexpansion
title ChatBI - Stopping...
cd /d "%~dp0"

echo Stopping ChatBI...
echo.

set STOPPED_SOMETHING=0

if exist chatbi.pid (
    set /p CHATBI_PID=<chatbi.pid
    if not "!CHATBI_PID!"=="" (
        tasklist /FI "PID eq !CHATBI_PID!" 2>nul | find /I "!CHATBI_PID!" >nul
        if not errorlevel 1 (
            REM /T also stops any helper subprocesses (e.g. an analysis
            REM that was running when you clicked this)
            taskkill /PID !CHATBI_PID! /T /F >nul 2>nul
            set STOPPED_SOMETHING=1
        )
    )
    del chatbi.pid >nul 2>nul
)

REM Fallback in case the PID file was missing or stale: also close any
REM leftover window titled "ChatBI Server".
tasklist /FI "WINDOWTITLE eq ChatBI Server*" 2>nul | find /I "cmd.exe" >nul
if not errorlevel 1 (
    taskkill /FI "WINDOWTITLE eq ChatBI Server*" /T /F >nul 2>nul
    set STOPPED_SOMETHING=1
)

echo.
if "!STOPPED_SOMETHING!"=="1" (
    echo ChatBI has been stopped.
) else (
    echo ChatBI does not appear to be running - nothing to stop.
)
echo You can close this window now.
echo.
pause
