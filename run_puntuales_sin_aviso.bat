@echo off
REM ============================================================================
REM PUNTUALES SIN AVISO (fenomeno del Nino) - NO mezclar con puntuales (main.py)
REM ni con puntuales aceptados.
REM Wrapper para Windows Task Scheduler. Secuencia: control de horario -> turno
REM de SAP -> verificar Sheet -> preflight -> reset SAP -> main_puntuales_sin_aviso.py
REM -> alerta. Cada paso loguea a scheduler_puntuales_sin_aviso.log; la salida del
REM main va a su propio puntuales_sin_aviso.log.
REM
REM Filas de la solapa PUNTUALES sin aviso con mes de liquidacion: ARRE por IW31 +
REM ARME aceptado (col E = REOK). Hasta el 14/12/2026 era el paso 3b de run_main.bat
REM (13:00 / 15:15); desde el cronograma del cliente de ese dia corre aparte, 14:30 L-V.
REM Para correrlo a mano: set GCBA_CORRIDA_MANUAL=1
REM ============================================================================

cd /d "C:\Users\GCBA\Desktop\claude\arbolado"

echo. >> scheduler_puntuales_sin_aviso.log
echo ============================================================ >> scheduler_puntuales_sin_aviso.log
echo [%date% %time%] Inicio corrida programada PUNTUALES SIN AVISO >> scheduler_puntuales_sin_aviso.log
echo ============================================================ >> scheduler_puntuales_sin_aviso.log

REM --- Control de horario: descartar corridas atrasadas (22/09/2026) ---
REM Centinela 97: si otra instancia tiene tomado el log, cmd SALTEA el comando
REM redirigido y ERRORLEVEL queda en 97 -> se aborta en vez de seguir (09/12/2026).
cmd /c exit /b 97
"C:\Windows\py.exe" "..\_alertas\control_horario.py" "Puntuales sin aviso" >> scheduler_puntuales_sin_aviso.log 2>&1
if %ERRORLEVEL% EQU 3 (
    echo [%date% %time%] ABORTADO - CORRIDA ATRASADA, no se ejecuta >> scheduler_puntuales_sin_aviso.log
    echo ============================================================ >> scheduler_puntuales_sin_aviso.log
    exit /b 0
)

REM --- Turno de SAP: una corrida de carga a la vez (04/12/2026) ---
if %ERRORLEVEL% EQU 97 (
    echo [%date% %time%] ABORTADO - LOG OCUPADO por otra instancia de este flujo - dos disparos juntos - no se ejecuta >> scheduler_puntuales_sin_aviso.log
    exit /b 97
)
cmd /c exit /b 97
"C:\Windows\py.exe" "..\_alertas\turno_sap.py" "Puntuales sin aviso" >> scheduler_puntuales_sin_aviso.log 2>&1
if %ERRORLEVEL% EQU 6 (
    echo [%date% %time%] ABORTADO - SAP OCUPADO por otra corrida, no se ejecuta >> scheduler_puntuales_sin_aviso.log
    echo ============================================================ >> scheduler_puntuales_sin_aviso.log
    exit /b 6
)

REM --- Sheet: verificar que no le cambiaron los titulos (29/10/2026) ---
if %ERRORLEVEL% EQU 97 (
    echo [%date% %time%] ABORTADO - LOG OCUPADO por otra instancia de este flujo - dos disparos juntos - no se ejecuta >> scheduler_puntuales_sin_aviso.log
    exit /b 97
)
"C:\Windows\py.exe" "..\_alertas\verificar_sheet.py" "Puntuales sin aviso" >> scheduler_puntuales_sin_aviso.log 2>&1
if %ERRORLEVEL% EQU 5 (
    echo [%date% %time%] ABORTADO - cambio el Sheet, no se ejecuta >> scheduler_puntuales_sin_aviso.log
    echo ============================================================ >> scheduler_puntuales_sin_aviso.log
    exit /b 5
)

REM --- Foto de lo que esta listo al arrancar (19/11/2026; en este .bat desde el 16/12/2026) ---
"C:\Windows\py.exe" "..\_alertas\pendientes_sin_cargar.py" "Puntuales sin aviso" --foto >> scheduler_puntuales_sin_aviso.log 2>&1


REM --- Paso 1: pre-flight check ---
echo. >> scheduler_puntuales_sin_aviso.log
echo [%date% %time%] PASO 1/3 - preflight check >> scheduler_puntuales_sin_aviso.log
cmd /c exit /b 97
"C:\Windows\py.exe" _preflight.py >> scheduler_puntuales_sin_aviso.log 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [%date% %time%] ABORTADO - preflight fallo con codigo %ERRORLEVEL% >> scheduler_puntuales_sin_aviso.log
    echo [%date% %time%] SAP no esta listo. Verificar VPN, SAP GUI y login. >> scheduler_puntuales_sin_aviso.log
    "C:\Windows\py.exe" "..\_alertas\pendientes_sin_cargar.py" "Puntuales sin aviso" --log scheduler_puntuales_sin_aviso.log >> scheduler_puntuales_sin_aviso.log 2>&1
    echo ============================================================ >> scheduler_puntuales_sin_aviso.log
    exit /b %ERRORLEVEL%
)

REM --- Paso 2: reset SAP a menu principal ---
echo. >> scheduler_puntuales_sin_aviso.log
echo [%date% %time%] PASO 2/3 - reset SAP a menu principal >> scheduler_puntuales_sin_aviso.log
"C:\Windows\py.exe" _reset_sap.py >> scheduler_puntuales_sin_aviso.log 2>&1

REM --- Paso 3: main_puntuales_sin_aviso.py ---
echo. >> scheduler_puntuales_sin_aviso.log
echo [%date% %time%] PASO 3/3 - main_puntuales_sin_aviso.py >> scheduler_puntuales_sin_aviso.log
"C:\Windows\py.exe" main_puntuales_sin_aviso.py > nul 2>&1
set MAIN_EXIT=%ERRORLEVEL%
echo [%date% %time%] main_puntuales_sin_aviso.py exit=%MAIN_EXIT% >> scheduler_puntuales_sin_aviso.log

echo. >> scheduler_puntuales_sin_aviso.log
echo [%date% %time%] Fin corrida programada PUNTUALES SIN AVISO (exit=%MAIN_EXIT%) >> scheduler_puntuales_sin_aviso.log

REM --- Reset final: deja SAP en Easy Access para que el keepalive lo mantenga vivo ---
echo. >> scheduler_puntuales_sin_aviso.log
echo [%date% %time%] Reset final SAP a menu principal >> scheduler_puntuales_sin_aviso.log
"C:\Windows\py.exe" _reset_sap.py >> scheduler_puntuales_sin_aviso.log 2>&1

REM --- Alerta final: deja archivo en Escritorio + popup si hubo errores ---
"C:\Windows\py.exe" _alertar.py --log scheduler_puntuales_sin_aviso.log --flujo puntuales_sin_aviso >> scheduler_puntuales_sin_aviso.log 2>&1
"C:\Windows\py.exe" "..\_alertas\pendientes_sin_cargar.py" "Puntuales sin aviso" --log scheduler_puntuales_sin_aviso.log >> scheduler_puntuales_sin_aviso.log 2>&1

echo ============================================================ >> scheduler_puntuales_sin_aviso.log
