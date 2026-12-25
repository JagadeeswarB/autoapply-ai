@echo off
rem Adds or removes a shortcut in your Startup folder. Run it again to turn it off.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$f = Join-Path ([Environment]::GetFolderPath('Startup')) 'AutoApply AI.lnk'; if (Test-Path $f) { Remove-Item $f; 'AutoApply no longer starts with Windows.' } else { $s = (New-Object -ComObject WScript.Shell).CreateShortcut($f); $s.TargetPath = Join-Path $env:USERPROFILE 'anaconda3\envs\Codes\pythonw.exe'; $s.Arguments = 'launcher.py --no-browser'; $s.WorkingDirectory = (Get-Location).Path; $s.Save(); 'AutoApply now starts with Windows.' }"
if not "%1"=="--quiet" pause
