@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
echo Starting customer-service automation...
python main.py
echo.
echo Done.
pause
