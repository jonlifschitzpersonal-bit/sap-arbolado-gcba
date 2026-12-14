@echo off
REM Wrapper para Windows Task Scheduler � corrida diaria Lun-Vie 13:00 ART
REM Secuencia: preflight -> reset SAP -> main.py (puntuales) -> completar posiciones
REM             faltantes -> cancelar denegados
REM Cada paso loguea a scheduler.log. Si preflight falla, aborta sin tocar nada.

cd /d "C:\Users\GCBA\Desktop\claude\arbolado"

echo. >> scheduler.log
echo ============================================================ >> scheduler.log
echo [%date% %time%] Inicio corrida programada >> scheduler.log
echo ============================================================ >> scheduler.log

REM --- Control de horario: descartar corridas atrasadas (22/09/2026) ---
REM Con StartWhenAvailable, un trigger vencido se dispara al prender la maquina
REM y se encima con los otros flujos sobre la sesion SAP unica (el 22/09 las 5
REM tareas del lunes arrancaron juntas 08:11 y a las 08:20 se cayo el SAP GUI).
REM Lo pendiente lo toma la proxima corrida del flujo.
REM A mano: set GCBA_CORRIDA_MANUAL=1
REM Centinela 97: si otra instancia tiene tomado el log, cmd SALTEA el comando
REM redirigido y ERRORLEVEL queda en 97 -> se aborta en vez de seguir (09/12/2026).
cmd /c exit /b 97
"C:\Windows\py.exe" "..\_alertas\control_horario.py" "Puntuales" >> scheduler.log 2>&1
if %ERRORLEVEL% EQU 3 (
    echo [%date% %time%] ABORTADO - CORRIDA ATRASADA, no se ejecuta >> scheduler.log
    echo ============================================================ >> scheduler.log
    exit /b 0
)

REM --- Turno de SAP: una corrida de carga a la vez (04/12/2026) ---
REM Si otra carga esta usando la sesion unica de SAP, espera hasta 25 min;
REM si no se libera, no corre para no encimarse. Ver ..\_alertas\turno_sap.py
if %ERRORLEVEL% EQU 97 (
    echo [%date% %time%] ABORTADO - LOG OCUPADO por otra instancia de este flujo - dos disparos juntos - no se ejecuta >> scheduler.log
    exit /b 97
)
REM Centinela 97: si otra instancia tiene tomado el log, cmd SALTEA el comando
REM redirigido y ERRORLEVEL queda en 97 -> se aborta en vez de seguir (09/12/2026).
cmd /c exit /b 97
"C:\Windows\py.exe" "..\_alertas\turno_sap.py" "Puntuales" >> scheduler.log 2>&1
if %ERRORLEVEL% EQU 6 (
    echo [%date% %time%] ABORTADO - SAP OCUPADO por otra corrida, no se ejecuta >> scheduler.log
    echo ============================================================ >> scheduler.log
    exit /b 6
)

REM --- Sheet: verificar que no le cambiaron los titulos (29/10/2026) ---
REM Va ANTES del preflight de SAP: el Drive no depende de la VPN, asi que el
REM aviso sale aunque SAP este caido. Ver ..\_alertas\verificar_sheet.py
if %ERRORLEVEL% EQU 97 (
    echo [%date% %time%] ABORTADO - LOG OCUPADO por otra instancia de este flujo - dos disparos juntos - no se ejecuta >> scheduler.log
    exit /b 97
)
"C:\Windows\py.exe" "..\_alertas\verificar_sheet.py" "Puntuales" >> scheduler.log 2>&1
if %ERRORLEVEL% EQU 5 (
    echo [%date% %time%] ABORTADO - cambio el Sheet, no se ejecuta >> scheduler.log
    echo ============================================================ >> scheduler.log
    exit /b 5
)

REM --- Foto de lo que esta listo al arrancar (19/11/2026) ---
REM Al final, pendientes_sin_cargar.py avisa solo lo que ya estaba listo
REM aca: lo que completan en el Sheet mientras corre no es un caso trabado.
"C:\Windows\py.exe" "..\_alertas\pendientes_sin_cargar.py" "Puntuales" --foto >> scheduler.log 2>&1

REM --- Paso 0: backup del Sheet (ANTES de tocar nada) ---
REM No fatal: si el backup falla, la corrida sigue igual. Captura el estado
REM "antes de" para poder volver hacia atras si la corrida rompe algo.
echo. >> scheduler.log
echo [%date% %time%] PASO 0/5 - backup del Sheet (local + git operativo) >> scheduler.log
"C:\Windows\py.exe" _backup_sheet.py >> scheduler.log 2>&1

REM --- Paso 1: pre-flight check ---
echo. >> scheduler.log
echo [%date% %time%] PASO 1/5 � preflight check >> scheduler.log
cmd /c exit /b 97
"C:\Windows\py.exe" _preflight.py >> scheduler.log 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [%date% %time%] ABORTADO � preflight fallo con codigo %ERRORLEVEL% >> scheduler.log
    echo [%date% %time%] SAP no esta listo. Verificar VPN, SAP GUI y login. >> scheduler.log
    REM Sin _alertar.py: que no corrio lo avisa el watchdog, una vez (05/11/2026).
    REM Pero lo que quedo listo sin cargar si se avisa: decision del 29/10, reafirmada el 19/11.
    "C:\Windows\py.exe" "..\_alertas\pendientes_sin_cargar.py" "Puntuales" --log scheduler.log >> scheduler.log 2>&1
    echo ============================================================ >> scheduler.log
    exit /b %ERRORLEVEL%
)

REM --- Paso 2: reset SAP a menu principal ---
echo. >> scheduler.log
echo [%date% %time%] PASO 2/5 � reset SAP a menu principal >> scheduler.log
"C:\Windows\py.exe" _reset_sap.py >> scheduler.log 2>&1

REM --- Paso 3: main.py (puntuales INIC -> ARRE + ARME) ---
echo. >> scheduler.log
echo [%date% %time%] PASO 3/5 � main.py (puntuales) >> scheduler.log
"C:\Windows\py.exe" main.py >> scheduler.log 2>&1
set MAIN_EXIT=%ERRORLEVEL%
echo [%date% %time%] main.py exit=%MAIN_EXIT% >> scheduler.log

REM --- Paso 3b: puntuales SIN aviso (fenomeno del Nino, 24/11/2026) ---
REM Misma solapa PUNTUALES, filas sin aviso con el mes de liquidacion (col T) en
REM curso: ARRE por IW31 + ARME aceptado. Corre siempre que corre puntuales
REM (pedido de Jonathan). Su salida va a puntuales_sin_aviso.log y NO a este log:
REM sus WARNING de filas huerfanas no son de puntuales. Aca queda el exit, y
REM _alertar.py avisa si es distinto de 0. No fatal: no corta la corrida.
echo. >> scheduler.log
echo [%date% %time%] PASO 3b/5 - reset SAP + main_puntuales_sin_aviso.py >> scheduler.log
"C:\Windows\py.exe" _reset_sap.py >> scheduler.log 2>&1
"C:\Windows\py.exe" main_puntuales_sin_aviso.py > nul 2>&1
set SINAV_EXIT=%ERRORLEVEL%
echo [%date% %time%] main_puntuales_sin_aviso.py exit=%SINAV_EXIT% >> scheduler.log

REM --- Paso 3c: puntuales ACEPTADOS (videollamada del 14/12/2026) ---
REM Misma solapa PUNTUALES, filas CON aviso y con el mes de liquidacion (col T)
REM en curso o el anterior: la orden se crea y se acepta en el mismo paso
REM (ARME en ACEP, col E = REOK). main.py ya no toma esas filas: el reparto es
REM drive_client.aviso_se_acepta. Log propio (puntuales_aceptados.log); aca
REM queda el exit y _alertar.py avisa si es distinto de 0. No fatal.
echo. >> scheduler.log
echo [%date% %time%] PASO 3c/5 - reset SAP + main_puntuales_aceptados.py >> scheduler.log
"C:\Windows\py.exe" _reset_sap.py >> scheduler.log 2>&1
"C:\Windows\py.exe" main_puntuales_aceptados.py > nul 2>&1
set ACEP_EXIT=%ERRORLEVEL%
echo [%date% %time%] main_puntuales_aceptados.py exit=%ACEP_EXIT% >> scheduler.log

REM --- Paso 4: completar posiciones que le faltan a una orden ya creada ---
REM Las filas de 2a/3a posicion que quedaron fuera de su orden. Paso APARTE de
REM main.py a proposito: modifica ordenes que YA existen (lo unico del flujo que
REM lo hace), asi que si falla no arrastra la carga de ordenes nuevas. Se apoya
REM en el color de fondo del Sheet para no tocar filas ya resueltas, verifica
REM releyendo antes de escribir al Drive y NO toca ordenes fuera de EJEC.
REM No fatal: su exit no corta la corrida.
echo. >> scheduler.log
echo [%date% %time%] PASO 4/5 - reset SAP + _completar_ordenes.py >> scheduler.log
"C:\Windows\py.exe" _reset_sap.py >> scheduler.log 2>&1
"C:\Windows\py.exe" _completar_ordenes.py >> scheduler.log 2>&1
set COMP_EXIT=%ERRORLEVEL%
echo [%date% %time%] _completar_ordenes.py exit=%COMP_EXIT% >> scheduler.log

REM --- Paso 5: reset SAP otra vez + cancelar denegados ---
echo. >> scheduler.log
echo [%date% %time%] PASO 5/5 � reset SAP + _cancelar_denegados.py >> scheduler.log
"C:\Windows\py.exe" _reset_sap.py >> scheduler.log 2>&1
"C:\Windows\py.exe" _cancelar_denegados.py >> scheduler.log 2>&1
set CANC_EXIT=%ERRORLEVEL%
echo [%date% %time%] _cancelar_denegados.py exit=%CANC_EXIT% >> scheduler.log

echo. >> scheduler.log
echo [%date% %time%] Fin corrida programada (main=%MAIN_EXIT% sin_aviso=%SINAV_EXIT% aceptados=%ACEP_EXIT% completar=%COMP_EXIT% cancelados=%CANC_EXIT%) >> scheduler.log

REM --- Reset final: garantiza que SAP queda en Easy Access para que el keepalive lo mantenga vivo ---
echo. >> scheduler.log
echo [%date% %time%] Reset final SAP a menu principal >> scheduler.log
"C:\Windows\py.exe" _reset_sap.py >> scheduler.log 2>&1

REM --- Alerta final: deja archivo en Escritorio + popup si hubo errores ---
"C:\Windows\py.exe" _alertar.py --log scheduler.log --flujo puntuales >> scheduler.log 2>&1
"C:\Windows\py.exe" "..\_alertas\pendientes_sin_cargar.py" "Puntuales" --log scheduler.log >> scheduler.log 2>&1

echo ============================================================ >> scheduler.log
