@echo off
rem MLIP Workbench - programi baslatir (Materials AI Workbench).
rem Hata ayiklamak icin / for debugging: MLIP_Studio_Next.bat console
cd /d "%~dp0"
set "MLIP_GUI=%LOCALAPPDATA%\MLIPStudioNext\envs\gui\Scripts"
if not exist "%MLIP_GUI%\python.exe" (
    echo MLIP Active Learning Studio henuz kurulmamis. Once Install.bat dosyasina cift tiklayin.
    pause
    exit /b 1
)
set "MLIP_DBG="
if /i "%~1"=="console" set "MLIP_DBG=1"
if /i "%~1"=="konsol" set "MLIP_DBG=1"
if defined MLIP_DBG (
    "%MLIP_GUI%\python.exe" "%~dp0launch_workbench.py"
    pause
    exit /b
)
start "" "%MLIP_GUI%\pythonw.exe" "%~dp0launch_workbench.py"
