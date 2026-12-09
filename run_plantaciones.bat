@echo off
REM ============================================================================
REM FLUJO PLANTACIONES � NO mezclar con puntuales ni con campa�a.
REM Wrapper para Windows Task Scheduler � corrida diaria Lun-Vie 16:00 ART.
REM Secuencia: preflight -> reset SAP -> main_plantaciones.py -> alerta.
REM Cada paso loguea a scheduler_plantaciones.log. Si preflight falla, aborta.
REM ============================================================================

cd /d "C:\Users\GCBA\Desktop\claude\arbolado"

echo. >> scheduler_plantaciones.log
echo ============================================================ >> scheduler_plantaciones.log
echo [%date% %time%] Inicio corrida programada PLANTACIONES >> scheduler_plantaciones.log
echo ============================================================ >> scheduler_plantaciones.log

REM --- Control de horario: descartar corridas atrasadas (22/09/2026) ---
REM Ver ..\_alertas\control_horario.py. A mano: set GCBA_CORRIDA_MANUAL=1
REM Centinela 97: si otra instancia tiene tomado el log, cmd SALTEA el comando
REM redirigido y ERRORLEVEL queda en 97 -> se aborta en vez de seguir (09/12/2026).
cmd /c exit /b 97
"C:\Windows\py.exe" "..\_alertas\control_horario.py" "Agrandar plantera" >> scheduler_plantaciones.log 2>&1
if %ERRORLEVEL% EQU 3 (
    echo [%date% %time%] ABORTADO - CORRIDA ATRASADA, no se ejecuta >> scheduler_plantaciones.log
    echo ============================================================ >> scheduler_plantaciones.log
    exit /b 0
)

REM --- Turno de SAP: una corrida de carga a la vez (04/12/2026) ---
REM Si otra carga esta usando la sesion unica de SAP, espera hasta 25 min;
REM si no se libera, no corre para no encimarse. Ver ..\_alertas\turno_sap.py
if %ERRORLEVEL% EQU 97 (
    echo [%date% %time%] ABORTADO - LOG OCUPADO por otra instancia de este flujo - dos disparos juntos - no se ejecuta >> scheduler_plantaciones.log
    exit /b 97
)
REM Centinela 97: si otra instancia tiene tomado el log, cmd SALTEA el comando
REM redirigido y ERRORLEVEL queda en 97 -> se aborta en vez de seguir (09/12/2026).
cmd /c exit /b 97
"C:\Windows\py.exe" "..\_alertas\turno_sap.py" "Agrandar plantera" >> scheduler_plantaciones.log 2>&1
if %ERRORLEVEL% EQU 6 (
    echo [%date% %time%] ABORTADO - SAP OCUPADO por otra corrida, no se ejecuta >> scheduler_plantaciones.log
    echo ============================================================ >> scheduler_plantaciones.log
    exit /b 6
)

REM --- Sheet: verificar que no le cambiaron los titulos (29/10/2026) ---
REM Va ANTES del preflight de SAP: el Drive no depende de la VPN, asi que el
REM aviso sale aunque SAP este caido. Ver ..\_alertas\verificar_sheet.py
if %ERRORLEVEL% EQU 97 (
    echo [%date% %time%] ABORTADO - LOG OCUPADO por otra instancia de este flujo - dos disparos juntos - no se ejecuta >> scheduler_plantaciones.log
    exit /b 97
)
"C:\Windows\py.exe" "..\_alertas\verificar_sheet.py" "Agrandar plantera" >> scheduler_plantaciones.log 2>&1
if %ERRORLEVEL% EQU 5 (
    echo [%date% %time%] ABORTADO - cambio el Sheet, no se ejecuta >> scheduler_plantaciones.log
    echo ============================================================ >> scheduler_plantaciones.log
    exit /b 5
)

REM --- Foto de lo que esta listo al arrancar (19/11/2026) ---
REM Al final, pendientes_sin_cargar.py avisa solo lo que ya estaba listo
REM aca: lo que completan en el Sheet mientras corre no es un caso trabado.
"C:\Windows\py.exe" "..\_alertas\pendientes_sin_cargar.py" "Agrandar plantera" --foto >> scheduler_plantaciones.log 2>&1

REM --- Paso 1: pre-flight check ---
echo. >> scheduler_plantaciones.log
echo [%date% %time%] PASO 1/3 - preflight check >> scheduler_plantaciones.log
cmd /c exit /b 97
"C:\Windows\py.exe" _preflight.py >> scheduler_plantaciones.log 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [%date% %time%] ABORTADO - preflight fallo con codigo %ERRORLEVEL% >> scheduler_plantaciones.log
    echo [%date% %time%] SAP no esta listo. Verificar VPN, SAP GUI y login. >> scheduler_plantaciones.log
    REM Sin _alertar.py: que no corrio lo avisa el watchdog, una vez (05/11/2026).
    REM Pero lo que quedo listo sin cargar si se avisa: decision del 29/10, reafirmada el 19/11.
    "C:\Windows\py.exe" "..\_alertas\pendientes_sin_cargar.py" "Agrandar plantera" --log scheduler_plantaciones.log >> scheduler_plantaciones.log 2>&1
    echo ============================================================ >> scheduler_plantaciones.log
    exit /b %ERRORLEVEL%
)

REM --- Paso 2: reset SAP a menu principal ---
echo. >> scheduler_plantaciones.log
echo [%date% %time%] PASO 2/3 - reset SAP a menu principal >> scheduler_plantaciones.log
"C:\Windows\py.exe" _reset_sap.py >> scheduler_plantaciones.log 2>&1

REM --- Paso 3: main_plantaciones.py ---
echo. >> scheduler_plantaciones.log
echo [%date% %time%] PASO 3/3 - main_plantaciones.py >> scheduler_plantaciones.log
"C:\Windows\py.exe" main_plantaciones.py >> scheduler_plantaciones.log 2>&1
set MAIN_EXIT=%ERRORLEVEL%
echo [%date% %time%] main_plantaciones.py exit=%MAIN_EXIT% >> scheduler_plantaciones.log

echo. >> scheduler_plantaciones.log
echo [%date% %time%] Fin corrida programada PLANTACIONES (exit=%MAIN_EXIT%) >> scheduler_plantaciones.log

REM --- Reset final: garantiza que SAP queda en Easy Access para que el keepalive lo mantenga vivo ---
echo. >> scheduler_plantaciones.log
echo [%date% %time%] Reset final SAP a menu principal >> scheduler_plantaciones.log
"C:\Windows\py.exe" _reset_sap.py >> scheduler_plantaciones.log 2>&1

REM --- Alerta final: deja archivo en Escritorio + popup si hubo errores ---
"C:\Windows\py.exe" _alertar.py --log scheduler_plantaciones.log --flujo plantaciones >> scheduler_plantaciones.log 2>&1
"C:\Windows\py.exe" "..\_alertas\pendientes_sin_cargar.py" "Agrandar plantera" --log scheduler_plantaciones.log >> scheduler_plantaciones.log 2>&1

echo ============================================================ >> scheduler_plantaciones.log
