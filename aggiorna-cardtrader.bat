@echo off
chcp 65001 >nul
title Aggiorna CardTrader
echo ======================================================
echo   Aggiorno catalogo e prezzi delle carte da CardTrader
echo ======================================================
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0strumenti\cardtrader.ps1"
echo.
pause
