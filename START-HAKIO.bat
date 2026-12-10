@echo off
title Start HAKIO

set "HAKIO_ROOT=C:\Users\ochie\Downloads\Hakio"

if not exist "%HAKIO_ROOT%\backend\manage.py" (
    echo ERROR: HAKIO backend folder was not found:
    echo %HAKIO_ROOT%\backend
    pause
    exit /b 1
)

if not exist "%HAKIO_ROOT%\frontend\package.json" (
    echo ERROR: HAKIO frontend folder was not found:
    echo %HAKIO_ROOT%\frontend
    pause
    exit /b 1
)

echo Starting HAKIO backend and frontend...

start "HAKIO Backend" cmd /k "cd /d "%HAKIO_ROOT%\backend" && call venv\Scripts\activate.bat && python manage.py runserver"

start "HAKIO Frontend" cmd /k "cd /d "%HAKIO_ROOT%\frontend" && npm run dev"

echo.
echo HAKIO startup commands have been opened in two windows.
echo Wait for both servers to finish starting, then visit:
echo http://localhost:5173
echo.
pause
