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
| **Duración/Trabajo** | `txtAFVGD-ARBEI[10,fila]` | `1` |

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

Esto significa que el ID de una pestaña para hacer `.Select()` depende de dónde estés parado. Para navegar de forma robusta entre pestañas conviene **localizar el GuiTabStrip recursivamente** (es hijo de `subSUB_ALL:SAPLCOIH:3001`) en vez de hardcodear el nivel. Pendiente implementar esa búsqueda en `sap_client.py` para el salto Oper → Ampliación → Emplaz.

## PENDIENTE de calibrar (sesión siguiente)
- Pestaña Ampliación (`tabp+CUK`): clave de campo ARB-DG, especie, altura — por cada operación U
- Pestaña Emplaz. (`tabpILOA`): campo de clasificación MM/AAAA — por cada operación U
- Estados de la orden: VERI, PROG (botón status en pantalla de orden)
- Lectura del número de orden generado tras guardar
- IW36 completo (ARME)
