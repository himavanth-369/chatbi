@echo off
setlocal enabledelayedexpansion
title ChatBI - Ollama (optional)
cd /d "%~dp0"

set "NOPAUSE=%~1"

if not exist ollama.pid (
    echo Ollama was not started by ChatBI's scripts, so there is nothing
    echo to stop here. If it's running, it was started another way and
    echo will be left alone.
    if not "%NOPAUSE%"=="nopause" pause
    exit /b 0
)

set /p OLLAMA_PID=<ollama.pid

if "!OLLAMA_PID!"=="" (
    del ollama.pid >nul 2>nul
    echo Ollama is not currently running.
    if not "%NOPAUSE%"=="nopause" pause
    exit /b 0
)

tasklist /FI "PID eq !OLLAMA_PID!" 2>nul | find /I "!OLLAMA_PID!" >nul
if errorlevel 1 (
    del ollama.pid >nul 2>nul
    echo Ollama is not currently running.
    if not "%NOPAUSE%"=="nopause" pause
    exit /b 0
)

echo Stopping Ollama...
taskkill /PID !OLLAMA_PID! /T /F >nul 2>nul
timeout /t 1 /nobreak >nul
del ollama.pid >nul 2>nul
echo Ollama has been stopped.
if not "%NOPAUSE%"=="nopause" pause
