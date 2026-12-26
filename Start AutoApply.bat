@echo off
rem Starts the website and its worker without a window, then opens the browser. The first run also installs everything.
cd /d "%~dp0"
set "PY=%USERPROFILE%\anaconda3\envs\Codes\python.exe"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
if exist "%PY%" goto run
where python >nul 2>nul && set "PY=python" && goto run
echo Install Python 3.10 or newer from https://www.python.org/downloads/ first, and tick "Add python.exe to PATH".
pause
exit /b 1
:run
"%PY%" start.py %*
if errorlevel 1 pause
