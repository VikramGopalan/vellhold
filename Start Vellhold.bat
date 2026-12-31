@echo off
title Vellhold
cd /d "%~dp0"
if not exist "app\server.py" goto packed
set "PY="
set "PYTHON_MANAGER_AUTOMATIC_INSTALL=false"
call :find
if defined PY goto run
rem the installer of python.org brings a manager first, which then fetches Python itself
where pymanager >nul 2>nul
if errorlevel 1 goto nopython
echo Python is being fetched. This is needed only once and takes some minutes.
pymanager install default
call :find
if not defined PY goto nopython
:run
echo Vellhold opens in your browser. It runs only on this computer.
echo Leave this window open. Close it to end Vellhold.
rem one block: an update may replace this file while it runs
(
%PY% -X utf8 app\server.py
if errorlevel 1 pause
exit /b
)

:find
call :try py -3
call :try py
call :try python
call :try python3
exit /b 0

:try
if defined PY exit /b 0
%* -c "import sys; sys.exit(0 if sys.version_info[:2] in [(3, n) for n in range(9, 40)] else 1)" >nul 2>nul
if not errorlevel 1 set "PY=%*"
exit /b 0

:packed
echo Please unpack the file first: right-click the ZIP file, choose "Extract All",
echo then open the new folder and double-click "Start Vellhold.bat" there.
pause
exit /b 1

:nopython
echo Vellhold needs Python 3.9 or newer. It is free.
echo.
echo 1. The page python.org opens now. Download Python for Windows and install it.
echo    If it asks to add Python to PATH, say yes.
echo 2. Double-click "Start Vellhold.bat" again.
echo.
pause
start "" "https://www.python.org/downloads/windows/"
exit /b 1
