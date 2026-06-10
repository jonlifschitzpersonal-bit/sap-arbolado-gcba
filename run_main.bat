@echo off
REM Wrapper para Windows Task Scheduler � corrida diaria Lun-Vie 13:00 ART
REM Secuencia: preflight -> reset SAP -> main.py (puntuales) -> cancelar denegados
REM Cada paso loguea a scheduler.log. Si preflight falla, aborta sin tocar nada.

cd /d "C:\Users\GCBA\Desktop\claude\arbolado"

echo. >> scheduler.log
echo ============================================================ >> scheduler.log
echo [%date% %time%] Inicio corrida programada >> scheduler.log
echo ============================================================ >> scheduler.log

REM --- Paso 0: backup del Sheet (ANTES de tocar nada) ---
REM No fatal: si el backup falla, la corrida sigue igual. Captura el estado
REM "antes de" para poder volver hacia atras si la corrida rompe algo.
echo. >> scheduler.log
echo [%date% %time%] PASO 0/4 - backup del Sheet (local + git operativo) >> scheduler.log
"C:\Windows\py.exe" _backup_sheet.py >> scheduler.log 2>&1

REM --- Paso 1: pre-flight check ---
echo. >> scheduler.log
echo [%date% %time%] PASO 1/4 � preflight check >> scheduler.log
"C:\Windows\py.exe" _preflight.py >> scheduler.log 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [%date% %time%] ABORTADO � preflight fallo con codigo %ERRORLEVEL% >> scheduler.log
    echo [%date% %time%] SAP no esta listo. Verificar VPN, SAP GUI y login. >> scheduler.log
    "C:\Windows\py.exe" _alertar.py --log scheduler.log --flujo puntuales >> scheduler.log 2>&1
    echo ============================================================ >> scheduler.log
    exit /b %ERRORLEVEL%
)

REM --- Paso 2: reset SAP a menu principal ---
echo. >> scheduler.log
echo [%date% %time%] PASO 2/4 � reset SAP a menu principal >> scheduler.log
"C:\Windows\py.exe" _reset_sap.py >> scheduler.log 2>&1

REM --- Paso 3: main.py (puntuales INIC -> ARRE + ARME) ---
echo. >> scheduler.log
echo [%date% %time%] PASO 3/4 � main.py (puntuales) >> scheduler.log
"C:\Windows\py.exe" main.py >> scheduler.log 2>&1
set MAIN_EXIT=%ERRORLEVEL%
echo [%date% %time%] main.py exit=%MAIN_EXIT% >> scheduler.log

REM --- Paso 4: reset SAP otra vez + cancelar denegados ---
echo. >> scheduler.log
echo [%date% %time%] PASO 4/4 � reset SAP + _cancelar_denegados.py >> scheduler.log
"C:\Windows\py.exe" _reset_sap.py >> scheduler.log 2>&1
"C:\Windows\py.exe" _cancelar_denegados.py >> scheduler.log 2>&1
set CANC_EXIT=%ERRORLEVEL%
echo [%date% %time%] _cancelar_denegados.py exit=%CANC_EXIT% >> scheduler.log

echo. >> scheduler.log
echo [%date% %time%] Fin corrida programada (main=%MAIN_EXIT% cancelados=%CANC_EXIT%) >> scheduler.log

REM --- Reset final: garantiza que SAP queda en Easy Access para que el keepalive lo mantenga vivo ---
echo. >> scheduler.log
echo [%date% %time%] Reset final SAP a menu principal >> scheduler.log
"C:\Windows\py.exe" _reset_sap.py >> scheduler.log 2>&1

REM --- Alerta final: deja archivo en Escritorio + popup si hubo errores ---
"C:\Windows\py.exe" _alertar.py --log scheduler.log --flujo puntuales >> scheduler.log 2>&1

echo ============================================================ >> scheduler.log
