@echo off
chcp 65001 >nul
title Scansione Vinted
echo ======================================================
echo   Scansione Vinted carta per carta (un giro alla volta)
echo ======================================================
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0strumenti\vinted.ps1" -PerCodice
echo.
pause
