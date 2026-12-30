@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0.."

set "PYW_EXE="
if exist "%~dp0..\.venv\Scripts\pythonw.exe" set "PYW_EXE=%~dp0..\.venv\Scripts\pythonw.exe"
if not defined PYW_EXE if exist "%~dp0..\..\.venv\Scripts\pythonw.exe" set "PYW_EXE=%~dp0..\..\.venv\Scripts\pythonw.exe"
if not defined PYW_EXE (
    where pythonw >nul 2>&1
    if not errorlevel 1 set "PYW_EXE=pythonw"
)

if defined PYW_EXE (
    start "" "%PYW_EXE%" "SourceCode\desktop\glint_desktop.py" --autostart
    exit /b 0
)

set "PY_EXE="
if exist "%~dp0..\.venv\Scripts\python.exe" set "PY_EXE=%~dp0..\.venv\Scripts\python.exe"
if not defined PY_EXE if exist "%~dp0..\..\.venv\Scripts\python.exe" set "PY_EXE=%~dp0..\..\.venv\Scripts\python.exe"
if not defined PY_EXE (
    where python >nul 2>&1
    if not errorlevel 1 set "PY_EXE=python"
)

if defined PY_EXE (
    echo [提示] 未检测到 pythonw，已自动回退使用 "%PY_EXE%" 启动 Glint 桌面端...
    start "" "%PY_EXE%" "SourceCode\desktop\glint_desktop.py" --autostart
    exit /b 0
)

echo [错误] 未找到 pythonw 或 python，请先安装 Python 3.11+ 并执行 pip install -r SourceCode\requirements.txt。
pause
exit /b 1
