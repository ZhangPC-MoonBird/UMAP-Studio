@echo off
setlocal
cd /d "%~dp0"
if not defined UMAPSTUDIO_PYTHON if exist "%~dp0.venv\Scripts\python.exe" set "UMAPSTUDIO_PYTHON=%~dp0.venv\Scripts\python.exe"
if not defined UMAPSTUDIO_PYTHON set "UMAPSTUDIO_PYTHON=python"
"%UMAPSTUDIO_PYTHON%" -B -X utf8 app.py %*
if errorlevel 1 (
   echo Startup failed. See README.md for setup instructions.
   pause
   exit /b 1
)
endlocal
