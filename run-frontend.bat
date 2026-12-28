@echo off
setlocal

set "ROOT_DIR=%~dp0"
set "FRONTEND_DIR=%ROOT_DIR%frontend"

pushd "%FRONTEND_DIR%" || (
    echo [ERROR] Could not find frontend directory: "%FRONTEND_DIR%"
    exit /b 1
)

if not exist ".env.local" (
    if exist ".env.example" (
        copy ".env.example" ".env.local" >nul
        echo [INFO] Created frontend\.env.local from .env.example.
    )
)

if not exist "node_modules" (
    echo [INFO] Installing frontend dependencies...
    call npm install
    if errorlevel 1 (
        echo [ERROR] Failed to install frontend dependencies. Ensure Node.js 20+ and npm are installed.
        popd
        exit /b 1
    )
)

echo [INFO] Starting Next.js frontend on http://localhost:3000...
call npm run dev
set "EXIT_CODE=%ERRORLEVEL%"

popd
exit /b %EXIT_CODE%
