@echo off
setlocal
title ZENTRA - Install Prerequisites

powershell -NoProfile -Command "if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { exit 1 }"
if errorlevel 1 (
    echo [!] Meminta izin Administrator...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

if not exist "%~dp0setup_prerequisites.ps1" (
    echo [X] setup_prerequisites.ps1 tidak ditemukan.
    pause
    exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_prerequisites.ps1"
set "CODE=%errorlevel%"
echo.
if not "%CODE%"=="0" (
    echo [X] Instalasi gagal. Baca pesan di atas.
) else (
    echo [v] Instalasi selesai.
)
pause
exit /b %CODE%
