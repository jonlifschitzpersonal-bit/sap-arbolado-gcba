# Próximos Pasos — GCBA Arbolado Público

Tareas concretas para dejar el proyecto operativo. En orden de prioridad.

---

## 1. ~~Cliente aprueba el PDF del plan~~ ✅
Completado el 29/05/2026.

---

## 2. ~~Confirmar acuerdos económicos~~ ⏳
**Responsable: Jonathan + Cliente**

- [ ] Setup: $ _____ USD
- [ ] Mensual: $ _____ USD/mes

---

## 3. ~~Setup del entorno en la compu con SAP~~ ✅
Completado el 29/05/2026.

- [x] Python 3.11.9 instalado (via winget)
- [x] Dependencias instaladas: `gspread`, `google-auth`, `pyautogui`, `python-dotenv`, `pywin32`

---

## 4. ~~Configurar acceso a Google Drive API~~ ✅
Completado el 29/05/2026.

- [x] `credentials.json` en la carpeta del proyecto
- [x] Planilla compartida con la cuenta de servicio (rol Editor)
- [x] Conexión verificada: dry-run detecta 141 avisos INIC correctamente

---

## 5. ~~Desarrollar script de automatización~~ ✅ (parcial)

- [x] `drive_client.py`: lee PUNTUALES, filtra INIC, agrupa por aviso, escribe resultados
- [x] `main.py`: orquestador con logging, modo `--dry-run` y `--aviso`
- [x] Bug corregido: `procesar_iw22` retorna tupla, `main.py` ya la desempaqueta correctamente
- [x] `sap_client.py`: reescrito con SAP Scripting API (win32com)
- [x] IDs SAP mapeados para pantalla principal de IW22
- [ ] IDs de popups internos (Crear orden, Oper, Ampliación, Emplazamiento) — calibrar en testing
- [ ] IDs de IW36 — calibrar en testing

---

## 6. Testing end-to-end ✅
**Responsable: Jonathan + Cliente**

- [x] **IW22 + IW36 + Drive completos** en avisos frescos. Última corrida buena: S00617678 → orden **408327425** + ARME **408327426** (con `LIB`). Validado por Guido en SAP.
- [x] Verificado en Drive: cols C/D/E se actualizan.
- [x] **Cl.actv.PM ARME = PPU** (Guido confirmó). El problema previo era el popup "Tomar texto estándar" mal manejado.
- [x] **Popup "Tomar texto estándar" = Sí** (Guido). Aplicado en `_manejar_popup_texto_estandar`.
- [x] **Emplazamiento** `ILOA-EQFNR` + `MM/AAAA` confirmados.
- [x] **Duración** va en columna "Duración" (`DAUNO[13]`), no en "Trabajo" (`ARBEI[10]`). Aplicado y verificado por Guido.
- [x] **Liberación ARME** ahora usa menú `Orden > Liberar` (`mbar/menu[0]/menu[9]/menu[1]`) — F8 daba "virtual key not enabled".

### Pendiente del cliente
- [ ] **Limpiar** órdenes/ARMEs/avisos de prueba en producción [Guido] — ver listas en sesiones 5, 6, 7 y 8.
- [ ] **Crear ARME a mano** para 3 avisos cuyas órdenes ARRE existen pero el script no pudo completar [Guido]:
  - S00449390/26 → orden 408327222
  - S00471024/26 → orden 408322185
  - S00527619/26 → orden 408326926
- [ ] **Mover S00599038/26** de la solapa "puntuales" a la solapa correcta del Drive (es un CDR, no un puntual) [Guido].
- [ ] **Cosmético**: en orden 408327580 borrar la fila fantasma 0040 (sin clave; viene de V vacía en el Drive) [Guido].

### Siguientes pruebas
- [x] **Primeras corridas masivas (29/05)**: 2 lotes de 10. 14 órdenes nuevas.
- [x] **Corrida masiva completa (30/05)**: 116/118 OK en 4h. 117 órdenes totales del día.
- [x] **Reparación de 35 órdenes multi-posición** que quedaron incompletas por bug de tildes — todas arregladas con `_completar_ordenes.py`.
- [ ] Corrida del primer día completo después del scheduler (validación real)

---

## 6b. Comportamiento ante errores ✅

- Si un aviso falla (cualquier excepción en SAP o Drive), el script **lo saltea y sigue con el siguiente**.
- Al final imprime un **resumen** con cuántos procesó correctamente y la lista de los que fallaron con el motivo.
- Los avisos fallidos quedan con estado `INIC` en el Drive (no se modifican) → se pueden reintentar.
- El log completo queda en `arbolado.log`.

## 6c. Negrita en Drive ✅

- Al escribir los resultados, los números de orden (col C) y ARME (col D) se marcan en **negrita** automáticamente para distinguirlos visualmente del resto de la planilla.

## 6d. Reporte PDF por día ✅

- Al final de cada corrida, `main.py` actualiza un **único PDF por día** en `reportes/reporte_YYYY-MM-DD.pdf`.
- Si en un mismo día se hacen varias corridas, todas se acumulan dentro del mismo PDF (cada una como una sección con su hora de inicio/fin, sus OK y sus errores). Mañana arranca un PDF nuevo.
- Persistencia en `reportes/historial_YYYY-MM-DD.json` — si el PDF se borra o se rompe, se regenera entero desde el JSON la próxima corrida.
- Implementado en `report_pdf.py` con `fpdf2`. Para el scheduler diario sirve como informe que se le puede mandar al equipo.

## 6e. Skip list de avisos ✅

- Archivo `skip_avisos.txt` en la raíz del proyecto. Un número de aviso por línea (soporta `#` para comentarios).
- `main.py` lo lee al inicio y filtra esos avisos antes de procesar.
- Útil cuando un aviso está en un estado raro en SAP (ej. `INIC` en el Drive pero ya `VERI`/`CANC`/colgado en SAP). Mientras Guido no lo arregle, va al skip.
- Para sacar un aviso del skip: borrar la línea o comentarla con `#`.

## 6f-ter. Reset defensivo de SAP entre avisos ✅

- **Problema histórico** (sesión 10 + primera corrida de sesión 11): cuando un aviso fallaba a mitad de flujo dejaba SAP en estado residual (sub-pantallas incompletas, popups colgados, status sin commitear). El siguiente aviso fallaba en cascada con mensajes raros tipo `'Antes de crear la orden debe guardar el aviso'` aunque el aviso en sí estuviera perfecto.
- **Defensa implementada** en `sap_client.py`: nuevo helper `_reset_a_menu_principal(session)` que manda `/n` + descarta popup `'Datos no grabados'`. Se invoca al inicio de `procesar_iw22`, antes de abrir IW22. Así **cada aviso arranca desde el menú principal limpio**, sin importar en qué estado quedó SAP por el aviso anterior.
- Costo: ~1 segundo por aviso. Beneficio: elimina toda la clase de bugs "aviso N falla por culpa de aviso N-1". Crítico para corridas masivas vía scheduler.
- Defensa secundaria que sigue activa: logging permanente de `sbar`/`wnd[1]` alrededor del click en `btnXICON_ORDER`. Si algo se cuela, el log muestra el mensaje real de SAP en lugar de la cascada de "control not found".

## 6f-bis. Auto-rellenado de claves U/V vacías ✅

- Si una fila del Drive llega con cols U (`clave_poda`) o V (`clave_retiro`) vacías, `drive_client.py` las completa **en memoria** según la regla confirmada por Guido (03/06/2026):
  - U siempre = `AR-PP01`.
  - V según condición: `aceptado` → `AR-RP01`, `segunda posicion` → `AR-RP02`, `tercera posicion` → `AR-RP03`, `denegado/otras` → `AR-RP01`.
- NO se modifica el Drive — solo se rellena el valor que se usa para cargar en SAP. Cada auto-rellenado se loguea con `[INFO]` para trazabilidad.
- Implementado con `DEFAULT_U` y `DEFAULT_V_POR_CONDICION` en `drive_client.py`.

## 6f. Filtro robusto de condición (sin tildes) ✅

- En `drive_client.py`, `ESTADOS_VALIDOS` se compara contra la condición del Drive **normalizada** (sin tildes, lower, espacios colapsados).
- Esto evita que filas con `"segunda posicion"` sin tilde (como vienen en el Drive) sean silenciosamente ignoradas.
- Bug detectado en sesión 8; daño colateral: 35 órdenes ARRE habían quedado con menos posiciones de las que correspondía. Reparadas con `_completar_ordenes.py`.

## 6g. Scripts auxiliares de mantenimiento

Todos arrancan con `_` para distinguirse del flujo principal. NO se usan en la corrida diaria del scheduler.

- `_inspect_avisos.py` — read-only: abre IW22 con una lista de avisos y reporta estado + orden vinculada + título.
- `_inspect_ordenes.py` — intento de listar ARMEs hijos vía IW39 (no anda por permisos del usuario).
- `_inspect_oper_iw32.py` — dump de la tabla Oper en IW32 (útil para calibrar IDs).
- `_audit_incompletas.py` — recorre el Drive y reporta órdenes ARRE con filas INIC del mismo aviso que no se cargaron (incompletas).
- `_reparar_avisos.py` — para avisos con orden ARRE ya creada pero sin ARME: crea solo el ARME y escribe al Drive. CASOS hardcodeados en el script.
- `_completar_ordenes.py` — para órdenes ARRE incompletas (detectadas con `_audit_incompletas.py`): abre IW32, agrega filas U/V faltantes + Ampliación, guarda. Flags: `--avisos N` para probar con pocos.
- `_reparar_408327409.py` — reparación puntual única (orden dañada por el bug del contador en sesión 8).
- `_cancelar_denegados.py` — cancela avisos con col O=denegado/cancelado en SAP (texto largo + INIC→PLAN→CANC) y marca col E=CANC en Drive. Flags: `--dry-run`, `--limit N`, `--aviso X`.

---

## 6h. Cancelación de avisos denegados ✅

- `_cancelar_denegados.py` gestiona las filas que `main.py` ignora (col O = "denegado…" o "cancelado…").
- **Calibrado y corrido en producción (sesión 9)**: 33/33 avisos cancelados sin errores.
- Flujo: IW22 → botón texto largo → escribir "el ejemplar no requiere intervención" → INIC→PLAN→CANC → grabar → Drive col E = CANC.
- **Trampa**: SAP abre el texto largo en editor Word por defecto. El script alterna automáticamente al editor de líneas vía `Pasar a > Cambiar editor` cada vez (el cambio no es persistente).
- **Uso**:
  - `py _cancelar_denegados.py --dry-run` para ver qué procesaría.
  - `py _cancelar_denegados.py --aviso S00XXXXX/26` para uno.
  - `py _cancelar_denegados.py` para todos los pendientes.
- Se corre **manualmente** (no forma parte del scheduler diario): el ritmo de denegados es bajo y conviene revisarlos antes de cancelarlos.

---

## 7. Configurar scheduler 8:30 AM
**Responsable: Jonathan**

- [ ] Crear tarea en Windows Task Scheduler
- [ ] Verificar que corra sin usuario logueado
- [ ] Definir comportamiento si VPN no está conectada

---

## 8. Validación en producción
**Responsable: Jonathan + Cliente**

- [ ] Monitorear logs durante 5 días hábiles
- [ ] Confirmar con el equipo que las órdenes en SAP son correctas
- [ ] Ajustar detalles que surjan
- [ ] Entrega formal y cierre
