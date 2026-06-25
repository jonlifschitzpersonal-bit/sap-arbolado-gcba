@echo off
REM Wrapper para Windows Task Scheduler - reporte diario consolidado.
REM NO toca SAP: solo lee historiales/logs y genera el PDF consolidado en
REM C:\Users\GCBA\Desktop\claude\reportes\reporte_consolidado_YYYY-MM-DD.pdf
REM Programado todos los dias a las 17:30 (tarea ArboladoGCBA_ReporteDiario).

cd /d "C:\Users\GCBA\Desktop\claude\arbolado"

echo. >> scheduler_reporte.log
echo ============================================================ >> scheduler_reporte.log
echo [%date% %time%] Inicio reporte diario consolidado >> scheduler_reporte.log
echo ============================================================ >> scheduler_reporte.log

"C:\Windows\py.exe" generar_reporte_diario.py >> scheduler_reporte.log 2>&1
set REP_EXIT=%ERRORLEVEL%

echo [%date% %time%] generar_reporte_diario.py exit=%REP_EXIT% >> scheduler_reporte.log
echo ============================================================ >> scheduler_reporte.log
exit /b %REP_EXIT%
