@echo off
REM ChatUI launcher - installs dependencies on first run, builds the frontend,
REM then starts the backend (which serves the built UI) and opens the browser.
setlocal
cd /d "%~dp0"

where python >nul 2>nul || (echo Python is required. & pause & exit /b 1)
where npm >nul 2>nul || (echo Node.js/npm is required. & pause & exit /b 1)

echo [1/3] Installing backend dependencies...
pushd backend
python -m pip install -q -r requirements.txt
if not exist knowledge\README.md python scripts\seed_samples.py

echo [2/3] Building frontend...
pushd ..\frontend
if not exist node_modules call npm install
call npm run build
popd

echo [3/3] Starting ChatUI on http://localhost:8000 ...
start "" http://localhost:8000
python -m uvicorn app.main:app --port 8000
popd
