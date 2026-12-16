@echo off
rem MLIP Active Learning Studio - kaldirma (ortamlar ve kisayollar). Program klasoru silinmez.
title MLIP Active Learning Studio - Kaldirma
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0installer\uninstall.ps1"
echo.
pause
