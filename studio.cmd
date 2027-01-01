@echo off
setlocal
cd /d "%~dp0"
set "ROOT=%CD%"
if not defined STUDIO_ORIG_USERPROFILE if defined USERPROFILE set "STUDIO_ORIG_USERPROFILE=%USERPROFILE%"
if not defined STUDIO_ORIG_APPDATA if defined APPDATA set "STUDIO_ORIG_APPDATA=%APPDATA%"
if not defined STUDIO_ORIG_LOCALAPPDATA if defined LOCALAPPDATA set "STUDIO_ORIG_LOCALAPPDATA=%LOCALAPPDATA%"
if not defined STUDIO_ORIG_HOME if defined HOME set "STUDIO_ORIG_HOME=%HOME%"
if not defined STUDIO_ORIG_TEMP if defined TEMP set "STUDIO_ORIG_TEMP=%TEMP%"
if not defined STUDIO_ORIG_TMP if defined TMP set "STUDIO_ORIG_TMP=%TMP%"
set "TEMP=%ROOT%\.tools\temp"
set "TMP=%TEMP%"
set "UV_CACHE_DIR=%ROOT%\.tools\cache\uv"
set "UV_PYTHON_INSTALL_DIR=%ROOT%\.tools\python-managed"
set "UV_PYTHON_DOWNLOADS=never"
set "UV_LINK_MODE=copy"
set "UV_NO_CONFIG=1"
set "PYTHONNOUSERSITE=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHONUTF8=1"
set "HOME=%ROOT%\.tools\home"
set "USERPROFILE=%HOME%"
set "APPDATA=%HOME%\Roaming"
set "LOCALAPPDATA=%HOME%\Local"
set "XDG_CACHE_HOME=%ROOT%\.tools\cache"
set "PATH=%ROOT%\.venv\Scripts;%ROOT%\.tools;%PATH%"
for %%D in ("%TEMP%" "%APPDATA%" "%LOCALAPPDATA%" "%XDG_CACHE_HOME%") do if not exist %%D mkdir %%D
if /i "%~1"=="bootstrap" goto bootstrap
if /i "%~1"=="install" goto install
if /i "%~1"=="test" goto test
.venv\Scripts\python.exe %*
exit /b %errorlevel%

:bootstrap
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%ROOT%\bootstrap.ps1" || exit /b 1
if exist .tools\python\python.exe goto install
set "UV_PYTHON_DOWNLOADS=automatic"
.tools\uv.exe python install 3.12.16 --no-bin --no-registry || exit /b 1
set "UV_PYTHON_DOWNLOADS=never"

:install
set "RUNTIME=--managed-python --python 3.12.16"
if exist .tools\python\python.exe set "RUNTIME=--python .tools\python\python.exe"
.tools\uv.exe venv --clear %RUNTIME% .venv || exit /b 1
.tools\uv.exe pip install --python .venv\Scripts\python.exe -r requirements.txt
exit /b %errorlevel%

:test
set "PYTHONPATH=%ROOT%\src;%ROOT%\tests"
if "%~2"=="" (
  .venv\Scripts\python.exe -m unittest discover -s tests -v
) else (
  shift
  .venv\Scripts\python.exe -m unittest -v %1 %2 %3 %4 %5 %6 %7 %8 %9
)
exit /b %errorlevel%
