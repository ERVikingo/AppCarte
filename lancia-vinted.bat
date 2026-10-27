@echo off
chcp 65001 >nul
title Lancia Vinted
echo ======================================================
echo   Pilota Vinted: una passata (una o due volte al giorno)
echo ======================================================
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0strumenti\vinted.ps1"
echo.
pause
