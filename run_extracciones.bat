@echo off
REM Wrapper para Windows Task Scheduler - corrida diaria Extracciones
REM Secuencia: preflight -> reset SAP -> main_extracciones.py
REM Pendiente: agregar paso de cancelacion de denegados cuando se code el script.

cd /d "C:\Users\GCBA\Desktop\claude\arbolado"

echo. >> scheduler_extracciones.log
echo ============================================================ >> scheduler_extracciones.log
echo [%date% %time%] Inicio corrida programada Extracciones >> scheduler_extracciones.log
echo ============================================================ >> scheduler_extracciones.log

REM --- Paso 1: pre-flight ---
echo. >> scheduler_extracciones.log
echo [%date% %time%] PASO 1/3 - preflight check >> scheduler_extracciones.log
"C:\Windows\py.exe" _preflight.py >> scheduler_extracciones.log 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [%date% %time%] ABORTADO - preflight fallo con codigo %ERRORLEVEL% >> scheduler_extracciones.log
    "C:\Windows\py.exe" _alertar.py --log scheduler_extracciones.log --flujo extracciones >> scheduler_extracciones.log 2>&1
    echo ============================================================ >> scheduler_extracciones.log
    exit /b %ERRORLEVEL%
)

REM --- Paso 2: reset SAP ---
echo. >> scheduler_extracciones.log
echo [%date% %time%] PASO 2/3 - reset SAP a menu principal >> scheduler_extracciones.log
"C:\Windows\py.exe" _reset_sap.py >> scheduler_extracciones.log 2>&1

REM --- Paso 3: main_extracciones.py ---
echo. >> scheduler_extracciones.log
echo [%date% %time%] PASO 3/3 - main_extracciones.py >> scheduler_extracciones.log
"C:\Windows\py.exe" main_extracciones.py >> scheduler_extracciones.log 2>&1
set MAIN_EXIT=%ERRORLEVEL%
echo [%date% %time%] main_extracciones.py exit=%MAIN_EXIT% >> scheduler_extracciones.log

echo. >> scheduler_extracciones.log
echo [%date% %time%] Fin corrida Extracciones (exit=%MAIN_EXIT%) >> scheduler_extracciones.log

REM --- Reset final ---
"C:\Windows\py.exe" _reset_sap.py >> scheduler_extracciones.log 2>&1

REM --- Alerta final ---
"C:\Windows\py.exe" _alertar.py --log scheduler_extracciones.log --flujo extracciones >> scheduler_extracciones.log 2>&1

echo ============================================================ >> scheduler_extracciones.log
