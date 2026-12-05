@echo off
chcp 65001 >nul
cd /d "%~dp0"

for /f "tokens=5" %%a in ('netstat -ano ^| findstr /c:":8000 " ^| findstr "LISTENING"') do taskkill /PID %%a /F >nul 2>&1
ping -n 2 127.0.0.1 >nul

netstat -ano | findstr /c:":8000 " | findstr "LISTENING" >nul
if errorlevel 1 (
    echo [Tuluo] Server stopped.
) else (
    echo [Tuluo] Still running. Close the "Tuluo Server" window manually.
)
pause
