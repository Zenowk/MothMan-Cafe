@echo off
setlocal EnableExtensions
set "ROBLOX_LOCAL=%STUDIO_ORIG_LOCALAPPDATA%"
if not defined ROBLOX_LOCAL set "ROBLOX_LOCAL=%LOCALAPPDATA%"

if exist "%ROBLOX_LOCAL%\Roblox\mcp.bat" (
    call "%ROBLOX_LOCAL%\Roblox\mcp.bat" %*
    exit /b %ERRORLEVEL%
)

set "MCP_EXE="
for /f "delims=" %%D in ('dir /b /ad /o-d "%ROBLOX_LOCAL%\Roblox\Versions\version-*" 2^>nul') do (
    if not defined MCP_EXE if exist "%ROBLOX_LOCAL%\Roblox\Versions\%%D\StudioMCP.exe" (
        set "MCP_EXE=%ROBLOX_LOCAL%\Roblox\Versions\%%D\StudioMCP.exe"
    )
)

if defined MCP_EXE (
    "%MCP_EXE%" %*
    exit /b %ERRORLEVEL%
)

echo Roblox Studio StudioMCP.exe was not found under "%ROBLOX_LOCAL%\Roblox\Versions". 1>&2
exit /b 1
