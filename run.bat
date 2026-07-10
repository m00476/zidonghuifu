@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
if not exist "%~dp0.venv\Scripts\python.exe" (
    echo [错误] 未找到项目运行环境。
    echo 请先双击运行“一键部署.bat”完成安装。
    pause
    exit /b 1
)
echo 正在启动客服自动回复工具...
"%~dp0.venv\Scripts\python.exe" main.py
echo.
echo 运行结束。
pause
