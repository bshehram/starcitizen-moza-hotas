@echo off
rem Sets up the parts of this repo that you choose. Plain script: open it in Notepad to read it.
title Star Citizen on a MOZA rig: setup
if not exist "%~dp0tools\scinstall\bootstrap.ps1" echo You opened this inside the ZIP. Right-click the ZIP, choose Extract All, then double-click Install.cmd in the new folder.& pause & exit /b 2
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\scinstall\bootstrap.ps1" %* && ((goto) 2>nul & cmd /c exit 0)
if not "%errorlevel%"=="0" pause & exit /b %errorlevel%
