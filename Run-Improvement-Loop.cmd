@echo off
setlocal
cd /d "%~dp0"
call studio.cmd src/loop.py run %*
echo.
echo The roadmap is work\loop\roadmap.md. What happened is in work\loop\progress.md.
pause
