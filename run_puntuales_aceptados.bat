@echo off
REM ============================================================================
REM PUNTUALES ACEPTADOS - NO mezclar con puntuales (main.py) ni con sin aviso.
REM Wrapper para Windows Task Scheduler. Secuencia: control de horario -> turno
REM de SAP -> verificar Sheet -> preflight -> reset SAP -> main_puntuales_aceptados.py
REM -> alerta. Cada paso loguea a scheduler_puntuales_aceptados.log.
REM
REM Guido (videollamada 14/12/2026): el puntual con aviso y mes de liquidacion
REM (col MES DE LIQUIDACION, en curso o anterior) se crea con el ARME ya aceptado
REM (col E = REOK). Hasta el 14/12/2026 era el paso 3c de run_main.bat; desde el
REM cronograma del cliente de ese dia corre aparte, 14:45 L-V.
REM Para correrlo a mano: set GCBA_CORRIDA_MANUAL=1
REM ============================================================================

cd /d "C:\Users\GCBA\Desktop\claude\arbolado"

echo. >> scheduler_puntuales_aceptados.log
echo ============================================================ >> scheduler_puntuales_aceptados.log
echo [%date% %time%] Inicio corrida programada PUNTUALES ACEPTADOS >> scheduler_puntuales_aceptados.log
echo ============================================================ >> scheduler_puntuales_aceptados.log

REM --- Control de horario: descartar corridas atrasadas (22/09/2026) ---
REM Centinela 97: si otra instancia tiene tomado el log, cmd SALTEA el comando
REM redirigido y ERRORLEVEL queda en 97 -> se aborta en vez de seguir (09/12/2026).
cmd /c exit /b 97
"C:\Windows\py.exe" "..\_alertas\control_horario.py" "Puntuales aceptados" >> scheduler_puntuales_aceptados.log 2>&1
if %ERRORLEVEL% EQU 3 (
    echo [%date% %time%] ABORTADO - CORRIDA ATRASADA, no se ejecuta >> scheduler_puntuales_aceptados.log
    echo ============================================================ >> scheduler_puntuales_aceptados.log
    exit /b 0
)

REM --- Turno de SAP: una corrida de carga a la vez (04/12/2026) ---
if %ERRORLEVEL% EQU 97 (
    echo [%date% %time%] ABORTADO - LOG OCUPADO por otra instancia de este flujo - dos disparos juntos - no se ejecuta >> scheduler_puntuales_aceptados.log
    exit /b 97
)
cmd /c exit /b 97
"C:\Windows\py.exe" "..\_alertas\turno_sap.py" "Puntuales aceptados" >> scheduler_puntuales_aceptados.log 2>&1
if %ERRORLEVEL% EQU 6 (
    echo [%date% %time%] ABORTADO - SAP OCUPADO por otra corrida, no se ejecuta >> scheduler_puntuales_aceptados.log
    echo ============================================================ >> scheduler_puntuales_aceptados.log
    exit /b 6
)

REM --- Sheet: verificar que no le cambiaron los titulos (29/10/2026) ---
if %ERRORLEVEL% EQU 97 (
    echo [%date% %time%] ABORTADO - LOG OCUPADO por otra instancia de este flujo - dos disparos juntos - no se ejecuta >> scheduler_puntuales_aceptados.log
    exit /b 97
)
"C:\Windows\py.exe" "..\_alertas\verificar_sheet.py" "Puntuales aceptados" >> scheduler_puntuales_aceptados.log 2>&1
if %ERRORLEVEL% EQU 5 (
    echo [%date% %time%] ABORTADO - cambio el Sheet, no se ejecuta >> scheduler_puntuales_aceptados.log
    echo ============================================================ >> scheduler_puntuales_aceptados.log
    exit /b 5
)

REM --- Foto de lo que esta listo al arrancar (19/11/2026; en este .bat desde el 16/12/2026) ---
"C:\Windows\py.exe" "..\_alertas\pendientes_sin_cargar.py" "Puntuales aceptados" --foto >> scheduler_puntuales_aceptados.log 2>&1


REM --- Paso 1: pre-flight check ---
echo. >> scheduler_puntuales_aceptados.log
echo [%date% %time%] PASO 1/3 - preflight check >> scheduler_puntuales_aceptados.log
cmd /c exit /b 97
"C:\Windows\py.exe" _preflight.py >> scheduler_puntuales_aceptados.log 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [%date% %time%] ABORTADO - preflight fallo con codigo %ERRORLEVEL% >> scheduler_puntuales_aceptados.log
    echo [%date% %time%] SAP no esta listo. Verificar VPN, SAP GUI y login. >> scheduler_puntuales_aceptados.log
    "C:\Windows\py.exe" "..\_alertas\pendientes_sin_cargar.py" "Puntuales aceptados" --log scheduler_puntuales_aceptados.log >> scheduler_puntuales_aceptados.log 2>&1
    echo ============================================================ >> scheduler_puntuales_aceptados.log
    exit /b %ERRORLEVEL%
)

REM --- Paso 2: reset SAP a menu principal ---
echo. >> scheduler_puntuales_aceptados.log
echo [%date% %time%] PASO 2/3 - reset SAP a menu principal >> scheduler_puntuales_aceptados.log
"C:\Windows\py.exe" _reset_sap.py >> scheduler_puntuales_aceptados.log 2>&1

REM --- Paso 3: main_puntuales_aceptados.py ---
echo. >> scheduler_puntuales_aceptados.log
echo [%date% %time%] PASO 3/3 - main_puntuales_aceptados.py >> scheduler_puntuales_aceptados.log
"C:\Windows\py.exe" main_puntuales_aceptados.py > nul 2>&1
set MAIN_EXIT=%ERRORLEVEL%
echo [%date% %time%] main_puntuales_aceptados.py exit=%MAIN_EXIT% >> scheduler_puntuales_aceptados.log

echo. >> scheduler_puntuales_aceptados.log
echo [%date% %time%] Fin corrida programada PUNTUALES ACEPTADOS (exit=%MAIN_EXIT%) >> scheduler_puntuales_aceptados.log

REM --- Reset final: deja SAP en Easy Access para que el keepalive lo mantenga vivo ---
echo. >> scheduler_puntuales_aceptados.log
echo [%date% %time%] Reset final SAP a menu principal >> scheduler_puntuales_aceptados.log
"C:\Windows\py.exe" _reset_sap.py >> scheduler_puntuales_aceptados.log 2>&1

REM --- Alerta final: deja archivo en Escritorio + popup si hubo errores ---
"C:\Windows\py.exe" _alertar.py --log scheduler_puntuales_aceptados.log --flujo puntuales_aceptados >> scheduler_puntuales_aceptados.log 2>&1
"C:\Windows\py.exe" "..\_alertas\pendientes_sin_cargar.py" "Puntuales aceptados" --log scheduler_puntuales_aceptados.log >> scheduler_puntuales_aceptados.log 2>&1

echo ============================================================ >> scheduler_puntuales_aceptados.log
