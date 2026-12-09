@echo off
REM ============================================================================
REM FLUJO REPOSICIONES EJECUTADAS - NO mezclar con "Agrandar plantera"
REM (main_plantaciones.py) ni con "Plantaciones" (main_aceptar_plantaciones.py):
REM son tres flujos distintos sobre la MISMA solapa PLANTACIONES del Drive.
REM Wrapper para Windows Task Scheduler - corrida SEMANAL, lunes 09:00 ART.
REM Secuencia: preflight -> reset SAP -> main_reposiciones.py -> alerta.
REM Cada paso loguea a scheduler_reposiciones.log. Si preflight falla, aborta.
REM
REM Fue una corrida unica (177/177 el 10/08/2026) que se lanzaba a mano; pasa a
REM programada el 01/09/2026. Ojo con el buffer: son 30 min contra corte de raiz
REM (09:30) sobre la sesion SAP unica, y a ~1,4 min por caso eso alcanza para
REM ~10 filas. Si un lunes aparece un lote grande, se corre a mano con las
REM tareas que usan SAP pausadas. Ver ..\docs\decisiones.md.
REM ============================================================================

cd /d "C:\Users\GCBA\Desktop\claude\arbolado"

echo. >> scheduler_reposiciones.log
echo ============================================================ >> scheduler_reposiciones.log
echo [%date% %time%] Inicio corrida programada REPOSICIONES >> scheduler_reposiciones.log
echo ============================================================ >> scheduler_reposiciones.log

REM --- Control de horario: descartar corridas atrasadas (22/09/2026) ---
REM Es SEMANAL: el control tambien descarta el disparo que caiga otro dia.
REM El lunes de lote grande se corre a mano: set GCBA_CORRIDA_MANUAL=1
REM Centinela 97: si otra instancia tiene tomado el log, cmd SALTEA el comando
REM redirigido y ERRORLEVEL queda en 97 -> se aborta en vez de seguir (09/12/2026).
cmd /c exit /b 97
"C:\Windows\py.exe" "..\_alertas\control_horario.py" "Reposiciones ejecutadas" >> scheduler_reposiciones.log 2>&1
if %ERRORLEVEL% EQU 3 (
    echo [%date% %time%] ABORTADO - CORRIDA ATRASADA, no se ejecuta >> scheduler_reposiciones.log
    echo ============================================================ >> scheduler_reposiciones.log
    exit /b 0
)

REM --- Turno de SAP: una corrida de carga a la vez (04/12/2026) ---
REM Si otra carga esta usando la sesion unica de SAP, espera hasta 25 min;
REM si no se libera, no corre para no encimarse. Ver ..\_alertas\turno_sap.py
if %ERRORLEVEL% EQU 97 (
    echo [%date% %time%] ABORTADO - LOG OCUPADO por otra instancia de este flujo - dos disparos juntos - no se ejecuta >> scheduler_reposiciones.log
    exit /b 97
)
REM Centinela 97: si otra instancia tiene tomado el log, cmd SALTEA el comando
REM redirigido y ERRORLEVEL queda en 97 -> se aborta en vez de seguir (09/12/2026).
cmd /c exit /b 97
"C:\Windows\py.exe" "..\_alertas\turno_sap.py" "Reposiciones ejecutadas" >> scheduler_reposiciones.log 2>&1
if %ERRORLEVEL% EQU 6 (
    echo [%date% %time%] ABORTADO - SAP OCUPADO por otra corrida, no se ejecuta >> scheduler_reposiciones.log
    echo ============================================================ >> scheduler_reposiciones.log
    exit /b 6
)

REM --- Sheet: verificar que no le cambiaron los titulos (29/10/2026) ---
REM Va ANTES del preflight de SAP: el Drive no depende de la VPN, asi que el
REM aviso sale aunque SAP este caido. Ver ..\_alertas\verificar_sheet.py
if %ERRORLEVEL% EQU 97 (
    echo [%date% %time%] ABORTADO - LOG OCUPADO por otra instancia de este flujo - dos disparos juntos - no se ejecuta >> scheduler_reposiciones.log
    exit /b 97
)
"C:\Windows\py.exe" "..\_alertas\verificar_sheet.py" "Reposiciones ejecutadas" >> scheduler_reposiciones.log 2>&1
if %ERRORLEVEL% EQU 5 (
    echo [%date% %time%] ABORTADO - cambio el Sheet, no se ejecuta >> scheduler_reposiciones.log
    echo ============================================================ >> scheduler_reposiciones.log
    exit /b 5
)

REM --- Foto de lo que esta listo al arrancar (19/11/2026) ---
REM Al final, pendientes_sin_cargar.py avisa solo lo que ya estaba listo
REM aca: lo que completan en el Sheet mientras corre no es un caso trabado.
"C:\Windows\py.exe" "..\_alertas\pendientes_sin_cargar.py" "Reposiciones ejecutadas" --foto >> scheduler_reposiciones.log 2>&1

REM --- Paso 1: pre-flight check ---
echo. >> scheduler_reposiciones.log
echo [%date% %time%] PASO 1/3 - preflight check >> scheduler_reposiciones.log
cmd /c exit /b 97
"C:\Windows\py.exe" _preflight.py >> scheduler_reposiciones.log 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [%date% %time%] ABORTADO - preflight fallo con codigo %ERRORLEVEL% >> scheduler_reposiciones.log
    echo [%date% %time%] SAP no esta listo. Verificar VPN, SAP GUI y login. >> scheduler_reposiciones.log
    REM Sin _alertar.py: que no corrio lo avisa el watchdog, una vez (05/11/2026).
    REM Pero lo que quedo listo sin cargar si se avisa: decision del 29/10, reafirmada el 19/11.
    "C:\Windows\py.exe" "..\_alertas\pendientes_sin_cargar.py" "Reposiciones ejecutadas" --log scheduler_reposiciones.log >> scheduler_reposiciones.log 2>&1
    echo ============================================================ >> scheduler_reposiciones.log
    exit /b %ERRORLEVEL%
)

REM --- Paso 2: reset SAP a menu principal ---
echo. >> scheduler_reposiciones.log
echo [%date% %time%] PASO 2/3 - reset SAP a menu principal >> scheduler_reposiciones.log
"C:\Windows\py.exe" _reset_sap.py >> scheduler_reposiciones.log 2>&1

REM --- Paso 3: main_reposiciones.py ---
echo. >> scheduler_reposiciones.log
echo [%date% %time%] PASO 3/3 - main_reposiciones.py >> scheduler_reposiciones.log
"C:\Windows\py.exe" main_reposiciones.py >> scheduler_reposiciones.log 2>&1
set MAIN_EXIT=%ERRORLEVEL%
echo [%date% %time%] main_reposiciones.py exit=%MAIN_EXIT% >> scheduler_reposiciones.log

echo. >> scheduler_reposiciones.log
echo [%date% %time%] Fin corrida programada REPOSICIONES (exit=%MAIN_EXIT%) >> scheduler_reposiciones.log

REM --- Reset final: deja SAP en Easy Access para que el keepalive lo mantenga vivo ---
echo. >> scheduler_reposiciones.log
echo [%date% %time%] Reset final SAP a menu principal >> scheduler_reposiciones.log
"C:\Windows\py.exe" _reset_sap.py >> scheduler_reposiciones.log 2>&1

REM --- Alerta final: deja archivo en Escritorio + popup si hubo errores ---
"C:\Windows\py.exe" _alertar.py --log scheduler_reposiciones.log --flujo reposiciones >> scheduler_reposiciones.log 2>&1
"C:\Windows\py.exe" "..\_alertas\pendientes_sin_cargar.py" "Reposiciones ejecutadas" --log scheduler_reposiciones.log >> scheduler_reposiciones.log 2>&1

echo ============================================================ >> scheduler_reposiciones.log
