@echo off
title Investment Analyst – Backend
echo.
echo  =====================================================
echo   Investment Analyst Agent  –  FastAPI Backend
echo   http://localhost:8000
echo   http://localhost:8000/docs   (Swagger UI)
echo  =====================================================
echo.

:: Refresh PATH so Python is found
set "PATH=%PATH%;%LOCALAPPDATA%\Programs\Python\Python311;%LOCALAPPDATA%\Programs\Python\Python311\Scripts"

python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
pause
