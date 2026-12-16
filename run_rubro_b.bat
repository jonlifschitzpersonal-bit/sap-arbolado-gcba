@echo off
REM ============================================================================
REM FLUJO RUBRO B ARBOLADO - NO mezclar con emergencias ni con Rubro B: Espacios Verdes.
REM Wrapper para Windows Task Scheduler (L-V 10:45). Secuencia: control de horario
REM -> turno de SAP -> verificar Sheet -> preflight -> reset SAP ->
REM main_rubro_b.py -> alerta. Loguea a scheduler_rubro_b.log.
REM
REM Paso a paso de Alexis (videollamada 16/12/2026): una orden por fila de la
REM solapa RUBRO B con mes en 'liquidacion', desde el aviso (IW22) + ARME aceptado.
REM Para correrlo a mano: set GCBA_CORRIDA_MANUAL=1
REM ============================================================================

cd /d "C:\Users\GCBA\Desktop\claude\arbolado"

echo. >> scheduler_rubro_b.log
echo ============================================================ >> scheduler_rubro_b.log
echo [%date% %time%] Inicio corrida programada RUBRO B ARBOLADO >> scheduler_rubro_b.log
echo ============================================================ >> scheduler_rubro_b.log

REM --- Control de horario: descartar corridas atrasadas (22/09/2026) ---
REM Centinela 97: si otra instancia tiene tomado el log, cmd SALTEA el comando
REM redirigido y ERRORLEVEL queda en 97 -> se aborta en vez de seguir (09/12/2026).
cmd /c exit /b 97
"C:\Windows\py.exe" "..\_alertas\control_horario.py" "Rubro B arbolado" >> scheduler_rubro_b.log 2>&1
if %ERRORLEVEL% EQU 3 (
    echo [%date% %time%] ABORTADO - CORRIDA ATRASADA, no se ejecuta >> scheduler_rubro_b.log
    echo ============================================================ >> scheduler_rubro_b.log
    exit /b 0
)

REM --- Turno de SAP: una corrida de carga a la vez (04/12/2026) ---
if %ERRORLEVEL% EQU 97 (
    echo [%date% %time%] ABORTADO - LOG OCUPADO por otra instancia de este flujo - dos disparos juntos - no se ejecuta >> scheduler_rubro_b.log
    exit /b 97
)
cmd /c exit /b 97
"C:\Windows\py.exe" "..\_alertas\turno_sap.py" "Rubro B arbolado" >> scheduler_rubro_b.log 2>&1
if %ERRORLEVEL% EQU 6 (
    echo [%date% %time%] ABORTADO - SAP OCUPADO por otra corrida, no se ejecuta >> scheduler_rubro_b.log
    echo ============================================================ >> scheduler_rubro_b.log
    exit /b 6
)

REM --- Sheet: verificar que no le cambiaron los titulos (29/10/2026) ---
if %ERRORLEVEL% EQU 97 (
    echo [%date% %time%] ABORTADO - LOG OCUPADO por otra instancia de este flujo - dos disparos juntos - no se ejecuta >> scheduler_rubro_b.log
    exit /b 97
)
"C:\Windows\py.exe" "..\_alertas\verificar_sheet.py" "Rubro B arbolado" >> scheduler_rubro_b.log 2>&1
if %ERRORLEVEL% EQU 5 (
    echo [%date% %time%] ABORTADO - cambio el Sheet, no se ejecuta >> scheduler_rubro_b.log
    echo ============================================================ >> scheduler_rubro_b.log
    exit /b 5
)

REM --- Foto de lo que esta listo al arrancar (19/11/2026) ---
"C:\Windows\py.exe" "..\_alertas\pendientes_sin_cargar.py" "Rubro B arbolado" --foto >> scheduler_rubro_b.log 2>&1

REM --- Paso 1: pre-flight check ---
echo. >> scheduler_rubro_b.log
echo [%date% %time%] PASO 1/3 - preflight check >> scheduler_rubro_b.log
cmd /c exit /b 97
"C:\Windows\py.exe" _preflight.py >> scheduler_rubro_b.log 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [%date% %time%] ABORTADO - preflight fallo con codigo %ERRORLEVEL% >> scheduler_rubro_b.log
    echo [%date% %time%] SAP no esta listo. Verificar VPN, SAP GUI y login. >> scheduler_rubro_b.log
    "C:\Windows\py.exe" "..\_alertas\pendientes_sin_cargar.py" "Rubro B arbolado" --log scheduler_rubro_b.log >> scheduler_rubro_b.log 2>&1
    echo ============================================================ >> scheduler_rubro_b.log
    exit /b %ERRORLEVEL%
)

REM --- Paso 2: reset SAP a menu principal ---
echo. >> scheduler_rubro_b.log
echo [%date% %time%] PASO 2/3 - reset SAP a menu principal >> scheduler_rubro_b.log
"C:\Windows\py.exe" _reset_sap.py >> scheduler_rubro_b.log 2>&1

REM --- Paso 3: main_rubro_b.py ---
echo. >> scheduler_rubro_b.log
echo [%date% %time%] PASO 3/3 - main_rubro_b.py >> scheduler_rubro_b.log
"C:\Windows\py.exe" main_rubro_b.py >> scheduler_rubro_b.log 2>&1
set MAIN_EXIT=%ERRORLEVEL%
echo [%date% %time%] main_rubro_b.py exit=%MAIN_EXIT% >> scheduler_rubro_b.log

echo. >> scheduler_rubro_b.log
echo [%date% %time%] Fin corrida programada RUBRO B ARBOLADO (exit=%MAIN_EXIT%) >> scheduler_rubro_b.log

REM --- Reset final: deja SAP en Easy Access para que el keepalive lo mantenga vivo ---
echo. >> scheduler_rubro_b.log
echo [%date% %time%] Reset final SAP a menu principal >> scheduler_rubro_b.log
"C:\Windows\py.exe" _reset_sap.py >> scheduler_rubro_b.log 2>&1

REM --- Alerta final: deja archivo en Escritorio + popup si hubo errores ---
"C:\Windows\py.exe" _alertar.py --log scheduler_rubro_b.log --flujo rubro_b >> scheduler_rubro_b.log 2>&1
"C:\Windows\py.exe" "..\_alertas\pendientes_sin_cargar.py" "Rubro B arbolado" --log scheduler_rubro_b.log >> scheduler_rubro_b.log 2>&1

echo ============================================================ >> scheduler_rubro_b.log
