# Progreso del Proyecto — GCBA Arbolado Público

## Historial de sesiones

### Sesión 5 — 29/05/2026
**IW22 completo de punta a punta + IW36 calibrado**
- **Hito:** IW22 corrió COMPLETO sin cortarse (orden `408327222`): aviso→estados→orden→fechas→Oper(claves U/V)→Ampliación→Emplazamiento→VERI/PROG→guardar.
- Causa raíz del bloqueo de Oper.: "Fecha en el pasado" es warning de barra de estado (consume 1 Enter; reconfirmar con otro). Fix `_confirmar_advertencias` + reintento del Select de Oper.
- Popup "Tomar texto estándar": botones `btnSPOP-OPTION1/2/CAN`; se elige "No" (confirmar con Guido).
- Ampliación: hay que MARCAR la fila (`getAbsoluteRow(idx).Selected=True`), no solo foco; luego `btnBTN_VGD5`.
- Emplazamiento: campo MM/AAAA = `ILOA-EQFNR` ("Campo clasif.").
- Estados de la orden: `btnBUTTON_STATUS` abre pantalla completa "Modificar status" con radios `radJ_STMAINT-ANWS[0,fila]` (NO popup). Reescrito `_fijar_status_orden`.
- Navegación de pestañas agnóstica al nivel (`_seleccionar_tab` prueba 1100/1107).
- IW36 calibrado: acceso (`ctxtAUFPAR-PM_AUFART`, `ctxtCAUFVD-MAUFNR`, `ctxtRC62C-REFNR`) + detalle (misma estructura SAPLCOIH que la orden; reusa KTEXT/ILART/INGPR/VAPLZ y `_fijar_status_orden`).
- **Pendiente:** aviso INIC fresco para validación limpia (el de prueba quedó usado/flaky); probar IW36 con guardado real (crea ARME en producción); confirmar con Guido los defaults. Ver `docs/sesiones/sesion-05_2026-05-29.md`.

### Sesión 4 — 29/05/2026
**Calibración Ampliación/Emplazamiento/estados orden + primer test end-to-end IW22**
- Extraídos IDs reales de los dumps (`_amp_dump.txt`, `_oper_dump.txt`, `_orden_dump.txt`) y aplicados a `sap_client.py`:
  - Botón Status de la ORDEN = `btnBUTTON_STATUS` (NO `btnANWENDERSTATUS`, que es el del aviso). Niveles 1100 (`subSUB_KOPF:SAPLCOIH:1102`) y 1107 (`...:1108`).
  - Botón Ampliación de la pestaña Oper. = `btnBTN_VGD5`.
  - Emplazamiento NO es por operación: es la pestaña `tabpILOA` de la orden, se hace UNA vez por orden.
  - Nº de orden = campo `txtCAUFVD-AUFNR` (leer ANTES de guardar; temporal `%00000000001`).
- Cambios de código: `_fijar_status_orden`, `_seleccionar_fila_oper`, `_abrir_ampliacion`, `_abrir_emplazamiento`, `_procesar_ampliacion_emplazamiento`, lectura del nº de orden, Enter+descarte de popup en `_completar_campos_orden`, `_descartar_popup_cambios` en `_ir_a_transaccion`.
- `sap_inspector.py` ahora **escribe el dump a archivo** (la consola se cerraba sin poder copiar). Uso: `py sap_inspector.py _salida.txt`.
- **Primer test `py main.py --aviso S00449390/26`**: Datos cab. quedó OK (título PPU, Cl.actv PM, fechas 01–31.05.2026, aviso vinculado). **Falló al escribir en tabla Oper.** (`control could not be found by id`): la pestaña Oper. no estaba activa porque faltaba validar Datos cab. con Enter → corregido (sin reprobar). Cayeron en cascada Ampliación/Emplaz/estados/lectura nº orden.
- **IW36 sin calibrar**: `StartTransaction("IW36")` abre "Crear Suborden: Acceso" con campos distintos a los del código (`ctxtCOIAB-*` no existen). Pendiente correr `py sap_inspector.py _iw36_dump.txt` en esa pantalla y reescribir `procesar_iw36`.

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
- ~~Pendiente respuesta de Guido sobre avisos con múltiples números en col B~~ **RESUELTO (29/05/2026)**: Guido vincula los avisos en SAP antes de cargar, así siempre llega un solo número por celda. No hay nada que manejar en el código.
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
| IDs SAP — orden (Oper, Ampliación, Emplaz, estados, nº orden) | ✅ Calibrados completos (Emplaz=ILOA-EQFNR; estados=pantalla Modificar status con radios) |
| IDs SAP — IW36 | ✅ Calibrados (acceso + detalle; reusa estructura de orden) |
| Testing con aviso real | ✅ IW22 corrió completo (orden 408327222); IW36 listo, falta correr con guardado |
| Clarificar avisos con múltiples números en col B | ✅ Resuelto — Guido los vincula en SAP, siempre llega un número por celda |
| Scheduler 8:30 AM | ⏳ Pendiente |
| Validación en producción | ⏳ Pendiente |

---

## Pendientes

| Tarea | Responsable | Estado |
|---|---|---|
| Confirmar acuerdos económicos (setup + mensual) | Jonathan + Cliente | ⏳ Pendiente |
| Avisos con múltiples números en col B | Guido | ✅ Resuelto |
| IW22 completo end-to-end (aviso→orden→Oper→Ampl→Emplaz→estados→guardar→Drive) | Jonathan | ✅ Funciona en avisos frescos |
| Calibrar campo MM/AAAA en pestaña Emplaz. (= `ILOA-EQFNR`) | Jonathan | ✅ Calibrado |
| Calibrar IW36 acceso + detalle | Jonathan | ✅ Calibrado (ARME se creó OK en 2 corridas) |
| IW36/ARME flaky: "Complete campos obligatorios" (Cl.actv.PM `PPU` → `'?'`) | Guido | ⏳ Pregunta enviada 29/05 — esperando |
| Confirmar popup "Tomar texto estándar" (Sí/No) y formato MM/AAAA | Guido | ⏳ Pregunta enviada 29/05 — esperando |
| Limpiar órdenes/ARMEs de prueba en producción (ver sesión 5) | Guido | ⏳ Pedido enviado 29/05 — esperando |
| Definir entorno de prueba/QA (cada corrida crea orden real) | Guido | ⏳ Pregunta enviada 29/05 — esperando |
| Configurar scheduler 8:30 AM | Jonathan | ⏳ Pendiente |
| Validación final en producción | Jonathan + Cliente | ⏳ Pendiente |
