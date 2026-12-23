@echo off
setlocal
title ChatBI + Ollama (optional)
cd /d "%~dp0"

REM Convenience only. ChatBI's own model runtime is llama.cpp/GGUF
REM (models/runtime.py) and does not use Ollama even when this script
REM starts it. See README.md / CODE_GUIDE.md for the distinction between
REM the two runtimes - starting Ollama here does not change what ChatBI
REM loads or how "Load model" behaves.

call "%~dp0ollama-start.bat" nopause
echo.
call "%~dp0start.bat"
