@echo off
rem Builds txt2md.exe (window) and txt2md-cli.exe (console) with PyInstaller.
rem Usage:  packaging\build_windows.bat            folder builds (recommended, fast start-up)
rem         packaging\build_windows.bat onefile    one self-extracting exe per program (slower start-up)
setlocal
cd /d "%~dp0\.."
rem choose the Python launcher that exists on this PC (python on PATH, otherwise the py launcher)
where python >nul 2>nul && (set "PY=python") || (set "PY=py")
if /i "%~1"=="onefile" (set "TXT2MD_ONEFILE=1") else (set "TXT2MD_ONEFILE=0")
echo [1/3] Installing build requirements...
%PY% -m pip install --disable-pip-version-check -r requirements-dev.txt || goto :fail
echo [2/3] Building the window app...
set "TXT2MD_TARGET=gui"
%PY% -m PyInstaller --noconfirm --clean --workpath build\gui --distpath dist packaging\txt2md.spec || goto :fail
echo [3/3] Building the console tool...
set "TXT2MD_TARGET=cli"
%PY% -m PyInstaller --noconfirm --clean --workpath build\cli --distpath dist packaging\txt2md.spec || goto :fail
echo.
echo Done.
echo   Window app : dist\txt2md\txt2md.exe          (or dist\txt2md.exe with onefile)
echo   Console    : dist\txt2md-cli\txt2md-cli.exe  (or dist\txt2md-cli.exe with onefile)
exit /b 0
:fail
echo.
echo Build failed. Scroll up for the first error message.
exit /b 1
