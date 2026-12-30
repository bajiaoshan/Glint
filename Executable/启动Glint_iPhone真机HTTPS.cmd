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

echo 正在使用 "%PY_EXE%" 启动 Glint iPhone 真机局域网 HTTPS 服务 (端口 8443) ...
echo 请在同一 Wi-Fi 下的 iPhone Safari 访问终端显示的 https://局域网IP:8443
"%PY_EXE%" backend\launch.py --https --port 8443
pause
