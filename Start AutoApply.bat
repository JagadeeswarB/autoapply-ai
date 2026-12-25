@echo off
rem Starts the website and its worker without a window, then opens the browser.
cd /d "%~dp0"
start "" "%USERPROFILE%\anaconda3\envs\Codes\pythonw.exe" launcher.py %*
