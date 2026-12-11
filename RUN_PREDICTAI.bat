@echo off
cd /d "%~dp0"
if not exist .venv (
  echo Creating Python virtual environment...
  py -3 -m venv .venv
  if errorlevel 1 goto error
)
echo Installing or checking dependencies...
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto error
echo Starting PredictAI...
start "PredictAI Browser" http://127.0.0.1:8000
.venv\Scripts\python.exe -m uvicorn predictai.main:app --host 127.0.0.1 --port 8000
pause
exit /b 0
:error
echo.
echo Setup failed. Check Python installation and internet connection.
pause
exit /b 1
