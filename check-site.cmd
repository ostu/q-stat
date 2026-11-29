@echo off
rem Q-Stat site: check a build (secrets, forbidden files, links, SEO tags, URL map coverage, budgets).
rem Usage: check-site.cmd [production|staging|all] [base-url]   (default: production = dist\site)
rem Rebuilds the profile, runs the checks, writes dist\_build\<profile>\check.json; exit code 1 on errors.
setlocal
cd /d "%~dp0"
set PROFILE=production
if not "%~1"=="" set PROFILE=%~1
set PY=.venv\Scripts\python.exe
if not exist "%PY%" set PY=py -3
if "%~2"=="" (%PY% -m src.site.check --profile %PROFILE% --build) else (%PY% -m src.site.check --profile %PROFILE% --build --base-url %~2)
endlocal
