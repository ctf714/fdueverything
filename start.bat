@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Starting FDU Everything v2.1 (Static Board :8080 + Local Admin :8081)...
python start.py
pause
