@echo off
cd /d "%~dp0"
py -3.13 --version >nul 2>&1
if errorlevel 1 (
  echo Install Python 3.13 from python.org, then run this launcher again.
  pause
  exit /b 1
)
if exist .venv\Scripts\python.exe (
  .venv\Scripts\python.exe -c "import fastapi, uvicorn" >nul 2>&1
  if not errorlevel 1 goto serve
)
py -3.13 scholytics.py setup --runtime-only
if errorlevel 1 exit /b 1
:serve
echo Scholytics: open http://127.0.0.1:8000/ in your browser.
py -3.13 scholytics.py run
