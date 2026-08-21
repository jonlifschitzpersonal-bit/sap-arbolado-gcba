@echo off
REM Wrapper para Windows Task Scheduler - reporte MENSUAL del mes anterior.
REM NO toca SAP: solo lee historiales/logs y genera el PDF mensual en
REM C:\Users\GCBA\Desktop\claude\reportes\reporte_mensual_YYYY-MM.pdf
REM Programado TODOS LOS DIAS 08:00 (tarea ArboladoGCBA_ReporteMensual):
REM   sin argumentos => reporta el mes ANTERIOR (el 01/07 genera junio).
REM Corre con --si-falta: el dia 1 manda, y el resto del mes no hace nada.
REM Asi el reporte sale igual si el dia 1 la notebook estaba apagada.
REM Desde el 18/08/2026 tambien se manda por Telegram, no solo al disco.

cd /d "C:\Users\GCBA\Desktop\claude\arbolado"

echo. >> scheduler_reporte_mensual.log
echo ============================================================ >> scheduler_reporte_mensual.log
echo [%date% %time%] Inicio reporte mensual (mes anterior) >> scheduler_reporte_mensual.log
echo ============================================================ >> scheduler_reporte_mensual.log

"C:\Windows\py.exe" generar_reporte_mensual.py --si-falta >> scheduler_reporte_mensual.log 2>&1
set REP_EXIT=%ERRORLEVEL%

echo [%date% %time%] generar_reporte_mensual.py exit=%REP_EXIT% >> scheduler_reporte_mensual.log
echo ============================================================ >> scheduler_reporte_mensual.log
exit /b %REP_EXIT%
