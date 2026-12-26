@echo off
rem Stops only this website: the programs that were started from this folder's launcher.
cd /d "%~dp0"
call "Start AutoApply.bat" --stop
pause
