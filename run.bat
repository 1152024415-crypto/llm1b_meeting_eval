@echo off
setlocal
chcp 65001 >nul
set "PROJECT_ROOT=%~dp0"
set "PYTHON_EXE=%PROJECT_ROOT%runtime\python\python.exe"
if not exist "%PYTHON_EXE%" set "PYTHON_EXE=python"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
"%PYTHON_EXE%" "%~dp0scripts\run.py" %*
exit /b %ERRORLEVEL%
