@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
rem A downloaded update waits here. One block: cmd reads it whole, so this file can be replaced meanwhile
if exist ".actualizacion\lista.json" (
  ".venv\Scripts\python.exe" -I -X utf8 analytics\actualizar.py --aplicar
  del /q ".actualizacion\lista.json" >nul 2>&1
  "%~f0" %*
)
set SETUP=0
if not exist ".venv\windows-ready" set SETUP=1
fc /b "windows\requirements.txt" ".venv\ready-requirements.txt" >nul 2>&1 || set SETUP=1
fc /b "windows\install.ps1" ".venv\ready-install.ps1" >nul 2>&1 || set SETUP=1
if "%SETUP%"=="1" (
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "windows\install.ps1"
  if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" windows\launcher.py %*
if not errorlevel 1 exit /b 0
rem 75: close and open again to install an update
if errorlevel 75 if not errorlevel 76 (
  set PIZARRA_UPDATED=1
  "%~f0" %*
)
:failed
echo Pizarra could not start. Check the message above.
pause
exit /b 1
