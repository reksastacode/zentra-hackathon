@echo off
:: ========================================================
:: ZENTRA - Mosquitto Setup (Admin Elevation)
:: ========================================================

net session >nul 2>&1
if %errorlevel% neq 0 (
    echo [!] Meminta izin Administrator (UAC)...
    powershell -NoProfile -Command "Start-Process '%~f0' -Verb RunAs"
    exit /b
)

title Mengatur Mosquitto Broker untuk Akses Jaringan Luar / ESP32
echo [*] Akses Administrator diperoleh.
echo.

set CONF="C:\Program Files (x86)\Mosquitto\mosquitto.conf"

if not exist %CONF% (
    echo [X] File mosquitto.conf tidak ditemukan di: %CONF%
    pause
    exit /b 1
)

:: Cek apakah sudah diset sebelumnya
findstr /C:"listener 1883 0.0.0.0" %CONF% >nul 2>&1
if %errorlevel% equ 0 (
    echo [v] Konfigurasi listener 1883 0.0.0.0 sudah ada di mosquitto.conf.
) else (
    echo [*] Menambahkan listener 1883 0.0.0.0 dan allow_anonymous true...
    echo. >> %CONF%
    echo # --- ZENTRA External Access --- >> %CONF%
    echo listener 1883 0.0.0.0 >> %CONF%
    echo allow_anonymous true >> %CONF%
    echo [v] Berhasil menambahkan konfigurasi ke mosquitto.conf.
)

echo [*] Membuka port 1883 di Windows Firewall...
netsh advfirewall firewall delete rule name="Mosquitto Broker 1883" >nul 2>&1
netsh advfirewall firewall add rule name="Mosquitto Broker 1883" dir=in action=allow protocol=TCP localport=1883 >nul 2>&1
echo [v] Firewall port 1883 terbuka.

echo [*] Me-restart service Mosquitto...
net stop mosquitto >nul 2>&1
timeout /t 2 /nobreak >nul
net start mosquitto
if %errorlevel% equ 0 (
    echo.
    echo ========================================================
    echo  SUKSES! Mosquitto siap menerima koneksi dari ESP32.
    echo ========================================================
) else (
    echo.
    echo [X] Gagal restart service mosquitto. Cek Services.msc.
)

echo.
echo Tekan sembarang tombol untuk menutup...
pause >nul
