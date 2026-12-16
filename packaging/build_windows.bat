@echo off
rem Builds the Windows installer:  packaging\build_windows.bat
rem Needs: Python 3.12 (with Tk), Inno Setup 6 (iscc.exe on PATH or in the default folder).
setlocal
cd /d "%~dp0\.."
python -m pip install --upgrade pip pyinstaller certifi -r installer\requirements\gui.txt || exit /b 1
for /f %%v in ('python -c "from core.version import __version__; print(__version__)"') do set VER=%%v
echo Building MLIP Active Learning Studio %VER% ...
python -m PyInstaller --noconfirm --clean packaging\mlip_studio.spec || exit /b 1
set ISCC=iscc
where iscc >nul 2>nul || set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
"%ISCC%" /DMyAppVersion=%VER% packaging\windows\MLIPStudioNext.iss || exit /b 1
echo.
echo Done: dist_installer\MLIP_Studio_Next_Setup_%VER%.exe
certutil -hashfile "dist_installer\MLIP_Studio_Next_Setup_%VER%.exe" SHA256
