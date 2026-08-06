# Próximos Pasos — GCBA Arbolado Público

> **Histórico. No refleja el estado actual.** Casi todo lo de este archivo está hecho (los
> ~~tachados~~). Lo que sigue abierto se consolidó en [`estado.md`](estado.md), que es el doc a
> mirar. Éste queda como registro de cómo se fue armando el proyecto.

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

## 11. Flujo EXTRACCIONES — pendiente de calibrar y de probar con caso real
**Responsable: Jonathan (cuando Guido avise) + Guido (cargar Drive)**

Codeado de punta a punta en sesión 17 (10/06/2026) clonando corte-raíz. Ver
`docs/flujo-extracciones.md` y `docs/sesiones/archivo/sesion-17_2026-06-10.md`.

### 11a. Esperar caso real ✅
- [x] **Guido avisó el 11/06/2026** que la fila 78 (aviso S00647762/26, criticidad
  `Bajo`) estaba lista. Dry-run confirmó **11 filas elegibles** para junio.

### 11b. Calibrar IDs de la solapa Criticidad (bloqueante) ✅
**Calibrado el 11/06/2026 contra el aviso S00647762/26.**

Resultado:
- Tab: `wnd[0]/usr/tabsTAB_GROUP_10/tabp10\TAB09`
- Combo: `cmbQMEL-ZZRIESGO` con keys literales `'Riesgo Bajo'`/`'Riesgo Medio'`/`'Riesgo Alto'`/`'Riesgo Extremo'`.
- IDs documentados en `docs/ids-sap-calibrados.md`.
- `sap_extracciones.py` actualizado: `ID_CRITICIDAD_TAB`, `ID_CRITICIDAD_CAMPO`, `CRITICIDAD_CODIGO_SAP`.
- Bug encontrado y corregido: una vez que el aviso queda en VERI con criticidad cargada, SAP marca el combo read-only. Fix: `_setear_criticidad` ahora es idempotente (lee el valor actual antes de escribir, comparación case-insensitive).

### 11b-old. (mantenido como referencia histórica)
**Solo se puede hacer cuando hay un aviso real abierto en IW22.**

Los IDs en `sap_extracciones.py` (`ID_CRITICIDAD_TAB_CANDIDATOS`,
`ID_CRITICIDAD_CAMPOS_CANDIDATOS`, `CRITICIDAD_CODIGO_SAP`) son **placeholders
tentativos**. Mientras no se calibren, `_setear_criticidad` aborta la fila
antes del Grabar (no deja avisos a medias).

Pasos para calibrar:
1. Abrir SAP, conectar VPN.
2. En IW22 abrir un aviso de extracción real (con col Q cargada en el Drive).
3. `py _dump_criticidad.py > _criticidad_dump.txt`
4. En el dump buscar:
   - El tab path real de "Criticidad" (probablemente `wnd[0]/usr/tabsTABSTRIP_TAB/tabpT\\??`).
   - El campo Riesgo (cmb o ctxt, con prefijo `VIQMEL-`).
   - Los entries del combo (key + label) para confirmar si SAP usa códigos
     numéricos o texto literal.
5. Reemplazar en `sap_extracciones.py`:
   - `ID_CRITICIDAD_TAB_CANDIDATOS` por el path único real.
   - `ID_CRITICIDAD_CAMPOS_CANDIDATOS` por el path único real.
   - `CRITICIDAD_CODIGO_SAP` con los keys reales (si difieren de los asumidos:
     `bajo=4, medio=3, alto=2, extremo=1`).
6. Actualizar `docs/ids-sap-calibrados.md` con los IDs nuevos.

### 11c. Probar end-to-end (después de calibrar) ✅
**Primera carga real OK el 11/06/2026** — fila 78 (aviso S00647762/26):
- ARRE **408334934** (título `CABRERA, JOSE A. 4741`)
- ARME **408334935** (título `CABRERA, JOSE A. 4741 EXT`)
- Drive fila 78: C=408334934, D=408334935, E=OPER
- Tiempo total ~2:50 min.

### 11c-2. Corrida masiva del resto de junio ✅ (8/10 — sesión 19, 11/06/2026)
- [x] **Corrida masiva** `py main_extracciones.py` (~18 min): **8/10 OK**. Filas
  cargadas: 73→408335138/139, 75→408335140/141, 79→408335142/143, 81→408335146/147,
  82→408335148/149, 83→408335152/153, 84→408335154/155, 86→408335157/159.
- [x] PDF acumulativo validado en `reportes/extracciones_reporte_2026-06-11.pdf`.
- [x] **Fix de robustez antes de correr**: defensa anti-desfase de filas (sesión 18)
  portada a `extracciones_drive.py` (`_localizar_fila_para_escribir`).
- [ ] **Fila 34 (S00582680/26)** — el aviso ya está OPER en SAP (orden previa) pero el
  Drive dice INIC. **Guido**: confirmar qué ARRE/ARME tiene y sincronizar el Drive a
  mano (el ARRE se lee del aviso en IW23; el ARME hija requiere búsqueda manual — IW39
  no anda con este usuario).
- [ ] **Fila 40 (S00581948/26)** — conflicto de criticidad: SAP=`Alto` vs Drive=`Extremo`,
  combo read-only en VERI. Es emergencia (SOS). **Guido/Ale**: decidir cuál vale. Si Alto
  → corregir col Q del Drive y re-correr (`--fila 40`). Si Extremo → tocar SAP a mano.
- [ ] **Filas 85 (S00667644/26) y 91** — incompletas en el Drive (especie/DAP/altura/
  criticidad vacías; la 91 además tiene col B=`sos` sin aviso válido). **Ale**: completar
  los datos para que entren al filtro.

### 11d. Script de cancelación de denegados — HECHO (sesión 35, 17/07/2026)
- [x] `_cancelar_denegados_extracciones.py` creado (solapa `EXTRACCIONES`, col L +
  col E == `INIC`). Reusa los helpers calibrados de `_cancelar_denegados.py`; NO
  fuerza grupo planif a ARP (extracciones no lo necesita — confirmado en vivo, ningún
  aviso disparó el popup de Prestaciones).
- [x] Wireado a `run_extracciones.bat` como paso 4/4 (corre 10:00 tras la carga).
- [x] Corrida masiva 17/07/2026: **18/18 avisos cancelados** (filas 91–129), todos
  verificados en `CANC` en SAP + Drive. Varios estaban en `VERI` en SAP con el Drive
  en `INIC` (desincronización) — el flujo lo detectó y fue directo a CANC.

### 11e. Programar en Task Scheduler (solo cuando Guido autorice)
- [ ] Elegir slot horario libre en el cronograma del Google Sheet `demo` /
  solapa `SAP` (chequear `_actualizar_cronograma_sheet.py` para no superponer
  con buffers de las 4 tareas existentes).
- [ ] Registrar tarea `ArboladoGCBA_Extracciones_Diaria` Lun-Vie con
  `Register-ScheduledTask` apuntando a `run_extracciones.bat`.
- [ ] Actualizar `_actualizar_cronograma_sheet.py` con la nueva entrada.
- [ ] Actualizar CLAUDE.md punto 15 (lista de tareas activas del scheduler).

---

## 12. PLANTACIONES — columnas por header + pendientes de datos (sesión 36, 17/07/2026)

**Contexto:** la corrida automática del 17/07 falló **24/24** porque insertaron columnas
nuevas en la solapa PLANTACIONES y el bloque de Oper se corrió +1 → el código leía por índice
fijo la columna equivocada y SAP tiraba `Entrada sólo en la forma _.__~,_`.

### 12a. Fix — resolución por header ✅ (sesión 36)
- [x] `plantaciones_client.resolver_columnas` + `ColsPlant` + `ColumnasError` (patrón del
  vecino espacios verdes). Campos directos por nombre de header; claves de Oper por
  **adyacencia** a `Cant`/`Cantidad` (el header "Clave Modelo" está repetido 3x).
- [x] `escribir_resultado` escribe por columnas resueltas, no D/E/F fijos.
- [x] `_cargar_skip` soporta comentarios inline.
- [x] Cargadas 13/13 filas limpias (órdenes 408350934–408350982).

### 12b. Pendiente Guido/Ale — corregir filas rotas en el Drive
- [ ] **fila 502**: col C trae dos avisos (`S00581029/26 S00534806/26`) → vincularlos en SAP
  y dejar uno solo (igual que fila 479 de aceptar plantaciones).
- [ ] **filas 843–852**: col C = `Aperturas Sharon` (texto, no un aviso) → limpiar col C o
  pasarlas a Caso A.
- [ ] Al corregirlas, **sacarlas de `skip_plantaciones.txt`**.

### 12c. Pendiente Guido — columnas de Oper nuevas
- [ ] Confirmar si `M2 AR-RV35` (AD) y `m lineal (AR-RV37)` (AE) son operaciones a cargar.
  Hoy el flujo carga solo las 2 claves de siempre (Cant/Clave + Cantidad/Clave).

---

## 8. Validación en producción
**Responsable: Jonathan + Cliente**

- [ ] Monitorear logs durante 5 días hábiles
- [ ] Confirmar con el equipo que las órdenes en SAP son correctas
- [ ] Ajustar detalles que surjan
- [ ] Entrega formal y cierre
