# IDs SAP calibrados — referencia técnica

> IDs reales de la SAP Scripting API, capturados en vivo en la compu del cliente (29/05/2026).
> Capturados con `sap_inspector.py` y `sap_calibrar.py`. Si SAP se actualiza, recalibrar con esos helpers.

## IW22 — Aviso (pantalla de detalle)

| Campo | ID |
|---|---|
| Campo aviso (pantalla de acceso) | `wnd[0]/usr/ctxtRIWO00-QMNUM` (un solo Enter entra al detalle) |
| Título | `wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/subNOTIF_TYPE:SAPLIQS0:1051/txtVIQMEL-QMTXT` |
| Estado usuario (texto) | `wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/txtRIWO00-ASTXT` |
| Botón status usuario | `wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/btnANWENDERSTATUS` |
| **Ícono crear orden** | `wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/btnXICON_ORDER` |
| Guardar (menú Aviso PM > Grabar) | `wnd[0]/mbar/menu[0]/menu[7]` |
| **Botón "Texto largo del aviso" (LTMELD)** | `wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/subNOTIF_TYPE:SAPLIQS0:1051/btnQMICON-LTMELD` |

### Editor de texto largo del aviso (transacción interna SAPLSTXX)

Calibrado sesión 9 (01/06/2026) para `_cancelar_denegados.py`.

⚠️ **Crítico:** SAP abre este editor en modo **Word por defecto**, que la SAP Scripting
API NO puede manipular. Hay que alternar al editor clásico de líneas cada vez que se
entra, vía menú **`wnd[0]/mbar/menu[2]/menu[2]`** (Pasar a > Cambiar editor). El cambio
no es persistente entre aperturas distintas del editor.

| Elemento | ID |
|---|---|
| Tabla del editor de líneas | `wnd[0]/usr/tblSAPLSTXXEDITAREA` |
| Columna texto (fila N, base 0) | `tblSAPLSTXXEDITAREA/txtRSTXT-TXLINE[2,N]` |
| Menú "Pasar a > Cambiar editor" | `wnd[0]/mbar/menu[2]/menu[2]` |
| Volver al aviso | F3 (`sendVKey 3`) |

Para escribir: buscar la primera fila con `txtRSTXT-TXLINE[2,N].Text == ""` y asignar
ahí el texto. Cualquier escritura previa del CRM ocupa filas iniciales.

### Estados de cancelación del aviso (popup btnANWENDERSTATUS)

| Estado | Fila en popup |
|---|---|
| INIC | 0 |
| PLAN | 1 |
| (otro) | 2 |
| **CANC** | **3** |
| VERI | (variable, ver `_fijar_status`) |

`_cancelar_denegados.py` usa `_fijar_status(session, "PLAN")` y luego `_fijar_status(session, "CANC")`.

**Flujo de estados del aviso antes de crear orden:** INIC → PLAN → VERI (avanzar con doble clic en el popup de status). Recién en VERI se habilita el ícono de crear orden.

**OJO:** crear la orden con el ÍCONO `btnXICON_ORDER`, NO con el menú Orden>Crear>Directo (ese dispara "Asignar orden" y falla con "Defecto en insp.status").

## Popup "Abrir orden" (clase de orden)

| Campo | ID | Valor |
|---|---|---|
| Clase de orden | `wnd[1]/usr/ctxtRIWO00-AUART` | `ARRE` |
| Pto. trabajo responsable | `wnd[1]/usr/ctxtRIWO00-GEWRK` | `C14-0001` |

Confirmar con Enter en wnd[1], luego Enter en wnd[0].

## Pantalla de la orden (ARRE)

Base pestaña Datos cab.: `wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1100/tabsTS_1100/tabpIHKZ/ssubSUB_AUFTRAG:SAPLCOIH:1120`

| Campo | ID (relativo a base) | Valor |
|---|---|---|
| Cl. actv. PM | `subHEADER:SAPLCOIH:0154/ctxtCAUFVD-ILART` | `PPU` |
| Fecha inicio (Inic.extr.) | `subTERM:SAPLCOIH:7300/ctxtCAUFVD-GSTRP` | primer día del mes |
| Fecha fin (Fin extr.) | `subTERM:SAPLCOIH:7300/ctxtCAUFVD-GLTRP` | último día del mes |
| Clase de orden (lectura) | `subSUB_KOPF:SAPLCOIH:1102/ctxtCAUFVD-AUART` | ARRE |
| Nº orden (lectura) | `subSUB_KOPF:SAPLCOIH:1102/txtCAUFVD-AUFNR` | — |
| Título orden (lectura) | `subSUB_KOPF:SAPLCOIH:1102/txtCAUFVD-KTEXT` | — |
| Estado orden (lectura) | `subSUB_KOPF:SAPLCOIH:1102/txtCAUFVD-ASTTX` | INIC al crear |

### Pestañas de la orden (tabstrip `tabsTS_1100`)
| Pestaña | tab id |
|---|---|
| Datos cab. | `tabpIHKZ` |
| Oper. | `tabpVGUE` |
| Emplaz. | `tabpILOA` |
| Ampliación | `tabp+CUK` |

## Pestaña Oper. — tabla de operaciones

- Pestaña (para Select): `wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1100/tabsTS_1100/tabpVGUE`
- Tabla (con Oper activa, nivel pasa a 1107): `wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1107/tabsTS_1100/tabpVGUE/ssubSUB_AUFTRAG:SAPLCOVG:3010/tblSAPLCOVGTCTRL_3010`

| Columna | Campo (patrón `[col,fila]`) | Contenido |
|---|---|---|
| Nº operación | `txtAFVGD-VORNR[0,fila]` | auto (0010, 0020...) |
| **Clave modelo** | `ctxtAFVGD-KTSCH[5,fila]` | clave U/V (ej: AR-PP01) |
| Texto | `txtAFVGD-LTXA1[7,fila]` | autocompleta con la clave |
| Trabajo | `txtAFVGD-ARBEI[10,fila]` | NO usar (Guido 29/05) |
| **Duración** | `txtAFVGD-DAUNO[13,fila]` | `1` ← acá va el `1` (Guido sesión 6) |

**PENDIENTE confirmar:** la fila 0 (operación 0010) viene precargada con el texto del título. Hay que ver en la corrida real si se usa esa fila para la primera clave U o si se empieza en una fila nueva.

## Ampliación de la operación (pantalla "Datos de usuario")

Se abre seleccionando la operación U en la pestaña Oper. y haciendo clic en el botón **"Ampliación"** de la barra inferior (NO la pestaña Ampliación de arriba, que es de cabecera y está vacía). La clave de campo `ARB-DG` viene precargada.

Base: `wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1200/subSUB_AVO_TABSTRIP:SAPLCOIH:1205/tabsTS_1205/tabpVGD5/ssubSUB_AVO_DETAIL:SAPLCOIH:1250`

| Campo | ID (relativo a base) | Valor |
|---|---|---|
| Clave de campo | `ctxtAFVGD-SLWID` | `ARB-DG` (precargado) |
| **Especie (Comun)** | `ctxtAFVGD-USR00` | col Q del drive |
| Especie (Cient) | `ctxtAFVGD-USR01` | — |
| Estado Plantera | `ctxtAFVGD-USR02` | — |
| Tipo Valdosa | `ctxtAFVGD-USR03` | — |
| DAP(cm) | `ctxtAFVGD-USR04` | — |
| **Altura Copa(m)** (altura de poda) | `ctxtAFVGD-USR05` | col R del drive |
| Inclinacion | `ctxtAFVGD-USR06` | — |
| Ancho Vereda | `ctxtAFVGD-USR07` | — |

**PENDIENTE:** capturar el ID del botón "Ampliación" de la barra inferior y la mecánica de selección de fila de operación (para abrir la ampliación de cada operación U por script).

**Hallazgo de negocio (confirmar con Guido):** al cargar la clave U en la operación 0010 (que trae el texto del título), SAP muestra el popup "Tomar texto estándar: Sí reemplazar / No insertar". Se eligió "No" en la prueba. Falta confirmar la opción correcta y si las claves van en la 0010 o en operaciones nuevas.

## ⚠️ Hallazgo: el nivel `ssubSUB_LEVEL` es variable
El número del nodo `ssubSUB_LEVEL:SAPLCOIH:XXXX` cambia según la pestaña activa:
- En "Datos cab." → `:1100`
- En "Oper." → `:1107`
- En "Ampliación de operación" → `:1200`

---

## Botón Ampliación en pestaña Oper. — calibrado 29/05/2026

`btnBTN_VGD5` en la barra de la pestaña Oper.:
```
wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1107/tabsTS_1100/tabpVGUE/ssubSUB_AUFTRAG:SAPLCOVG:3010/btnBTN_VGD5
```
Otros botones: VGD0=General, VGD1=Pr., VGD2=Ext., VGD3=Fechas, VGD8=Dat.real.

**No hay botón de Emplazamiento en la pestaña Oper.** Emplaz. es pestaña de la orden (`tabpILOA`), se hace UNA vez por orden.

## Botón Status en la ORDEN — calibrado 29/05/2026

`btnBUTTON_STATUS` (NO `btnANWENDERSTATUS` que es del aviso):
- Nivel 1100 (Datos cab.): `.../ssubSUB_LEVEL:SAPLCOIH:1100/subSUB_KOPF:SAPLCOIH:1102/btnBUTTON_STATUS`
- Nivel 1107 (Oper.): `.../ssubSUB_LEVEL:SAPLCOIH:1107/subSUB_KOPF:SAPLCOIH:1108/btnBUTTON_STATUS`

## Número de orden — calibrado 29/05/2026

`txtCAUFVD-AUFNR` (nivel 1100): `.../subSUB_KOPF:SAPLCOIH:1102/txtCAUFVD-AUFNR`
Valor temporal antes de guardar: `%00000000001`. Leer ANTES de `_guardar()`.

## Pestaña Emplaz. de la orden — CALIBRADO 29/05/2026 (sesión 5)

Tab: `tabpILOA`. Campo de clasificación MM/AAAA = **`ILOA-EQFNR`** ("Campo clasif."):
```
.../ssubSUB_LEVEL:SAPLCOIH:{1100|1107}/tabsTS_1100/tabpILOA/ssubSUB_AUFTRAG:SAPLCOIH:1150/subILOA:SAPMILA0:7000/txtILOA-EQFNR
```
Se completa con el período `MM/AAAA` (ej. `05/2026`). El nivel puede ser 1100 o 1107: el código prueba ambos.

---

## Warning "Fecha de inicio se encuentra en el pasado" — sesión 5

NO es popup modal: es un **warning de barra de estado** (`wnd[0]/sbar`). El primer Enter solo lo muestra;
hay que mandar **otro Enter para confirmarlo y avanzar**. SAP lo re-dispara en cada round-trip mientras la
fecha de inicio (1er día del mes) sea pasada. Helper: `_confirmar_advertencias`. Sin esto, la pestaña Oper.
nunca se activa (el `.Select()` se aborta).

## Navegación de pestañas agnóstica al nivel — sesión 5

El nodo `ssubSUB_LEVEL:SAPLCOIH:XXXX` cambia (1100 Datos cab. / 1107 Oper.). Para seleccionar cualquier
pestaña hay que probar ambos niveles. Helper: `_seleccionar_tab(session, tab_id)` (prueba 1100 y 1107).

## Selección de fila de operación para Ampliación — sesión 5

Para que `btnBTN_VGD5` (Ampliación) actúe sobre una operación hay que **marcar la fila**:
`tabla.getAbsoluteRow(idx).Selected = True` + `setFocus()` en `ctxtAFVGD-KTSCH[5,idx]`. Solo el foco no alcanza.

## Popup "Tomar texto estándar" (al cargar clave modelo KTSCH) — sesión 5

`wnd[1]` modal 'Tomar texto estándar' con botones:
- `usr/btnSPOP-OPTION1` = 'Sí' (reemplazar texto)
- `usr/btnSPOP-OPTION2` = 'No' (insertar en txt.expl.) ← **se elige "No"** (PENDIENTE confirmar con Guido)
- `usr/btnSPOP-OPTION_CAN` = 'Cancelar'

Con "No": la op 0010 conserva el título y la 0020 toma el texto estándar de la clave.

## Estado del AVISO (INIC→PLAN→VERI) — popup "Fijar status de usuario" — CALIBRADO sesión 5

`btnANWENDERSTATUS` abre un **popup wnd[1]** (NO pantalla full como la orden). Tabla `wnd[1]/usr/tblSAPLBSVATC_E`:
- radio: `radJ_STMAINT-ANWS[0,fila]`
- código: `txtJEST_BUF_E-ETX04[2,fila]` → INIC[0], PLAN[1], VERI[2], CANC[3], IM01[4]
Mecánica: presionar botón → seleccionar radio de la fila del código → Enter en wnd[1] (aplica y cierra).
Helper: `_fijar_status`. **OJO:** esto estaba roto y nunca se había notado (el aviso de prueba ya venía en VERI).

## Activación de pestaña Oper. con warning de fecha — sesión 5
Cada `.Select()` de la pestaña re-dispara "fecha en pasado" y aborta el cambio. NO re-seleccionar en loop.
Patrón correcto: `.Select()` UNA vez, luego solo confirmar el warning con Enter hasta que `TABLA_OPER` exista.

## Estados de la ORDEN (y del ARME) — pantalla "Modificar status" — CALIBRADO sesión 5

`btnBUTTON_STATUS` NO abre popup: abre una **pantalla completa en wnd[0]** ("Modificar status").
Tabla `tblSAPLBSVATC_E` con radio buttons:
```
wnd[0]/usr/tabsTABSTRIP_0300/tabpANWS/ssubSUBSCREEN:SAPLBSVA:0302/tblSAPLBSVATC_E
  radJ_STMAINT-ANWS[0,fila]   ← radio de selección
  txtJEST_BUF_E-ETX04[1,fila] ← código del status
```
Códigos (orden ARRE): INIC[fila 0], VERI[1], CANC[2], PROG[3], EJEC[4], TFIN[5].
Mecánica: presionar `btnBUTTON_STATUS` → seleccionar radio de la fila cuyo ETX04 coincide → Enter (aplica y
vuelve a la orden). Helper: `_fijar_status_orden`. **Ojo:** Enter ya vuelve; un F3 extra SACA de la orden.

## IW36 — Crear Suborden ARME — CALIBRADO sesión 5

### Pantalla "Crear Suborden: Acceso"
| Campo | ID | Valor |
|---|---|---|
| Clase de orden | `wnd[0]/usr/ctxtAUFPAR-PM_AUFART` | `ARME` |
| Orden superior | `wnd[0]/usr/ctxtCAUFVD-MAUFNR` | nº orden ARRE |
| Modelo > Orden | `wnd[0]/usr/ctxtRC62C-REFNR` | mismo nº orden |
| (Prioridad / Centro planif. / División: no se completan) | — | — |

Enter → pantalla de detalle del ARME ("Orden de Medición").

### Detalle del ARME — MISMA estructura SAPLCOIH que la orden ARRE
Base KOPF = `.../ssubSUB_LEVEL:SAPLCOIH:1100/subSUB_KOPF:SAPLCOIH:1102`
Base HEADER = `.../ssubSUB_LEVEL:SAPLCOIH:1100/tabsTS_1100/tabpIHKZ/ssubSUB_AUFTRAG:SAPLCOIH:1120/subHEADER:SAPLCOIH:0154`
| Campo | ID (relativo) | Valor |
|---|---|---|
| Título | `{KOPF}/txtCAUFVD-KTEXT` | título con PPU |
| Campo clave add (Cl.actv.PM) | `{HEADER}/ctxtCAUFVD-ILART` | `PPU` |
| Grupo plan | `{HEADER}/ctxtCAUFVD-INGPR` | `ARC` |
| Responsable pto.trab. | `{HEADER}/ctxtCAUFVD-VAPLZ` | `AR-MA-14` |
| Status (INIC/EJEC) | `btnBUTTON_STATUS` → pantalla Modificar status | reusa `_fijar_status_orden` |

Luego: liberar (menú Orden > Liberar) + guardar. Nº de ARME en la barra de estado.

### Liberación del ARME — CALIBRADO sesión 6 (29/05/2026)

`F8` (`VKEY_RELEASE`) da **"virtual key not enabled"** en la pantalla del ARME. La opción correcta es
el **menú Orden > Liberar**:
```
wnd[0]/mbar/menu[0]/menu[9]/menu[1]
```
Se acciona con `.Select()`. Después de liberar y guardar, el Stat.sist del ARME pasa a `LIB. KKMP PREC`.
Verificado en orden 408327425 / ARME 408327426 (sesión 6).

---

## IW22 — Pestaña Prestaciones del aviso — CALIBRADO sesión 16 (09/06/2026)

Pestañas del aviso PM bajo el tabstrip principal `wnd[0]/usr/tabsTAB_GROUP_10/tabp10\TAB##`:

| TAB id | Texto |
|---|---|
| TAB01 | `Aviso` |
| TAB02 | `Fechas-Prioridades` |
| TAB03 | ` Observaciones` |
| TAB05 | `Avería, parada` |
| TAB06 | ` Zonificación` |
| TAB09 | `Criticidad` |
| **TAB11** | **` Prestaciones`** ← acá vive el flujo de cambiar prestación |

### Tabla de prestaciones (dentro de TAB11)

Path:
```
wnd[0]/usr/tabsTAB_GROUP_10/tabp10\TAB11/ssubSUB_GROUP_10:SAPLIQS0:7120/tblSAPLIQS0MASSNAHMEN_VIEWER
```

Columnas (patrón `[col, fila]`, fila 0-based; SAP renderiza ~22 filas, las
no usadas vienen vacías):

| Columna | Patrón | Contenido | Ejemplo (fila 0 del aviso S00662271/26) |
|---|---|---|---|
| Posición | `txtVIQMSM-QSMNUM[0, fila]` | número auto (1, 2, ...) | `1` |
| Grupo | `ctxtVIQMSM-MNGRP[1, fila]` | dígito del grupo (siempre `6` para puntuales) | `6` |
| **Código** | `ctxtVIQMSM-MNCOD[2, fila]` | código de prestación (ej. `6.06` poda, `6.11` extracción) | `6.06` |
| Texto | `ctxtRIWO00-TXTCDSM[3, fila]` | descripción auto-resuelta por el código | `ARBOL: PODA DE RAMAS INTEGRAL Y DESPEJES` |

Para cambiar prestación: escribir el código nuevo en `ctxtVIQMSM-MNCOD[2,0]`
(reemplaza el viejo), `Enter`, y grabar con menú Aviso PM > Grabar
(`wnd[0]/mbar/menu[0]/menu[7]`).

> **CALIBRADO sesión 29 (25/06/2026)** contra el aviso **S00630286/26**
> (fila 516, cambio `6.11` → `6.10`): **escribir el código directo en la celda
> y dar Enter NO abre ningún popup** — SAP resuelve el código solo y la columna
> `TXTCDSM[3,0]` se actualiza al texto correcto (`ARBOL: SOLICITUD DE
> PLANTACIONES`). El popup "Selección catálogo" de las capturas de Guido solo
> aparece si das Enter con la celda **vacía** (match-code/F4); no hace falta si
> ya escribís el código. Implementado en `_cambiar_prestacion.py` (idempotente:
> verifica el código origen esperado antes de tocar, modo prueba sin grabar por
> defecto). Esto también cubre el flujo inverso pendiente "cambiar prestación a
> extracciones" (`6.06` → `6.11`): mismo mecanismo, solo cambia el código.

---

## IW22 — Pestaña Criticidad del aviso — CALIBRADO sesión 17 (11/06/2026)

Calibrado contra el aviso **S00647762/26** (fila 78 del Drive EXTRACCIONES,
criticidad = `Bajo`) con `_dump_criticidad_v2.py`.

### Tab path
```
wnd[0]/usr/tabsTAB_GROUP_10/tabp10\TAB09     ← text='Criticidad'
```

### Campo Riesgo (combo)
Path completo:
```
wnd[0]/usr/tabsTAB_GROUP_10/tabp10\TAB09
  /ssubSUB_GROUP_10:SAPLIQS0:7217
  /subSUBSCREEN_1:SAPLIQS0:7900
  /ssubUSER0001:SAPLXQQM:0104
  /cmbQMEL-ZZRIESGO
```

Entries (key == value, texto literal con prefijo `Riesgo `):

| Drive col Q normalizada | Key del combo SAP |
|---|---|
| `bajo` | `Riesgo Bajo` |
| `medio` | `Riesgo Medio` |
| `alto` | `Riesgo Alto` |
| `extremo` | `Riesgo Extremo` |
| (vacío en SAP) | `' '` (un espacio) |

> Para setear: `combo.Key = 'Riesgo Bajo'` (no `Text`). Mapeo implementado en
> `sap_extracciones.CRITICIDAD_CODIGO_SAP` + función `_setear_criticidad`.

### Otros campos visibles de la solapa Criticidad (read-only, no se tocan)

- `ctxtQMEL-ZZFECHADER` — *Fecha derivación*
- `txtZAMPLIACION_AVI-ORIGEN` — *Origen*
- `txtQMEL-ZZCANAL` — *Canal* (ej. `Operador`)

---

## Pestaña Objetos de la orden — vinculación de avisos — CALIBRADO 21/08/2026

Guido (21/08/2026): cuando una fila trae **dos o tres avisos**, no es un error — se **vinculan**.
Ambos avisos tienen que estar en **VERI**, se le crea la orden a cualquiera de ellos como siempre, y
ya dentro de la orden se pegan los otros en la lista de objetos.

Tab: **`tabpIOLU`** (texto `'Objetos'`). Con Objetos activa el nivel pasa a **1107**, igual que Oper.
El `.Select()` funciona por el nivel **1100**; la tabla se lee por el **1107** (mismo patrón que
`_ir_a_oper`, así que se prueban los dos).

```
wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1107/tabsTS_1100/tabpIOLU
  /ssubSUB_AUFTRAG:SAPLIWOL:0300/tblSAPLIWOLOBJK_120     ← "Lista obj."
```

| Columna | idx | Campo (patrón `[col,fila]`) | Contenido |
|---|---|---|---|
| Ubic.técn. | 7 | `ctxtRIWOL-TPLNR[7,fila]` | lo autocompleta SAP |
| Denom.ubic.técnica | 8 | `RIWOL-PLTXT` | lo autocompleta SAP |
| **Aviso** | **9** | **`ctxtRIWOL-IHNUM[9,fila]`** | ← **acá va el aviso a vincular** |
| Descripción | 10 | `txtRIWOL-QMTXT[10,fila]` | lo autocompleta SAP |

Otras columnas: 0 `BEARB` · 1 `SORTF` · 2 `SERNR` · 3 `MATNR` · 4 `MATKTX` · 5 `EQUNR` ·
6 `EQTXT` · 11 `BAUTL` · 12 `BAUTX`.

**`GetCell(fila, col)` NO sirve en este control** — tira *"The method got an invalid argument"* para
toda celda, y `tabla.Children.Count` da **0**. El único acceso que funciona es `findById` con el
patrón `campo[col,fila]`, igual que en la tabla de Oper.

**Toda orden creada desde un aviso (IW22) ya trae el aviso principal en la fila 0**, con su ubic.
técnica y su descripción — verificado en los tres flujos: puntuales `408364111` (S00912447/26),
corte de raíz `408362940` (S00897518/26), extracciones `408359524` (S00833733/26). **El aviso a
vincular va entonces en la primera fila vacía, típicamente la 1.**

En cambio, las órdenes creadas por **IW31 (sin aviso) tienen la lista vacía** — verificado en
`408359530`. Ahí la primera fila libre es la 0.

Una celda vacía **no** devuelve `''`: devuelve el placeholder de subrayados (`'____________'`). Para
decidir si una fila está libre hay que limpiar los `_` antes de comparar.

Calibrado con `_dump_objetos.py` (read-only, IW33) — ver también `_objetos_dump_IW33.txt`.
