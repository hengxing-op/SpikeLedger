@echo off
setlocal
cd /d "%~dp0"
set "PYTHONPATH=%~dp0src"
python -B -m spikeledger gui
if errorlevel 1 (
    echo Check the Python and dependency instructions in README.md.
    pause
)
endlocal
