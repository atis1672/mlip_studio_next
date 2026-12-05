@echo off
rem MLIP Studio Next - kaldirma (ortamlar ve kisayollar). Program klasoru silinmez.
title MLIP Studio Next - Kaldirma
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0installer\uninstall.ps1"
echo.
pause
