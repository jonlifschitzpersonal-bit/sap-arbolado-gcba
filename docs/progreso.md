# Progreso del Proyecto — GCBA Arbolado Público

## Historial de sesiones

### Sesión 1 — 28/05/2026
**Relevamiento completo del proceso + documentación**
- Videollamada de relevamiento con el cliente (Guido), transcripción completa analizada
- Mapeadas todas las columnas del Drive y su función
- Documentado el flujo completo IW22 + IW36 con todos los valores de campos SAP
- Resueltas 7 preguntas al cliente sobre estados SAP, formatos, múltiples posiciones
- Generado PDF para aprobación del cliente (`Plan_Automatizacion_Arbolado_Puntuales.pdf`)
- Generado documento técnico exportable (`Flujo_Completo_Arbolado_Puntuales.pdf` y `.md`)
- Creada estructura de docs del proyecto

### Sesión 3 — 29/05/2026
**Fix bug main.py + primer testing en vivo contra SAP de producción**
- Corregido bug: `procesar_iw22` retorna tupla `(numero_orden, titulo_con_ppu)` pero `main.py` la asignaba a una sola variable
- Fix: `numero_orden, titulo_con_ppu = procesar_iw22(aviso)` + eliminada línea que pisaba el título con valor hardcodeado
- Creados helpers `sap_inspector.py` (vuelca IDs de la pantalla actual) y `sap_calibrar.py` (navega a un checkpoint y vuelca IDs)
- Mapeados IDs reales del menú IW22: guardar = `mbar/menu[0]/menu[7]`; menú Orden>Crear>Directo = `mbar/menu[0]/menu[10]/menu[0]/menu[0]`
- **Hallazgo clave**: crear la orden con el MENÚ Orden>Crear>Directo dispara la lógica "Asignar orden" y falla con "Defecto en insp.status". La forma correcta es el ÍCONO al lado del campo Orden: `wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/btnXICON_ORDER`. Código ya corregido para usar el ícono.
- **Hallazgo**: un solo Enter alcanza para entrar al detalle del aviso (el script hacía 2). Corregido.
- **DESTRABADO (respuesta de Guido)**: el aviso debe avanzar de estado **INIC → PLAN → VERI** antes de crear la orden. Guido además ajustó algo en SAP para que no pida el campo Riesgo (solapa Criticidad). Código actualizado para avanzar estados.
- Creada referencia técnica `docs/ids-sap-calibrados.md` con todos los IDs reales.
- Creado `docs/transcripcion-videollamada-guido.md` (transcripción + aclaraciones posteriores). Agregado a CLAUDE.md como fuente de verdad del proceso.
- **Orden de prueba CREADA en producción** sobre S00449390/26 (con OK del cliente). Calibrados en vivo: popup clase de orden (ARRE/C14-0001), pantalla de orden (Cl.actv PM, fechas), pestaña Oper + tabla de operaciones (KTSCH=clave, ARBEI=duración).
- **Hallazgo**: el nodo `ssubSUB_LEVEL` cambia de número según la pestaña activa (1100 en Datos cab., 1107 en Oper). Para saltar entre pestañas hay que localizar el tabstrip dinámicamente (pendiente en sap_client.py).
- **Ampliación calibrada (campos)**: es una pantalla "Datos de usuario" por operación (botón "Ampliación" inferior, NO la pestaña de cabecera). Especie=`AFVGD-USR00`, Altura Copa/poda=`AFVGD-USR05`, clave campo=`AFVGD-SLWID` (ARB-DG precargado). Código actualizado.
- **Validado en vivo**: la clave U va en la operación 0010 precargada, la V en 0020. Al cargar clave en 0010 aparece popup "Tomar texto estándar" (se eligió "No"; confirmar con Guido la opción correcta).
- **Pendiente de calibrar**: ID del botón "Ampliación" inferior + selección de fila de operación (para abrir Ampliación por script); Emplazamiento (MM/AAAA); estados VERI/PROG de la orden; lectura del nº de orden; IW36 completo.
- La orden de prueba quedó SIN guardar (no se persistió). Para que Guido verifique una orden completa falta terminar emplazamiento + estados + guardar + IW36.

### Sesión 2 — 29/05/2026
**Setup del entorno + código completo + dry-run exitoso + mapeo de IDs SAP**

### Sesión 2 — 29/05/2026
**Setup del entorno + código completo + dry-run exitoso + mapeo de IDs SAP**
- Cliente aprobó el PDF del plan
- Instalado Python 3.11.9 en la compu con SAP (via winget)
- Instaladas todas las dependencias: gspread, google-auth, pyautogui, python-dotenv, pywin32
- Desarrollados los tres módulos: `drive_client.py`, `sap_client.py`, `main.py`
- Creados `requirements.txt` y `.env`
- Configurado Google Drive API: `credentials.json` en carpeta, planilla compartida con service account
- Nombre real de planilla: `Seguimiento Arbolado 2026` / solapa: `PUNTUALES` (ambos con mayúsculas)
- **Dry-run exitoso**: 141 avisos INIC detectados y listados correctamente
- Confirmado SAP GUI Scripting API habilitada con conexión activa
- Reescrito `sap_client.py` completo usando SAP Scripting API (win32com) — sin pyautogui
- Mapeados IDs SAP reales en IW22:
  - Campo aviso (acceso): `wnd[0]/usr/ctxtRIWO00-QMNUM`
  - Título: `wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/subNOTIF_TYPE:SAPLIQS0:1051/txtVIQMEL-QMTXT`
  - Botón status usuario: `wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/btnANWENDERSTATUS`
  - Campo orden generada: `wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/txtVIQMEL-AUFNR`
- Pendiente respuesta de Guido sobre avisos con múltiples números en col B
- Pendiente: test con aviso real para calibrar IDs de popups (Crear orden, Oper, Ampliación, Emplazamiento, IW36)

---

## Estado actual

| Área | Estado |
|---|---|
| Relevamiento del proceso | ✅ Completo |
| Documentación del flujo | ✅ Completo |
| PDF para cliente | ✅ Generado |
| Aprobación del cliente | ✅ Aprobado (29/05/2026) |
| Acuerdos económicos | ⏳ Pendiente |
| Python + dependencias instalados | ✅ Listo |
| Google Drive API configurada | ✅ Listo |
| `drive_client.py` | ✅ Escrito y verificado (dry-run OK) |
| `main.py` | ✅ Escrito |
| `sap_client.py` | ✅ Reescrito con SAP Scripting API |
| IDs SAP — pantalla principal IW22 | ✅ Mapeados |
| IDs SAP — popups y orden (Oper, Ampliación, etc.) | ⏳ Calibrar en testing |
| IDs SAP — IW36 | ⏳ Calibrar en testing |
| Testing con aviso real | ⏳ Pendiente |
| Clarificar avisos con múltiples números en col B | ⏳ Esperando respuesta de Guido |
| Scheduler 8:30 AM | ⏳ Pendiente |
| Validación en producción | ⏳ Pendiente |

---

## Pendientes

| Tarea | Responsable | Estado |
|---|---|---|
| Confirmar acuerdos económicos (setup + mensual) | Jonathan + Cliente | ⏳ Pendiente |
| Respuesta de Guido sobre avisos con múltiples números en col B | Guido | ⏳ Esperando |
| Test con aviso real (fila 19: S00449390/26) — calibrar IDs de popups | Jonathan + Cliente | ⏳ Pendiente |
| Configurar scheduler 8:30 AM | Jonathan | ⏳ Pendiente |
| Validación final en producción | Jonathan + Cliente | ⏳ Pendiente |
