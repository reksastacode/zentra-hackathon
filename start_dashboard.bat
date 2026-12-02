@echo off
title ZENTRA Condition Monitoring Dashboard
echo ========================================================
echo   ZENTRA - CNC Spindle Health Monitoring System
echo   Starting FastAPI Backend + Mosquitto Link + Web UI
echo ========================================================
echo.

:: Ensure Mosquitto service is running
sc query mosquitto >nul 2>&1
if errorlevel 1 (
    echo [!] Service Mosquitto tidak ditemukan. Jalankan setup_mosquitto.bat.
) else (
    sc query mosquitto | find "RUNNING" >nul
    if errorlevel 1 (
        echo [!] Service Mosquitto belum berjalan. Menjalankan mosquitto...
        net start mosquitto
    )
)

:: Check Python and dashboard dependencies
py --version >nul 2>&1
if errorlevel 1 (
    echo [X] Python launcher "py" tidak ditemukan.
    echo     Jalankan setup_prerequisites.bat, atau install dari https://www.python.org/downloads/
    pause
    exit /b 1
)

py -c "import fastapi, uvicorn, paho.mqtt" >nul 2>&1
if errorlevel 1 (
    echo [!] Dependensi dashboard belum terpasang.
    echo     Jalankan setup_dashboard.bat terlebih dahulu.
    pause
    exit /b 1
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
