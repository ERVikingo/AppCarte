@echo off
chcp 65001 >nul
title Scansione Vinted
echo ======================================================
echo   Scansione Vinted: tutto il catalogo, carta per carta
echo ======================================================
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0strumenti\vinted.ps1" -PerCodice -Produzione
echo.
pause
