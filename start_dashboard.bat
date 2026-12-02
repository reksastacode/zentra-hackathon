@echo off
title ZENTRA Condition Monitoring Dashboard
echo ========================================================
echo   ZENTRA - CNC Spindle Health Monitoring System
echo   Starting FastAPI Backend + Mosquitto Link + Web UI
echo ========================================================
echo.

:: Ensure Mosquitto service is running
sc query mosquitto | find "RUNNING" >nul
if errorlevel 1 (
    echo [!] Service mosquitto belum berjalan. Menjalankan mosquitto...
    net start mosquitto
)

:: Find active local IP (for ESP32 connection reference)
echo [i] Alamat IP Laptop untuk config.h ESP32:
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /c:"IPv4 Address" /c:"Alamat IPv4"') do (
    echo     %%a
)
echo.

cd /d "%~dp0dashboard"
echo [*] Membuka dashboard di browser: http://127.0.0.1:8000 ...
start "" http://127.0.0.1:8000

echo [*] Menjalankan server backend...
py -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
pause
