@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0..\SourceCode"

set "PY_EXE="
if exist "%~dp0..\.venv\Scripts\python.exe" set "PY_EXE=%~dp0..\.venv\Scripts\python.exe"
if not defined PY_EXE if exist "%~dp0..\..\.venv\Scripts\python.exe" set "PY_EXE=%~dp0..\..\.venv\Scripts\python.exe"
if not defined PY_EXE (
    where python >nul 2>&1
    if not errorlevel 1 set "PY_EXE=python"
)

if not defined PY_EXE (
    echo [错误] 未找到可用的 Python 环境，请先安装 Python 3.11+ 或按 README.md 创建 .venv 虚拟环境。
    pause
    exit /b 1
)

echo 正在使用 "%PY_EXE%" 启动 Glint 本地服务 (http://127.0.0.1:8000) ...
start "" "http://127.0.0.1:8000"
"%PY_EXE%" backend\launch.py --host 127.0.0.1 --port 8000
pause
