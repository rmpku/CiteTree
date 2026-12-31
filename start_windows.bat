@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
set "PYTHONUTF8=1"
pushd "%~dp0" || exit /b 1
set "PY=.venv\Scripts\python.exe"
if exist "%PY%" (
    "%PY%" -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
    if errorlevel 1 goto broken
    goto dependencies
)
echo Preparing CiteTree for first use...
py -3.12 -V >nul 2>&1
if not errorlevel 1 (
    py -3.12 -m venv .venv
    if errorlevel 1 goto failed
    goto dependencies
)
py -3 -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
if not errorlevel 1 (
    py -3 -m venv .venv
    if errorlevel 1 goto failed
    goto dependencies
)
python -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
if errorlevel 1 goto missing
python -m venv .venv
if errorlevel 1 goto failed

:dependencies
"%PY%" -c "import pypdfium2, docx, PIL" >nul 2>&1
if not errorlevel 1 goto launch
echo Installing project dependencies. Please stay connected to the internet...
"%PY%" -m pip install -r requirements.txt
if errorlevel 1 goto failed

:launch
echo Opening CiteTree. Keep this window open while using the app.
"%PY%" server.py --open
if errorlevel 1 goto failed
popd
exit /b 0

:missing
echo Install Python 3.10 or later, preferably 3.12, then double-click start_windows.bat again.
echo https://www.python.org/downloads/windows/
goto failed

:broken
echo The .venv environment is unavailable. Ask Codex to recreate it in this folder.
:failed
echo Startup failed. Check the messages above or see docs/guide.md.
popd
pause
exit /b 1
