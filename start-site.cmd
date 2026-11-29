@echo off
rem Q-Stat site: local preview of the public build dist\site on 127.0.0.1 (emulates the .htaccess redirects,
rem 410 and the 404 page). What you see is exactly what will be uploaded (one public build, Stage 21b).
rem Usage: start-site.cmd [port] [production|staging]   (default: 8848 production)
rem Builds the site first if it has not been built yet. Stop the server with Ctrl+C.
rem Note: start-report.cmd also uses port 8848 by default — run one of them at a time or pass another port.
setlocal
cd /d "%~dp0"
set PORT=8848
if not "%~1"=="" set PORT=%~1
set PROFILE=production
if not "%~2"=="" set PROFILE=%~2
set OUT=site
if /i "%PROFILE%"=="staging" set OUT=staging
set PY=.venv\Scripts\python.exe
if not exist "%PY%" set PY=py -3
if not exist "dist\%OUT%\index.html" %PY% -m src.site.build --profile %PROFILE%
echo Q-Stat site (%PROFILE%, dist\%OUT%): http://127.0.0.1:%PORT%/
start "" "http://127.0.0.1:%PORT%/"
%PY% -m src.site.serve --port %PORT% --profile %PROFILE%
endlocal
