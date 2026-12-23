@echo off
setlocal
cd /d "%~dp0"

set "PYTHONW=%~dp0venv\Scripts\pythonw.exe"
if not exist "%PYTHONW%" (
    echo Nao encontrei o Python do ambiente virtual em:
    echo %PYTHONW%
    echo.
    pause
    exit /b 1
)

start "Axel" "%PYTHONW%" "%~dp0scripts\axel_app_launcher.py"
endlocal
