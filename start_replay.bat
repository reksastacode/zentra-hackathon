@echo off
title ZENTRA Telemetry Replay (Synthetic Generator)
echo ========================================================
echo   ZENTRA - Synthetic Telemetry Replay Generator
echo   Mengirim data getaran, skor PCA, dan suhu ke Mosquitto
echo ========================================================
echo.

cd /d "%~dp0dashboard\tools"
py replay.py --fleet
pause
