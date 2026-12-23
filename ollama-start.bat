@echo off
setlocal enabledelayedexpansion
title ChatBI - Ollama (optional)
cd /d "%~dp0"

REM This script is OPTIONAL and separate from ChatBI's own model runtime.
REM ChatBI's local inference runs through llama.cpp/GGUF (see
REM models/runtime.py). Ollama is an unrelated local model runtime some
REM people also have installed. Starting it here does NOT change what
REM ChatBI itself uses for inference - see README.md / CODE_GUIDE.md.

set "NOPAUSE=%~1"
if not exist logs mkdir logs

where ollama >nul 2>nul
if errorlevel 1 (
    echo Ollama is not installed on this computer.
    echo This is optional and unrelated to ChatBI's own model support.
    if not "%NOPAUSE%"=="nopause" pause
    exit /b 1
)

call :check_health
if "!OLLAMA_UP!"=="1" (
    echo Ollama is already running - leaving it as is.
    if not "%NOPAUSE%"=="nopause" pause
    exit /b 0
)

echo Starting Ollama...
for /f "delims=" %%p in ('powershell -NoProfile -Command "$p = Start-Process -FilePath 'cmd.exe' -ArgumentList '/c ollama serve ^> logs\ollama.log 2^>^&1' -WindowStyle Hidden -PassThru; $p.Id"') do set "STARTED_PID=%%p"

if not defined STARTED_PID (
    echo Could not start Ollama. See logs\ollama.log if it was created.
    if not "%NOPAUSE%"=="nopause" pause
    exit /b 1
)

set "READY=0"
for /l %%i in (1,1,15) do (
    if "!READY!"=="0" (
        call :check_health
        if "!OLLAMA_UP!"=="1" (
            set "READY=1"
        ) else (
            timeout /t 1 /nobreak >nul
        )
    )
)

if "!READY!"=="0" (
    echo Ollama did not respond in time. Stopping the attempt.
    taskkill /PID !STARTED_PID! /T /F >nul 2>nul
    echo Check logs\ollama.log for details.
    if not "%NOPAUSE%"=="nopause" pause
    exit /b 1
)

echo !STARTED_PID! > ollama.pid
echo Ollama is running.
if not "%NOPAUSE%"=="nopause" pause
exit /b 0

REM =======================================================================
REM Subroutine: sets OLLAMA_UP=1 if Ollama's local API responds.
REM =======================================================================
:check_health
set "OLLAMA_UP=0"
for /f "delims=" %%s in ('powershell -NoProfile -Command "try { (Invoke-WebRequest -Uri 'http://127.0.0.1:11434/' -UseBasicParsing -TimeoutSec 2).StatusCode } catch { 0 }"') do set "OLLAMA_STATUS=%%s"
if "!OLLAMA_STATUS!"=="200" set "OLLAMA_UP=1"
exit /b 0
