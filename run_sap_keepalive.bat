@echo off
REM ============================================================================
REM Wrapper para Task Scheduler — keep-alive de la sesion SAP.
REM Arranca al iniciar sesion de Windows y se queda corriendo todo el dia.
REM Cada 7 min hace un ping inofensivo a SAP si esta en el menu principal.
REM Si SAP no esta abierto o esta en una transaccion, NO toca nada.
REM ============================================================================

cd /d "C:\Users\GCBA\Desktop\claude\arbolado"

"C:\Windows\py.exe" _sap_keepalive.py
