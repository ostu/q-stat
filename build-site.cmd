@echo off
rem Q-Stat site: build the public site (one public build, Stage 21b; QSTAT_SIMPLIFIED_BUILD_PLAN).
rem Usage: build-site.cmd [production|staging|all] [base-url]   (default: production)
rem   production -> dist\site      the site as it will be uploaded to q-stat.ru; also the local preview
rem   staging    -> dist\staging   the same content + noindex, robots Disallow, X-Robots-Tag, Basic Auth (test subdomain)
rem   base-url   e.g. https://new.q-stat.ru for a staging subdomain (canonical, Open Graph, redirect targets)
rem Input: public content only (site\, web\, the pinned CS2 package). Private data in data\ is never read.
rem Requires Python 3.12 (the project .venv is used when present). No extra packages.
setlocal
cd /d "%~dp0"
set PROFILE=production
if not "%~1"=="" set PROFILE=%~1
set PY=.venv\Scripts\python.exe
if not exist "%PY%" set PY=py -3
if "%~2"=="" (%PY% -m src.site.build --profile %PROFILE%) else (%PY% -m src.site.build --profile %PROFILE% --base-url %~2)
endlocal
