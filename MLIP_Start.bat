@echo off
rem MLIP Start - baslangic ekrani: Workbench ve Active Learning icin tek kapi.
rem Hata ayiklamak icin / for debugging: MLIP_Start.bat console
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
    "%MLIP_GUI%\python.exe" "%~dp0launch_workbench.py" --start
    pause
    exit /b
)
start "" "%MLIP_GUI%\pythonw.exe" "%~dp0launch_workbench.py" --start
