@echo off
title Investment Analyst – Frontend
echo.
echo  =====================================================
echo   Investment Analyst Agent  –  React Frontend
echo   http://localhost:3000
echo  =====================================================
echo.

:: Refresh PATH so npm is found
set "PATH=%PATH%;C:\Program Files\nodejs"

cd frontend
npm run dev
pause
