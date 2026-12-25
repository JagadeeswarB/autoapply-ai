@echo off
rem Stops only this website: the programs that were started from this folder's launcher.
cd /d "%~dp0"
"%USERPROFILE%\anaconda3\envs\Codes\python.exe" launcher.py --stop
pause
