@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo iMirror Studio's Python environment was not found.
    echo Run the setup command in README.md first.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" "run.py"
if errorlevel 1 (
    echo iMirror Studio exited with an error.
    pause
)
