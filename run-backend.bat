@echo off
setlocal

set "ROOT_DIR=%~dp0"
set "BACKEND_DIR=%ROOT_DIR%backend"
set "VENV_DIR=%BACKEND_DIR%\.venv"
set "VENV_PYTHON=%VENV_DIR%\Scripts\python.exe"

pushd "%BACKEND_DIR%" || (
    echo [ERROR] Could not find backend directory: "%BACKEND_DIR%"
    exit /b 1
)

if not exist ".env" (
    if exist ".env.example" (
        copy ".env.example" ".env" >nul
        echo [WARN] Created backend\.env from .env.example.
        echo [WARN] Please set GEMINI_API_KEY and JWT_SECRET in backend\.env.
    ) else (
        echo [ERROR] Missing backend\.env file.
        popd
        exit /b 1
    )
)

if not exist "%VENV_PYTHON%" (
    echo [INFO] Creating Python virtual environment in backend\.venv...
    python -m venv "%VENV_DIR%"
    if errorlevel 1 (
        echo [ERROR] Failed to create virtual environment. Ensure Python 3.11+ is installed and on PATH.
        popd
        exit /b 1
    )
)

"%VENV_PYTHON%" -c "import uvicorn" >nul 2>&1
if errorlevel 1 (
    echo [INFO] Installing backend dependencies...
    "%VENV_PYTHON%" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] Failed to install backend dependencies.
        popd
        exit /b 1
    )
)

echo [INFO] Starting FastAPI backend on http://127.0.0.1:8000 (docs: http://127.0.0.1:8000/docs)...
"%VENV_PYTHON%" -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
set "EXIT_CODE=%ERRORLEVEL%"

popd
exit /b %EXIT_CODE%
