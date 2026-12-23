@echo off
REM ============================================================================
REM FLUJO CARGA DE ORDENES DE PODA LINEAL - NO mezclar con la aceptacion
REM (run_poda_lineal.bat). Wrapper para Windows Task Scheduler (L-V 11:00).
REM Secuencia: control de horario -> turno de SAP -> verificar Sheet ->
REM preflight -> reset SAP -> main_carga_poda_lineal.py -> alerta. Cada paso
REM loguea a scheduler_carga_poda_lineal.log.
REM
REM Alexis (videollamada 22/12/2026): la orden de la cuadra ANTES de podar, en
REM OPER. Mientras DISPARADOR sea None corre y no carga nada.
REM Para correrlo a mano: set GCBA_CORRIDA_MANUAL=1
REM ============================================================================

cd /d "C:\Users\GCBA\Desktop\claude\arbolado"

echo. >> scheduler_carga_poda_lineal.log
echo ============================================================ >> scheduler_carga_poda_lineal.log
echo [%date% %time%] Inicio corrida programada CARGA PODA LINEAL >> scheduler_carga_poda_lineal.log
echo ============================================================ >> scheduler_carga_poda_lineal.log

REM --- Control de horario: descartar corridas atrasadas (22/09/2026) ---
REM Centinela 97: si otra instancia tiene tomado el log, cmd SALTEA el comando
REM redirigido y ERRORLEVEL queda en 97 -> se aborta en vez de seguir (09/12/2026).
cmd /c exit /b 97
"C:\Windows\py.exe" "..\_alertas\control_horario.py" "Carga de poda lineal" >> scheduler_carga_poda_lineal.log 2>&1
if %ERRORLEVEL% EQU 3 (
    echo [%date% %time%] ABORTADO - CORRIDA ATRASADA, no se ejecuta >> scheduler_carga_poda_lineal.log
    echo ============================================================ >> scheduler_carga_poda_lineal.log
    exit /b 0
)

REM --- Turno de SAP: una corrida de carga a la vez (04/12/2026) ---
if %ERRORLEVEL% EQU 97 (
    echo [%date% %time%] ABORTADO - LOG OCUPADO por otra instancia de este flujo - dos disparos juntos - no se ejecuta >> scheduler_carga_poda_lineal.log
    exit /b 97
)
cmd /c exit /b 97
"C:\Windows\py.exe" "..\_alertas\turno_sap.py" "Carga de poda lineal" >> scheduler_carga_poda_lineal.log 2>&1
if %ERRORLEVEL% EQU 6 (
    echo [%date% %time%] ABORTADO - SAP OCUPADO por otra corrida, no se ejecuta >> scheduler_carga_poda_lineal.log
    echo ============================================================ >> scheduler_carga_poda_lineal.log
    exit /b 6
)

REM --- Sheet: verificar que no le cambiaron los titulos (29/10/2026) ---
if %ERRORLEVEL% EQU 97 (
    echo [%date% %time%] ABORTADO - LOG OCUPADO por otra instancia de este flujo - dos disparos juntos - no se ejecuta >> scheduler_carga_poda_lineal.log
    exit /b 97
)
"C:\Windows\py.exe" "..\_alertas\verificar_sheet.py" "Carga de poda lineal" >> scheduler_carga_poda_lineal.log 2>&1
if %ERRORLEVEL% EQU 5 (
    echo [%date% %time%] ABORTADO - cambio el Sheet, no se ejecuta >> scheduler_carga_poda_lineal.log
    echo ============================================================ >> scheduler_carga_poda_lineal.log
    exit /b 5
)

REM --- Foto de lo que esta listo al arrancar (19/11/2026) ---
"C:\Windows\py.exe" "..\_alertas\pendientes_sin_cargar.py" "Carga de poda lineal" --foto >> scheduler_carga_poda_lineal.log 2>&1

REM --- Paso 1: pre-flight check ---
echo. >> scheduler_carga_poda_lineal.log
echo [%date% %time%] PASO 1/3 - preflight check >> scheduler_carga_poda_lineal.log
cmd /c exit /b 97
"C:\Windows\py.exe" _preflight.py >> scheduler_carga_poda_lineal.log 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [%date% %time%] ABORTADO - preflight fallo con codigo %ERRORLEVEL% >> scheduler_carga_poda_lineal.log
    echo [%date% %time%] SAP no esta listo. Verificar VPN, SAP GUI y login. >> scheduler_carga_poda_lineal.log
    "C:\Windows\py.exe" "..\_alertas\pendientes_sin_cargar.py" "Carga de poda lineal" --log scheduler_carga_poda_lineal.log >> scheduler_carga_poda_lineal.log 2>&1
    echo ============================================================ >> scheduler_carga_poda_lineal.log
    exit /b %ERRORLEVEL%
)

REM --- Paso 2: reset SAP a menu principal ---
echo. >> scheduler_carga_poda_lineal.log
echo [%date% %time%] PASO 2/3 - reset SAP a menu principal >> scheduler_carga_poda_lineal.log
"C:\Windows\py.exe" _reset_sap.py >> scheduler_carga_poda_lineal.log 2>&1

REM --- Paso 3: main_carga_poda_lineal.py ---
echo. >> scheduler_carga_poda_lineal.log
echo [%date% %time%] PASO 3/3 - main_carga_poda_lineal.py >> scheduler_carga_poda_lineal.log
"C:\Windows\py.exe" main_carga_poda_lineal.py >> scheduler_carga_poda_lineal.log 2>&1
set MAIN_EXIT=%ERRORLEVEL%
echo [%date% %time%] main_carga_poda_lineal.py exit=%MAIN_EXIT% >> scheduler_carga_poda_lineal.log

echo. >> scheduler_carga_poda_lineal.log
echo [%date% %time%] Fin corrida programada CARGA PODA LINEAL (exit=%MAIN_EXIT%) >> scheduler_carga_poda_lineal.log

REM --- Reset final: deja SAP en Easy Access para que el keepalive lo mantenga vivo ---
echo. >> scheduler_carga_poda_lineal.log
echo [%date% %time%] Reset final SAP a menu principal >> scheduler_carga_poda_lineal.log
"C:\Windows\py.exe" _reset_sap.py >> scheduler_carga_poda_lineal.log 2>&1

REM --- Alerta final: deja archivo en Escritorio + popup si hubo errores ---
"C:\Windows\py.exe" _alertar.py --log scheduler_carga_poda_lineal.log --flujo carga_poda_lineal >> scheduler_carga_poda_lineal.log 2>&1
"C:\Windows\py.exe" "..\_alertas\pendientes_sin_cargar.py" "Carga de poda lineal" --log scheduler_carga_poda_lineal.log >> scheduler_carga_poda_lineal.log 2>&1

echo ============================================================ >> scheduler_carga_poda_lineal.log
