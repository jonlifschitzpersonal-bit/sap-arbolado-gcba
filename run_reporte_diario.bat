@echo off
REM Wrapper para Windows Task Scheduler - reporte diario consolidado.
REM NO toca SAP: solo lee historiales/logs y genera el PDF consolidado en
REM C:\Users\GCBA\Desktop\claude\reportes\reporte_consolidado_YYYY-MM-DD.pdf
REM Programado todos los dias a las 19:30 (tarea ArboladoGCBA_ReporteDiario; 17:30 hasta el
REM 15/12/2026, se movio para incluir la bajada de reclamos de las 19:00).

cd /d "C:\Users\GCBA\Desktop\claude\arbolado"

echo. >> scheduler_reporte.log
echo ============================================================ >> scheduler_reporte.log
echo [%date% %time%] Inicio reporte diario consolidado >> scheduler_reporte.log
echo ============================================================ >> scheduler_reporte.log

"C:\Windows\py.exe" generar_reporte_diario.py >> scheduler_reporte.log 2>&1
set REP_EXIT=%ERRORLEVEL%

echo [%date% %time%] generar_reporte_diario.py exit=%REP_EXIT% >> scheduler_reporte.log
echo ============================================================ >> scheduler_reporte.log

REM --- Dashboard online (01/12/2026): genera dist\ y lo publica en Vercel. ---
REM Va con LOG PROPIO a proposito: el watchdog lee el primer ".py exit=" y las
REM palabras de aborto de scheduler_reporte.log, y el dashboard no tiene que
REM poder contaminar ese chequeo. Tampoco cambia REP_EXIT: si el dashboard
REM falla, el reporte diario salio igual (publicar.py avisa por Telegram).
set DASH_LOG=C:\Users\GCBA\Desktop\claude\dashboard\scheduler_dashboard.log
echo [%date% %time%] Inicio dashboard >> "%DASH_LOG%"
"C:\Windows\py.exe" "C:\Users\GCBA\Desktop\claude\dashboard\publicar.py" --generar >> "%DASH_LOG%" 2>&1
echo [%date% %time%] dashboard publicar.py exit=%ERRORLEVEL% >> "%DASH_LOG%"

exit /b %REP_EXIT%
