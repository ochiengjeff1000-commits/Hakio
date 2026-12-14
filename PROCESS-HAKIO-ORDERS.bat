@echo off
setlocal
title HAKIO Order Processor

set "HAKIO_ROOT=%~dp0"
set "BACKEND_DIR=%HAKIO_ROOT%backend"
set "PYTHON=%BACKEND_DIR%\venv\Scripts\python.exe"

if not exist "%PYTHON%" (
    echo ERROR: Backend virtual environment was not found at "%PYTHON%".
    pause
    exit /b 1
)

cd /d "%BACKEND_DIR%"
:process_orders_loop
echo [%date% %time%] Reconciling pending payments...
"%PYTHON%" manage.py process_orders
if errorlevel 1 echo [%date% %time%] Order processing failed. It will retry in 5 minutes.
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -Command "Start-Sleep -Seconds 300"
goto process_orders_loop
