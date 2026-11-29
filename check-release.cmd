@echo off
rem Q-Stat site: release check of the exact folder that will be uploaded (Stage 21d).
rem Usage: check-release.cmd [production|staging]   (default: production = dist\site; nothing is rebuilt)
rem 1) MANIFEST.json of the build matches every file; 2) static checks of check-site; 3) a real browser (Chromium)
rem opens every interactive report at desktop and phone width: local ECharts fetched and executed, charts drawn,
rem no JavaScript errors, no request to other hosts, no other ECharts file. Exit code 1 on any failure.
rem Run after build-site.cmd / check-site.cmd and right before uploading. Requires the project .venv (Playwright).
setlocal
cd /d "%~dp0"
set PROFILE=production
if not "%~1"=="" set PROFILE=%~1
set PY=.venv\Scripts\python.exe
if not exist "%PY%" (echo The project .venv with Playwright is required. & exit /b 1)
%PY% -m src.site.release_check --profile %PROFILE%
endlocal
