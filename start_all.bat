@echo off
title Investment Analyst – Full Stack
echo.
echo  =====================================================
echo   Starting both Backend and Frontend...
echo  =====================================================
echo.

set "PATH=%PATH%;%LOCALAPPDATA%\Programs\Python\Python311;%LOCALAPPDATA%\Programs\Python\Python311\Scripts;C:\Program Files\nodejs"

:: Start backend in a new window
start "Backend – http://localhost:8000" cmd /k "python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload"

:: Give backend 3 seconds to boot
timeout /t 3 /nobreak >nul

:: Start frontend in a new window
start "Frontend – http://localhost:3000" cmd /k "cd frontend && npm run dev"

:: Open browser
timeout /t 5 /nobreak >nul
start http://localhost:3000

echo.
echo  Both servers are running.
echo  Backend:  http://localhost:8000
echo  Swagger:  http://localhost:8000/docs
echo  Frontend: http://localhost:3000
echo.
pause
