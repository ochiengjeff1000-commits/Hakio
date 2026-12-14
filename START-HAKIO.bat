@echo off
setlocal
title Start HAKIO

set "HAKIO_ROOT=%~dp0"
set "BACKEND_DIR=%HAKIO_ROOT%backend"
set "FRONTEND_DIR=%HAKIO_ROOT%frontend"
set "PYTHON=%BACKEND_DIR%\venv\Scripts\python.exe"

if not exist "%BACKEND_DIR%\manage.py" (
    echo ERROR: HAKIO backend was not found at "%BACKEND_DIR%".
    pause
    exit /b 1
)
if not exist "%PYTHON%" (
    echo ERROR: Backend virtual environment was not found at "%PYTHON%".
    echo Create it with: python -m venv "%BACKEND_DIR%\venv"
    echo Then install dependencies with: "%PYTHON%" -m pip install -r "%BACKEND_DIR%\requirements.txt"
    pause
    exit /b 1
)
if not exist "%FRONTEND_DIR%\package.json" (
    echo ERROR: HAKIO frontend was not found at "%FRONTEND_DIR%".
    pause
    exit /b 1
)

echo Applying database migrations...
pushd "%BACKEND_DIR%"
"%PYTHON%" manage.py migrate --noinput
if errorlevel 1 (
    echo ERROR: Database migrations failed. Check backend\.env and PostgreSQL, then try again.
    popd
    pause
    exit /b 1
)
popd

if not exist "%FRONTEND_DIR%\node_modules" (
    echo Installing frontend dependencies...
    pushd "%FRONTEND_DIR%"
    call npm.cmd ci --no-audit --no-fund
    if errorlevel 1 (
        echo ERROR: Frontend dependency installation failed.
        popd
        pause
        exit /b 1
    )
    popd
)

echo Starting HAKIO backend, frontend, and order payment reconciliation...
start "HAKIO Backend" /D "%BACKEND_DIR%" "%PYTHON%" manage.py runserver 0.0.0.0:8000
start "HAKIO Frontend" /D "%FRONTEND_DIR%" cmd /k npm.cmd run dev -- --host 0.0.0.0
start "HAKIO Order Processor" "%HAKIO_ROOT%PROCESS-HAKIO-ORDERS.bat"

echo.
echo HAKIO is starting. Open http://localhost:5173 when both app servers are ready.
echo The order processor reconciles pending provider payments every 5 minutes.
echo Close the three HAKIO windows to stop the local services.
echo.
pause
