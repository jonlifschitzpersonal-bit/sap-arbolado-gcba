@echo off
REM ============================================================================
REM FLUJO PROBLEMAS DE INTERVENCION DE ARBOLADO - NO mezclar con otros flujos.
REM Wrapper para Windows Task Scheduler. Secuencia: control de horario -> turno
REM de SAP -> verificar Sheet -> preflight -> reset SAP -> main_intervencion.py
REM -> alerta. Cada paso loguea a scheduler_intervencion.log.
REM
REM Reglas de Guido y Alexis (videollamada 11/12/2026): deriva (cambia la
REM prestacion) o cancela los reclamos de la solapa 'Problemas de intervencion
REM de arbolado' segun la col Estado. SLA de 2 dias: corre 13:15 y 16:00 L-V.
REM Para correrlo a mano: set GCBA_CORRIDA_MANUAL=1
REM ============================================================================

cd /d "C:\Users\GCBA\Desktop\claude\arbolado"

echo. >> scheduler_intervencion.log
echo ============================================================ >> scheduler_intervencion.log
echo [%date% %time%] Inicio corrida programada PROBLEMAS DE INTERVENCION >> scheduler_intervencion.log
echo ============================================================ >> scheduler_intervencion.log

REM --- Control de horario: descartar corridas atrasadas (22/09/2026) ---
REM Centinela 97: si otra instancia tiene tomado el log, cmd SALTEA el comando
REM redirigido y ERRORLEVEL queda en 97 -> se aborta en vez de seguir (09/12/2026).
cmd /c exit /b 97
"C:\Windows\py.exe" "..\_alertas\control_horario.py" "Problemas de intervencion" >> scheduler_intervencion.log 2>&1
if %ERRORLEVEL% EQU 3 (
    echo [%date% %time%] ABORTADO - CORRIDA ATRASADA, no se ejecuta >> scheduler_intervencion.log
    echo ============================================================ >> scheduler_intervencion.log
    exit /b 0
)

REM --- Turno de SAP: una corrida de carga a la vez (04/12/2026) ---
if %ERRORLEVEL% EQU 97 (
    echo [%date% %time%] ABORTADO - LOG OCUPADO por otra instancia de este flujo - dos disparos juntos - no se ejecuta >> scheduler_intervencion.log
    exit /b 97
)
cmd /c exit /b 97
"C:\Windows\py.exe" "..\_alertas\turno_sap.py" "Problemas de intervencion" >> scheduler_intervencion.log 2>&1
if %ERRORLEVEL% EQU 6 (
    echo [%date% %time%] ABORTADO - SAP OCUPADO por otra corrida, no se ejecuta >> scheduler_intervencion.log
    echo ============================================================ >> scheduler_intervencion.log
    exit /b 6
)

REM --- Sheet: verificar que no le cambiaron los titulos (29/10/2026) ---
if %ERRORLEVEL% EQU 97 (
    echo [%date% %time%] ABORTADO - LOG OCUPADO por otra instancia de este flujo - dos disparos juntos - no se ejecuta >> scheduler_intervencion.log
    exit /b 97
)
"C:\Windows\py.exe" "..\_alertas\verificar_sheet.py" "Problemas de intervencion" >> scheduler_intervencion.log 2>&1
if %ERRORLEVEL% EQU 5 (
    echo [%date% %time%] ABORTADO - cambio el Sheet, no se ejecuta >> scheduler_intervencion.log
    echo ============================================================ >> scheduler_intervencion.log
    exit /b 5
)

REM --- Foto de lo que esta listo al arrancar (19/11/2026) ---
"C:\Windows\py.exe" "..\_alertas\pendientes_sin_cargar.py" "Problemas de intervencion" --foto >> scheduler_intervencion.log 2>&1

REM --- Paso 1: pre-flight check ---
echo. >> scheduler_intervencion.log
echo [%date% %time%] PASO 1/3 - preflight check >> scheduler_intervencion.log
cmd /c exit /b 97
"C:\Windows\py.exe" _preflight.py >> scheduler_intervencion.log 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [%date% %time%] ABORTADO - preflight fallo con codigo %ERRORLEVEL% >> scheduler_intervencion.log
    echo [%date% %time%] SAP no esta listo. Verificar VPN, SAP GUI y login. >> scheduler_intervencion.log
    "C:\Windows\py.exe" "..\_alertas\pendientes_sin_cargar.py" "Problemas de intervencion" --log scheduler_intervencion.log >> scheduler_intervencion.log 2>&1
    echo ============================================================ >> scheduler_intervencion.log
    exit /b %ERRORLEVEL%
)

REM --- Paso 2: reset SAP a menu principal ---
echo. >> scheduler_intervencion.log
echo [%date% %time%] PASO 2/3 - reset SAP a menu principal >> scheduler_intervencion.log
"C:\Windows\py.exe" _reset_sap.py >> scheduler_intervencion.log 2>&1

REM --- Paso 3: main_intervencion.py ---
echo. >> scheduler_intervencion.log
echo [%date% %time%] PASO 3/3 - main_intervencion.py >> scheduler_intervencion.log
"C:\Windows\py.exe" main_intervencion.py >> scheduler_intervencion.log 2>&1
set MAIN_EXIT=%ERRORLEVEL%
echo [%date% %time%] main_intervencion.py exit=%MAIN_EXIT% >> scheduler_intervencion.log

echo. >> scheduler_intervencion.log
echo [%date% %time%] Fin corrida programada PROBLEMAS DE INTERVENCION (exit=%MAIN_EXIT%) >> scheduler_intervencion.log

REM --- Reset final: deja SAP en Easy Access para que el keepalive lo mantenga vivo ---
echo. >> scheduler_intervencion.log
echo [%date% %time%] Reset final SAP a menu principal >> scheduler_intervencion.log
"C:\Windows\py.exe" _reset_sap.py >> scheduler_intervencion.log 2>&1

REM --- Alerta final: deja archivo en Escritorio + popup si hubo errores ---
"C:\Windows\py.exe" _alertar.py --log scheduler_intervencion.log --flujo intervencion >> scheduler_intervencion.log 2>&1
"C:\Windows\py.exe" "..\_alertas\pendientes_sin_cargar.py" "Problemas de intervencion" --log scheduler_intervencion.log >> scheduler_intervencion.log 2>&1

echo ============================================================ >> scheduler_intervencion.log
