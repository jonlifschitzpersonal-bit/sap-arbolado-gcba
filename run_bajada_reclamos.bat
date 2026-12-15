@echo off
REM ============================================================================
REM BAJADA DIARIA DE RECLAMOS - NO mezclar con los flujos de carga.
REM Wrapper para Windows Task Scheduler. Secuencia: control de horario -> turno
REM de SAP -> verificar Sheet -> preflight -> reset SAP -> main_bajada_reclamos.py
REM -> alerta. Cada paso loguea a scheduler_bajada_reclamos.log.
REM
REM Alexis (videollamada 14/12/2026): copia al Drive los reclamos nuevos que
REM entraron a SAP (IW67/IW23, solo lectura) en la solapa de su prestacion,
REM sin repetir. Corre 09:00, 12:00 y 19:00 L-V (cronograma del cliente, 14/12/2026; 19:00 desde el 15/12).
REM Para correrlo a mano: set GCBA_CORRIDA_MANUAL=1
REM ============================================================================

cd /d "C:\Users\GCBA\Desktop\claude\arbolado"

echo. >> scheduler_bajada_reclamos.log
echo ============================================================ >> scheduler_bajada_reclamos.log
echo [%date% %time%] Inicio corrida programada BAJADA DE RECLAMOS >> scheduler_bajada_reclamos.log
echo ============================================================ >> scheduler_bajada_reclamos.log

REM --- Control de horario: descartar corridas atrasadas (22/09/2026) ---
REM Centinela 97: si otra instancia tiene tomado el log, cmd SALTEA el comando
REM redirigido y ERRORLEVEL queda en 97 -> se aborta en vez de seguir (09/12/2026).
cmd /c exit /b 97
"C:\Windows\py.exe" "..\_alertas\control_horario.py" "Bajada de reclamos" >> scheduler_bajada_reclamos.log 2>&1
if %ERRORLEVEL% EQU 3 (
    echo [%date% %time%] ABORTADO - CORRIDA ATRASADA, no se ejecuta >> scheduler_bajada_reclamos.log
    echo ============================================================ >> scheduler_bajada_reclamos.log
    exit /b 0
)

REM --- Turno de SAP: una corrida de carga a la vez (04/12/2026) ---
if %ERRORLEVEL% EQU 97 (
    echo [%date% %time%] ABORTADO - LOG OCUPADO por otra instancia de este flujo - dos disparos juntos - no se ejecuta >> scheduler_bajada_reclamos.log
    exit /b 97
)
cmd /c exit /b 97
"C:\Windows\py.exe" "..\_alertas\turno_sap.py" "Bajada de reclamos" >> scheduler_bajada_reclamos.log 2>&1
if %ERRORLEVEL% EQU 6 (
    echo [%date% %time%] ABORTADO - SAP OCUPADO por otra corrida, no se ejecuta >> scheduler_bajada_reclamos.log
    echo ============================================================ >> scheduler_bajada_reclamos.log
    exit /b 6
)

REM --- Sheet: verificar que no le cambiaron los titulos (29/10/2026) ---
if %ERRORLEVEL% EQU 97 (
    echo [%date% %time%] ABORTADO - LOG OCUPADO por otra instancia de este flujo - dos disparos juntos - no se ejecuta >> scheduler_bajada_reclamos.log
    exit /b 97
)
"C:\Windows\py.exe" "..\_alertas\verificar_sheet.py" "Bajada de reclamos" >> scheduler_bajada_reclamos.log 2>&1
if %ERRORLEVEL% EQU 5 (
    echo [%date% %time%] ABORTADO - cambio el Sheet, no se ejecuta >> scheduler_bajada_reclamos.log
    echo ============================================================ >> scheduler_bajada_reclamos.log
    exit /b 5
)


REM --- Paso 1: pre-flight check ---
echo. >> scheduler_bajada_reclamos.log
echo [%date% %time%] PASO 1/3 - preflight check >> scheduler_bajada_reclamos.log
cmd /c exit /b 97
"C:\Windows\py.exe" _preflight.py >> scheduler_bajada_reclamos.log 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [%date% %time%] ABORTADO - preflight fallo con codigo %ERRORLEVEL% >> scheduler_bajada_reclamos.log
    echo [%date% %time%] SAP no esta listo. Verificar VPN, SAP GUI y login. >> scheduler_bajada_reclamos.log
    echo ============================================================ >> scheduler_bajada_reclamos.log
    exit /b %ERRORLEVEL%
)

REM --- Paso 2: reset SAP a menu principal ---
echo. >> scheduler_bajada_reclamos.log
echo [%date% %time%] PASO 2/3 - reset SAP a menu principal >> scheduler_bajada_reclamos.log
"C:\Windows\py.exe" _reset_sap.py >> scheduler_bajada_reclamos.log 2>&1

REM --- Paso 3: main_bajada_reclamos.py ---
echo. >> scheduler_bajada_reclamos.log
echo [%date% %time%] PASO 3/3 - main_bajada_reclamos.py >> scheduler_bajada_reclamos.log
"C:\Windows\py.exe" main_bajada_reclamos.py >> scheduler_bajada_reclamos.log 2>&1
set MAIN_EXIT=%ERRORLEVEL%
echo [%date% %time%] main_bajada_reclamos.py exit=%MAIN_EXIT% >> scheduler_bajada_reclamos.log

echo. >> scheduler_bajada_reclamos.log
echo [%date% %time%] Fin corrida programada BAJADA DE RECLAMOS (exit=%MAIN_EXIT%) >> scheduler_bajada_reclamos.log

REM --- Reset final: deja SAP en Easy Access para que el keepalive lo mantenga vivo ---
echo. >> scheduler_bajada_reclamos.log
echo [%date% %time%] Reset final SAP a menu principal >> scheduler_bajada_reclamos.log
"C:\Windows\py.exe" _reset_sap.py >> scheduler_bajada_reclamos.log 2>&1

REM --- Alerta final: deja archivo en Escritorio + popup si hubo errores ---
"C:\Windows\py.exe" _alertar.py --log scheduler_bajada_reclamos.log --flujo bajada_reclamos >> scheduler_bajada_reclamos.log 2>&1

echo ============================================================ >> scheduler_bajada_reclamos.log
