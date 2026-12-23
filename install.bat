@echo off
setlocal enabledelayedexpansion
title ChatBI - Installer
cd /d "%~dp0"

if not exist logs mkdir logs
set "INSTALL_LOG=logs\install.log"
echo ============================================== > "%INSTALL_LOG%"
echo ChatBI install log - %DATE% %TIME%             >> "%INSTALL_LOG%"
echo ============================================== >> "%INSTALL_LOG%"

echo ================================================
echo   ChatBI - Installer
echo   (one-time setup - use start.bat afterward)
echo ================================================
echo.

set "WAS_ALREADY_SET_UP=0"
if exist venv if exist chatbi_configured.flag set "WAS_ALREADY_SET_UP=1"

REM ---------------------------------------------------------------------
REM 1-2. Detect Python and its version. Prefer a version known to have
REM      prebuilt llama-cpp-python wheels (3.10-3.12) via the "py" launcher
REM      if it's available, without touching the system's default python.
REM ---------------------------------------------------------------------
set "PY_LAUNCHER_OK=0"
py -0p >nul 2>>"%INSTALL_LOG%"
if not errorlevel 1 set "PY_LAUNCHER_OK=1"

set "PYTHON_CMD="
if "%PY_LAUNCHER_OK%"=="1" (
    for %%v in (3.12 3.11 3.10) do (
        if not defined PYTHON_CMD (
            py -%%v -c "1" >nul 2>>"%INSTALL_LOG%"
            if not errorlevel 1 set "PYTHON_CMD=py -%%v"
        )
    )
)

if not defined PYTHON_CMD (
    where python >nul 2>nul
    if not errorlevel 1 set "PYTHON_CMD=python"
)

if not defined PYTHON_CMD (
    echo [ERROR] Python was not found on this computer.
    echo.
    echo Install Python 3.10, 3.11, or 3.12 from:
    echo     https://www.python.org/downloads/
    echo.
    echo IMPORTANT: tick "Add python.exe to PATH" during installation.
    echo Then double-click this file again.
    echo.
    pause
    exit /b 1
)

for /f "tokens=*" %%v in ('%PYTHON_CMD% --version 2^>^&1') do set "PY_VERSION_STRING=%%v"
echo Using %PY_VERSION_STRING% ^(%PYTHON_CMD%^)
echo Using %PY_VERSION_STRING% (%PYTHON_CMD%) >> "%INSTALL_LOG%"
echo.

for /f "tokens=2 delims= " %%v in ("%PY_VERSION_STRING%") do set "PY_VERSION_NUM=%%v"
for /f "tokens=1,2 delims=." %%a in ("%PY_VERSION_NUM%") do (
    set "PY_MAJOR=%%a"
    set "PY_MINOR=%%b"
)

set "PY_VERSION_SUPPORTED=1"
if "%PY_MAJOR%"=="3" (
    if %PY_MINOR% LSS 10 set "PY_VERSION_SUPPORTED=0"
    if %PY_MINOR% GTR 12 set "PY_VERSION_SUPPORTED=0"
) else (
    set "PY_VERSION_SUPPORTED=0"
)

if "%PY_VERSION_SUPPORTED%"=="0" (
    echo [NOTE] Local model support ^(llama-cpp-python^) most reliably has
    echo prebuilt installers for Python 3.10, 3.11, or 3.12. You're running
    echo %PY_VERSION_STRING%, so that step below may need to compile from
    echo source, which requires a C++ compiler, or may not succeed at all.
    echo ChatBI itself still works fine on this version either way - only
    echo real local-model inference is affected; the built-in demo engine
    echo is not.
    echo.
)

REM ---------------------------------------------------------------------
REM 3. Create a private virtual environment (first run only)
REM ---------------------------------------------------------------------
if not exist venv (
    echo Setting up ChatBI for the first time - this only happens once...
    %PYTHON_CMD% -m venv venv >> "%INSTALL_LOG%" 2>&1
    if errorlevel 1 (
        echo [ERROR] Could not create the Python environment. See %INSTALL_LOG%.
        pause
        exit /b 1
    )
)

REM ---------------------------------------------------------------------
REM 4. Install normal requirements
REM ---------------------------------------------------------------------
echo Installing required packages ^(this can take a few minutes the first time^)...
venv\Scripts\python.exe -m pip install --upgrade pip --quiet >> "%INSTALL_LOG%" 2>&1
venv\Scripts\python.exe -m pip install -r requirements.txt --quiet >> "%INSTALL_LOG%" 2>&1
if errorlevel 1 (
    echo.
    echo [ERROR] Could not install the required packages. Check your internet
    echo connection, then see %INSTALL_LOG% for details, and run this file again.
    echo.
    pause
    exit /b 1
)
echo Packages ready.
echo.

REM ---------------------------------------------------------------------
REM 5-9. Local model support (llama-cpp-python): check first, then try a
REM      PREBUILT CPU wheel before ever attempting a source build, verify
REM      by actually importing it afterward, and never claim success on
REM      an assumption.
REM ---------------------------------------------------------------------
echo Checking local model support ^(llama-cpp-python^)...
call :verify_llama_cpp
if "%LLAMA_VERIFIED%"=="1" (
    echo Local model support is already installed ^(version %LLAMA_VERSION%^).
    goto :LLAMA_DONE
)

echo Local model support is not installed yet. This is optional - ChatBI
echo works without it, using a built-in demo engine instead.
echo.
echo Attempting a prebuilt CPU installation ^(no compiler required^)...
venv\Scripts\python.exe -m pip install llama-cpp-python --prefer-binary --no-cache-dir --quiet --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu >> "%INSTALL_LOG%" 2>&1

call :verify_llama_cpp
if "%LLAMA_VERIFIED%"=="1" (
    echo Local model support installed ^(version %LLAMA_VERSION%, prebuilt CPU wheel^).
    goto :LLAMA_DONE
)

echo Prebuilt CPU wheel was not available for this Python/platform.
echo Falling back to a standard installation attempt. This may try to
echo compile from source, which requires a C++ compiler and can take
echo several minutes, or may simply fail cleanly if one isn't present.
echo.
venv\Scripts\python.exe -m pip install llama-cpp-python --quiet >> "%INSTALL_LOG%" 2>&1

call :verify_llama_cpp
if "%LLAMA_VERIFIED%"=="1" (
    echo Local model support installed ^(version %LLAMA_VERSION%^).
) else (
    echo.
    echo Local model support could not be installed. ChatBI will still run
    echo normally using its built-in demo engine. Full details were written
    echo to %INSTALL_LOG%. Common next steps:
    echo   - Install "Desktop development with C++" via Visual Studio Build
    echo     Tools, then run install.bat again.
    echo   - Or try a different Python version ^(3.10-3.12 recommended^).
    echo.
)

:LLAMA_DONE
echo.

REM ---------------------------------------------------------------------
REM Mark setup as complete, then hand off to start.bat - but only
REM auto-start on a genuinely fresh install, not on a re-run.
REM ---------------------------------------------------------------------
echo done > chatbi_configured.flag

echo ================================================
echo   Setup complete.
echo   From now on, use start.bat to launch ChatBI,
echo   and stop.bat to stop it.
echo ================================================
echo.

if "%WAS_ALREADY_SET_UP%"=="1" (
    echo ChatBI was already set up. Not starting it automatically -
    echo run start.bat when you're ready.
    echo.
    pause
    exit /b 0
)

echo Starting ChatBI now...
echo.
call "%~dp0start.bat"
exit /b 0

REM =======================================================================
REM Subroutine: verifies llama-cpp-python by actually importing it, not by
REM trusting pip's exit code alone. Sets LLAMA_VERIFIED (0/1) and
REM LLAMA_VERSION.
REM =======================================================================
:verify_llama_cpp
set "LLAMA_VERIFIED=0"
set "LLAMA_VERSION="
venv\Scripts\python.exe -c "import llama_cpp; print('LLAMA_CPP_OK'); print(getattr(llama_cpp, '__version__', 'unknown'))" > "%TEMP%\chatbi_llama_check.tmp" 2>>"%INSTALL_LOG%"
type "%TEMP%\chatbi_llama_check.tmp" >> "%INSTALL_LOG%"
findstr /C:"LLAMA_CPP_OK" "%TEMP%\chatbi_llama_check.tmp" >nul 2>nul
if not errorlevel 1 (
    set "LLAMA_VERIFIED=1"
    for /f "skip=1 tokens=*" %%v in ('type "%TEMP%\chatbi_llama_check.tmp"') do (
        if not defined LLAMA_VERSION set "LLAMA_VERSION=%%v"
    )
)
del "%TEMP%\chatbi_llama_check.tmp" >nul 2>nul
exit /b 0
