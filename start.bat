@echo off
chcp 65001 >nul
cd /d "%~dp0"

netstat -ano | findstr /c:":8000 " | findstr "LISTENING" >nul
if not errorlevel 1 (
    echo [Tuluo] Already running. Opening browser...
    start "" http://127.0.0.1:8000/
    exit /b 0
)

set DB_ENGINE=sqlite
set PYTHONUTF8=1
echo [Tuluo] Starting server...
start "Tuluo Server" /min "%~dp0.venv\Scripts\python.exe" manage.py runserver 127.0.0.1:8000 --noreload
ping -n 4 127.0.0.1 >nul
start "" http://127.0.0.1:8000/
exit /b 0
