@echo off
setlocal
title ZENTRA - Setup Dashboard Python

cd /d "%~dp0dashboard"

py --version >nul 2>&1
if errorlevel 1 (
    echo [X] Python launcher "py" tidak ditemukan.
    echo     Jalankan setup_prerequisites.bat, atau install dari https://www.python.org/downloads/
    echo     Centang "Add python.exe to PATH" saat instalasi.
    pause
    exit /b 1
)

echo [*] Memasang dependensi dashboard...
py -m pip install -r requirements.txt
if errorlevel 1 (
    echo [X] Instalasi dependensi gagal. Periksa koneksi internet dan pesan di atas.
    pause
    exit /b 1
)

echo.
echo [v] Dependensi selesai. Jalankan start_dashboard.bat.
pause
exit /b 0
