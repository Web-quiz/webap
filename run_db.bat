@echo off
echo ==========================================
echo       STARTING QUIZ WEB APPLICATION      
echo ==========================================
echo.

:: Automatically opens your default web browser to the app
start http://127.0.0.1:5000/

:: Launches your web application
python app.py

echo.
echo Application stopped.
pause