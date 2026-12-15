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

REM --- Dashboard online: publicacion SUSPENDIDA desde el 15/12/2026 (Jonathan: por
REM ahora no se usa). La ultima version publicada queda en Vercel tal cual. Para
REM volver a publicarlo todos los dias, agregar aca, con su log propio:
REM   "C:\Windows\py.exe" "C:\Users\GCBA\Desktop\claude\dashboard\publicar.py" --generar
REM   >> "C:\Users\GCBA\Desktop\claude\dashboard\scheduler_dashboard.log" 2>&1
REM (ver ..\dashboard\README.md, "Como corre").
exit /b %REP_EXIT%
