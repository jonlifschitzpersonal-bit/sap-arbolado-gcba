@echo off
REM ============================================================================
REM FLUJO ARBOLADO EEVV - NO mezclar con puntuales / plantaciones / cancelados.
REM Wrapper para Windows Task Scheduler - corrida diaria Lun-Vie 14:30 ART.
REM Secuencia: preflight -> reset SAP -> main_eevv.py --continue-on-error -> alerta.
REM Loguea a scheduler_eevv.log. Si preflight falla, aborta sin tocar SAP.
REM ============================================================================

cd /d "C:\Users\GCBA\Desktop\claude\arbolado"

echo. >> scheduler_eevv.log
echo ============================================================ >> scheduler_eevv.log
echo [%date% %time%] Inicio corrida programada EEVV >> scheduler_eevv.log
echo ============================================================ >> scheduler_eevv.log

REM --- Paso 1: pre-flight check (VPN + SAP + Drive) ---
echo. >> scheduler_eevv.log
echo [%date% %time%] PASO 1/3 - preflight check >> scheduler_eevv.log
"C:\Windows\py.exe" _preflight.py >> scheduler_eevv.log 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [%date% %time%] ABORTADO - preflight fallo con codigo %ERRORLEVEL% >> scheduler_eevv.log
    echo [%date% %time%] SAP no esta listo. Verificar VPN, SAP GUI y login. >> scheduler_eevv.log
    "C:\Windows\py.exe" _alertar.py --log scheduler_eevv.log --flujo eevv >> scheduler_eevv.log 2>&1
    echo ============================================================ >> scheduler_eevv.log
    exit /b %ERRORLEVEL%
)

REM --- Paso 2: reset SAP a menu principal ---
echo. >> scheduler_eevv.log
echo [%date% %time%] PASO 2/3 - reset SAP a menu principal >> scheduler_eevv.log
"C:\Windows\py.exe" _reset_sap.py >> scheduler_eevv.log 2>&1

REM --- Paso 3: main_eevv.py (procesa todas las filas pendientes) ---
REM --continue-on-error: si una fila falla, sigue con las siguientes
REM (vs el modo seguro por defecto que para al primer error).
echo. >> scheduler_eevv.log
echo [%date% %time%] PASO 3/3 - main_eevv.py --continue-on-error >> scheduler_eevv.log
"C:\Windows\py.exe" main_eevv.py --continue-on-error >> scheduler_eevv.log 2>&1
set MAIN_EXIT=%ERRORLEVEL%
echo [%date% %time%] main_eevv.py exit=%MAIN_EXIT% >> scheduler_eevv.log

echo. >> scheduler_eevv.log
echo [%date% %time%] Fin corrida programada EEVV (exit=%MAIN_EXIT%) >> scheduler_eevv.log

REM --- Alerta final: deja archivo en Escritorio + popup si hubo errores ---
"C:\Windows\py.exe" _alertar.py --log scheduler_eevv.log --flujo eevv >> scheduler_eevv.log 2>&1

echo ============================================================ >> scheduler_eevv.log
