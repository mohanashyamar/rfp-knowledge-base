@echo off
:: Bootstrap script — only needed the very first time.
:: After this runs, use: python app.py <command>

python --version >nul 2>&1
if errorlevel 1 (
    echo Python not found. Install from https://python.org then re-run.
    pause & exit /b 1
)

:: Install just enough to run app.py setup
python -m pip install typer rich -q

:: Hand off to the proper CLI
python app.py setup
pause
