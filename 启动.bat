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
echo 正在准备 CiteTree 首次启动环境...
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
echo 正在为当前项目安装依赖，请保持网络连接...
"%PY%" -m pip install -r requirements.txt
if errorlevel 1 goto failed

:launch
echo 正在打开 CiteTree，请保持此窗口运行。关闭窗口可停止服务。
"%PY%" server.py --open
if errorlevel 1 goto failed
popd
exit /b 0

:missing
echo 需要安装 Python 3.10 或更高版本，建议使用 3.12。安装后请重新双击本文件。
echo https://www.python.org/downloads/windows/
goto failed

:broken
echo 当前 .venv 环境不可用，请用 Codex 在此文件夹重新创建独立环境。
:failed
echo 启动失败，请查看上方提示或 docs/guide.md。
popd
pause
exit /b 1
