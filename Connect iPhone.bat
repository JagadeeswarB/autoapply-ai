@echo off
cd /d "%~dp0"
set "PY=%USERPROFILE%\anaconda3\envs\Codes\python.exe"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
"%PY%" -m services.iphone
pause
