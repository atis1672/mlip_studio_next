@echo off
rem MLIP Active Learning Studio - tek tikla kurulum / onarim / guncelleme.
rem Bu dosyaya cift tiklayin. installer\install.ps1 betigini bu calistirma icin izin vererek baslatir.
title MLIP Active Learning Studio - Kurulum
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0installer\install.ps1"
echo.
echo Pencereyi kapatmak icin bir tusa basin.
pause >nul
