@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
echo Starting customer-service automation (API mode)...
python main.py --api
echo.
echo Done.
pause
