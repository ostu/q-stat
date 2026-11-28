@echo off
rem Q-Stat site: local preview on 127.0.0.1 (emulates the .htaccess redirects, 410 and the 404 page).
rem Usage: start-site.cmd [port] [local|production]   (default: 8848 local)
rem Builds the profile first if it has not been built yet. Stop the server with Ctrl+C.
rem Note: start-report.cmd also uses port 8848 by default — run one of them at a time or pass another port.
setlocal
cd /d "%~dp0"
set PORT=8848
if not "%~1"=="" set PORT=%~1
set PROFILE=local
if not "%~2"=="" set PROFILE=%~2
set PY=.venv\Scripts\python.exe
if not exist "%PY%" set PY=py -3
if not exist "dist\%PROFILE%\index.html" %PY% -m src.site.build --profile %PROFILE%
echo Q-Stat site (%PROFILE%): http://127.0.0.1:%PORT%/
start "" "http://127.0.0.1:%PORT%/"
%PY% -m src.site.serve --port %PORT% --profile %PROFILE%
endlocal
