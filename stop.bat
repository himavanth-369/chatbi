@echo off
setlocal enabledelayedexpansion
title ChatBI - Stopping...
cd /d "%~dp0"

if not exist chatbi.pid (
    echo ChatBI is not currently running.
    pause
    exit /b 0
)

set /p CHATBI_PID=<chatbi.pid

if "!CHATBI_PID!"=="" (
    del chatbi.pid >nul 2>nul
    echo ChatBI is not currently running.
    pause
    exit /b 0
)

tasklist /FI "PID eq !CHATBI_PID!" 2>nul | find /I "!CHATBI_PID!" >nul
if errorlevel 1 (
    del chatbi.pid >nul 2>nul
    echo ChatBI is not currently running.
    pause
    exit /b 0
)

echo Stopping ChatBI...
taskkill /PID !CHATBI_PID! /T /F >nul 2>nul
timeout /t 1 /nobreak >nul

tasklist /FI "PID eq !CHATBI_PID!" 2>nul | find /I "!CHATBI_PID!" >nul
if not errorlevel 1 (
    echo ChatBI did not stop cleanly. You may need to close it manually.
    pause
    exit /b 1
)

del chatbi.pid >nul 2>nul
echo ChatBI has been stopped.
echo.
pause
