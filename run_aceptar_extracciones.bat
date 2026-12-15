@echo off
REM ============================================================================
REM FLUJO ACEPTACION DE EXTRACCIONES - NO mezclar con la carga de extracciones.
REM Wrapper para Windows Task Scheduler (L-V 15:45). Secuencia: control de horario
REM -> turno de SAP -> verificar Sheet -> preflight -> reset SAP ->
REM main_aceptar_extracciones.py -> alerta. Loguea a scheduler_aceptar_extracciones.log.
REM
REM Paso a paso de Alexis (videollamada 15/12/2026): acepta el ARME de las filas
REM OPER con mes de liquidacion, cargando lo ejecutado. No crea ordenes.
REM Para correrlo a mano: set GCBA_CORRIDA_MANUAL=1
REM ============================================================================

cd /d "C:\Users\GCBA\Desktop\claude\arbolado"

echo. >> scheduler_aceptar_extracciones.log
echo ============================================================ >> scheduler_aceptar_extracciones.log
echo [%date% %time%] Inicio corrida programada ACEPTACION DE EXTRACCIONES >> scheduler_aceptar_extracciones.log
echo ============================================================ >> scheduler_aceptar_extracciones.log

REM --- Control de horario: descartar corridas atrasadas (22/09/2026) ---
REM Centinela 97: si otra instancia tiene tomado el log, cmd SALTEA el comando
REM redirigido y ERRORLEVEL queda en 97 -> se aborta en vez de seguir (09/12/2026).
cmd /c exit /b 97
"C:\Windows\py.exe" "..\_alertas\control_horario.py" "Aceptacion de extracciones" >> scheduler_aceptar_extracciones.log 2>&1
if %ERRORLEVEL% EQU 3 (
    echo [%date% %time%] ABORTADO - CORRIDA ATRASADA, no se ejecuta >> scheduler_aceptar_extracciones.log
    echo ============================================================ >> scheduler_aceptar_extracciones.log
    exit /b 0
)

REM --- Turno de SAP: una corrida de carga a la vez (04/12/2026) ---
if %ERRORLEVEL% EQU 97 (
    echo [%date% %time%] ABORTADO - LOG OCUPADO por otra instancia de este flujo - dos disparos juntos - no se ejecuta >> scheduler_aceptar_extracciones.log
    exit /b 97
)
cmd /c exit /b 97
"C:\Windows\py.exe" "..\_alertas\turno_sap.py" "Aceptacion de extracciones" >> scheduler_aceptar_extracciones.log 2>&1
if %ERRORLEVEL% EQU 6 (
    echo [%date% %time%] ABORTADO - SAP OCUPADO por otra corrida, no se ejecuta >> scheduler_aceptar_extracciones.log
    echo ============================================================ >> scheduler_aceptar_extracciones.log
    exit /b 6
)

REM --- Sheet: verificar que no le cambiaron los titulos (29/10/2026) ---
if %ERRORLEVEL% EQU 97 (
    echo [%date% %time%] ABORTADO - LOG OCUPADO por otra instancia de este flujo - dos disparos juntos - no se ejecuta >> scheduler_aceptar_extracciones.log
    exit /b 97
)
"C:\Windows\py.exe" "..\_alertas\verificar_sheet.py" "Aceptacion de extracciones" >> scheduler_aceptar_extracciones.log 2>&1
if %ERRORLEVEL% EQU 5 (
    echo [%date% %time%] ABORTADO - cambio el Sheet, no se ejecuta >> scheduler_aceptar_extracciones.log
    echo ============================================================ >> scheduler_aceptar_extracciones.log
    exit /b 5
)

REM --- Foto de lo que esta listo al arrancar (19/11/2026) ---
"C:\Windows\py.exe" "..\_alertas\pendientes_sin_cargar.py" "Aceptacion de extracciones" --foto >> scheduler_aceptar_extracciones.log 2>&1

REM --- Paso 1: pre-flight check ---
echo. >> scheduler_aceptar_extracciones.log
echo [%date% %time%] PASO 1/3 - preflight check >> scheduler_aceptar_extracciones.log
cmd /c exit /b 97
"C:\Windows\py.exe" _preflight.py >> scheduler_aceptar_extracciones.log 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [%date% %time%] ABORTADO - preflight fallo con codigo %ERRORLEVEL% >> scheduler_aceptar_extracciones.log
    echo [%date% %time%] SAP no esta listo. Verificar VPN, SAP GUI y login. >> scheduler_aceptar_extracciones.log
    "C:\Windows\py.exe" "..\_alertas\pendientes_sin_cargar.py" "Aceptacion de extracciones" --log scheduler_aceptar_extracciones.log >> scheduler_aceptar_extracciones.log 2>&1
    echo ============================================================ >> scheduler_aceptar_extracciones.log
    exit /b %ERRORLEVEL%
)

REM --- Paso 2: reset SAP a menu principal ---
echo. >> scheduler_aceptar_extracciones.log
echo [%date% %time%] PASO 2/3 - reset SAP a menu principal >> scheduler_aceptar_extracciones.log
"C:\Windows\py.exe" _reset_sap.py >> scheduler_aceptar_extracciones.log 2>&1

REM --- Paso 3: main_aceptar_extracciones.py ---
echo. >> scheduler_aceptar_extracciones.log
echo [%date% %time%] PASO 3/3 - main_aceptar_extracciones.py >> scheduler_aceptar_extracciones.log
"C:\Windows\py.exe" main_aceptar_extracciones.py >> scheduler_aceptar_extracciones.log 2>&1
set MAIN_EXIT=%ERRORLEVEL%
echo [%date% %time%] main_aceptar_extracciones.py exit=%MAIN_EXIT% >> scheduler_aceptar_extracciones.log

echo. >> scheduler_aceptar_extracciones.log
echo [%date% %time%] Fin corrida programada ACEPTACION DE EXTRACCIONES (exit=%MAIN_EXIT%) >> scheduler_aceptar_extracciones.log

REM --- Reset final: deja SAP en Easy Access para que el keepalive lo mantenga vivo ---
echo. >> scheduler_aceptar_extracciones.log
echo [%date% %time%] Reset final SAP a menu principal >> scheduler_aceptar_extracciones.log
"C:\Windows\py.exe" _reset_sap.py >> scheduler_aceptar_extracciones.log 2>&1

REM --- Alerta final: deja archivo en Escritorio + popup si hubo errores ---
"C:\Windows\py.exe" _alertar.py --log scheduler_aceptar_extracciones.log --flujo aceptar_extracciones >> scheduler_aceptar_extracciones.log 2>&1
"C:\Windows\py.exe" "..\_alertas\pendientes_sin_cargar.py" "Aceptacion de extracciones" --log scheduler_aceptar_extracciones.log >> scheduler_aceptar_extracciones.log 2>&1

echo ============================================================ >> scheduler_aceptar_extracciones.log
