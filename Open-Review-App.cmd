@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo First launch: setting up local runtime via studio.cmd bootstrap...
    call studio.cmd bootstrap
    if errorlevel 1 (
        echo Setup failed. Review the output above.
        pause
        exit /b 1
    )
)
call studio.cmd src/review_app.py %*
if errorlevel 1 (
    echo.
    echo Review app exited with an error.
    pause
    exit /b 1
)
exit /b 0
