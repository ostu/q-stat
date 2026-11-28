@echo off
rem Q-Stat site: build the static website.
rem Usage: build-site.cmd [local|production|all]   (default: local)
rem   local      -> dist\local       full version for the owner (noindex, not for publication)
rem   production -> dist\production  deny-by-default public build (Stage 18: PRELIMINARY, not for upload)
rem Requires Python 3.12 (the project .venv is used when present). No extra packages.
setlocal
cd /d "%~dp0"
set PROFILE=local
if not "%~1"=="" set PROFILE=%~1
set PY=.venv\Scripts\python.exe
if not exist "%PY%" set PY=py -3
%PY% -m src.site.build --profile %PROFILE%
endlocal
