@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONHOME="
set "PYTHONPATH="
set "URL=http://127.0.0.1:18763"
pushd "%~dp0" || goto folder
if not exist "server.py" goto incomplete
if not exist "requirements.txt" goto incomplete
if not exist "web\index.html" goto incomplete

rem Reopen only a recognizable CiteTree service, even if Python is missing.
if not exist "%SystemRoot%\System32\curl.exe" goto setup
"%SystemRoot%\System32\curl.exe" -q --noproxy "*" -fs --max-time 2 "%URL%/" | findstr /L /C:"<title>CiteTree" >nul
if errorlevel 1 goto setup
"%SystemRoot%\System32\curl.exe" -q --noproxy "*" -fs --max-time 2 "%URL%/models" | findstr /L /C:"Codex" >nul
if errorlevel 1 goto setup
if not exist "citetree\VERSION" goto incomplete
set /p "CT_VERSION="<"citetree\VERSION"
"%SystemRoot%\System32\curl.exe" -q --noproxy "*" -fs --max-time 3 "%URL%/version/%CT_VERSION%" >nul
if errorlevel 1 (
    echo CiteTree v%CT_VERSION% cannot reuse the running version. Finish tasks and close all previous CiteTree tabs.
    echo If the old controller is visible, click Quit. Wait a few seconds, then reopen this version.
    goto failed
)
echo CiteTree is already running. Open %URL% if the browser does not appear.
start "" "%URL%"
popd
exit /b 0

:setup
set "ENV_DIR=.venv"
if not exist ".venv" goto create
call :check_env
if not errorlevel 1 goto dependencies
echo Existing environment unavailable. Keeping it intact and using .venv-citetree.
set "ENV_DIR=.venv-citetree"
if not exist ".venv-citetree" goto create
call :check_env
if not errorlevel 1 goto dependencies
echo Both project environments are unavailable. Extract a fresh copy into a new folder.
goto failed

:create
echo Preparing CiteTree for first use...
for %%V in (-3.12 -3) do (
    py %%V -c "import sys, venv, ensurepip; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
    if not errorlevel 1 (
        py %%V -m venv "%ENV_DIR%"
        if not errorlevel 1 goto dependencies
    )
)
rem Check every Python on PATH, then common per-user and Conda installs.
for /f "delims=" %%P in ('where.exe $PATH:python.exe 2^>nul') do (
    set "CANDIDATE=%%P"
    call :try_python
    if not errorlevel 1 goto dependencies
)
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python*") do (
    set "CANDIDATE=%%~D\python.exe"
    call :try_python
    if not errorlevel 1 goto dependencies
)
for %%P in ("%USERPROFILE%\anaconda3\python.exe" "%USERPROFILE%\miniconda3\python.exe" "%ProgramData%\anaconda3\python.exe" "%ProgramData%\miniconda3\python.exe") do (
    set "CANDIDATE=%%~P"
    call :try_python
    if not errorlevel 1 goto dependencies
)
echo Cannot prepare a local environment. Extract to a writable folder and use Python 3.10 or newer.
echo Recommended: Python 3.12 from https://www.python.org/downloads/windows/
goto failed

:try_python
if not exist "%CANDIDATE%" exit /b 1
"%CANDIDATE%" -c "import sys, venv, ensurepip; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
if errorlevel 1 exit /b 1
"%CANDIDATE%" -m venv "%ENV_DIR%"
exit /b %errorlevel%

:check_env
if not exist "%ENV_DIR%\Scripts\python.exe" exit /b 1
"%ENV_DIR%\Scripts\python.exe" -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
exit /b %errorlevel%

:dependencies
set "PY=%ENV_DIR%\Scripts\python.exe"
"%PY%" -c "import pypdfium2, docx, PIL" >nul 2>&1
if not errorlevel 1 goto launch
echo Installing project dependencies. Please stay connected to the internet...
"%PY%" -m pip --version >nul 2>&1
if errorlevel 1 "%PY%" -m ensurepip
"%PY%" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
    echo Check your network connection and the installation error above, then retry.
    goto failed
)

:launch
echo Keep this window open. If the browser does not appear, open %URL% once the server starts.
"%PY%" server.py --open
if errorlevel 1 goto failed
popd
exit /b 0

:incomplete
echo Extract the entire CiteTree ZIP before double-clicking start_windows.bat.
:failed
popd
:folder
echo Startup failed. Check the messages above or see docs/guide.md.
pause
exit /b 1
