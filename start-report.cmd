@echo off
rem Q-Stat Revival: local preview of the static HTML reports.
rem Starts a local web server on 127.0.0.1 only and opens a report in the default browser.
rem Usage: start-report.cmd [port] [report]   report = coronavirus (default) | dtp | hs-duels | long-term | panoramas | voting2018 | waste | wasteRussia | almaty-air | index
rem Requires Python 3 (the project .venv is used when present). Stop the server with Ctrl+C.
setlocal
cd /d "%~dp0"
set PORT=8848
if not "%~1"=="" set PORT=%~1
set REPORT=coronavirus
if not "%~2"=="" set REPORT=%~2
set PY=.venv\Scripts\python.exe
if not exist "%PY%" set PY=py -3
if "%PY%"=="py -3" (where py >nul 2>nul || set PY=python)
set URL=http://127.0.0.1:%PORT%/reports/%REPORT%/index.html
if /i "%REPORT%"=="index" set URL=http://127.0.0.1:%PORT%/index.html
echo Q-Stat report: %URL%
echo Press Ctrl+C to stop the server.
start "" "%URL%"
%PY% -m http.server %PORT% --bind 127.0.0.1 --directory web
endlocal
