@echo off
rem Q-Stat site: build the static website.
rem Usage: build-site.cmd [local|production|staging|all] [base-url]   (default: local)
rem   local      -> dist\local       full version for the owner (noindex, not for publication)
rem   production -> dist\production  deny-by-default public build (PRELIMINARY, not for upload)
rem   staging    -> dist\staging     production content + noindex, robots Disallow, X-Robots-Tag (test subdomain)
rem   base-url   e.g. https://new.q-stat.ru for a staging subdomain (canonical, Open Graph, redirect targets)
rem Requires Python 3.12 (the project .venv is used when present). No extra packages.
setlocal
cd /d "%~dp0"
set PROFILE=local
if not "%~1"=="" set PROFILE=%~1
set PY=.venv\Scripts\python.exe
if not exist "%PY%" set PY=py -3
if "%~2"=="" (%PY% -m src.site.build --profile %PROFILE%) else (%PY% -m src.site.build --profile %PROFILE% --base-url %~2)
endlocal
