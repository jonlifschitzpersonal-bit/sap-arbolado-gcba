# Flujo completo — Arbolado Extracciones

> **Fuente:** transcripción de la videollamada con Guido del 10/06/2026.
> **Estado:** ⏳ codeado en sesión 17 (10/06/2026), **pendiente de calibración en vivo**
> de los IDs de la solapa Criticidad del aviso (IW22). El resto del flujo es clon
> directo de `corte-raiz` con los deltas enumerados abajo.
>
> **Caso de prueba:** todavía no hay. Guido va a avisar cuando Ale cargue la
> columna Z (mes planificada = junio) en el Drive. Hasta entonces, **no correr
> en producción**.

---

## En una línea

> Mismo flujo que **Corte de Raíz**, pero **siempre se entra por IW22** (todas
> las filas suelen tener aviso), con un **paso nuevo de Criticidad** en el aviso
> antes de grabar, una **única clave de Oper** (col AF) en vez de las dos
> cantidades + tipo de corte, **DAP/altura invertidas** vs corte-raíz (en
> extracciones DAP=col O y Altura=col P), y el ARME lleva **sufijo ` EXT`** en
> el título.

---

## Acceso a sistemas

Mismas credenciales del proyecto `arbolado` (mismo SAP, misma VPN).

---

## Drive — Planilla de referencia

**Archivo:** `Seguimiento Arbolado 2026`
**Solapa:** `EXTRACCIONES`

| Columna | Contenido | Uso |
|---|---|---|
| B | Número de aviso (formato `S00######/##`) | Entrada a IW22. Se asume que todas las filas elegibles tienen aviso. |
| C | Número de orden ARRE | Se llena al terminar IW22/IW31. |
| D | Número de ARME | Se llena al terminar IW36. |
| E | Estado (`INIC` / `PROG` → `OPER`) | Filtro de elegibilidad y campo final. |
| L | Marca `denegado` / `cancelado` / `SOS` / vacío | Filtro: se cargan todos **salvo** los que digan `denegado` o `cancelado`. Los `SOS` (extracción de emergencia) **sí** se cargan. |
| N | Especie del árbol | Ampliación → Especie (USR00). |
| O | DAP (cm) | Ampliación → DAP (USR04). |
| P | Altura (m) | Ampliación → Altura de copa (USR05). |
| Q | Criticidad (texto: `bajo`, `medio`, `alto`, `extremo`, eventualmente con prefijo `muy `) | Va en el **campo Riesgo de la solapa Criticidad** del aviso (IW22). |
| Z | "mes planificada" + nombre del mes | Filtro: tiene que matchear el mes en curso (`junio`, `julio`, …). |
| AF | Clave modelo (única, ej `AR-EXT01` o similar) | Va en la única fila de Oper de la orden ARRE. Duración = 1. |

> ⚠️ **Cols O y P invertidas vs corte-raíz**: en corte-raíz O=Altura de copa y
> P=DAP. En extracciones es al revés (O=DAP, P=Altura). Confirmado en la
> transcripción del 10/06.

---

## Reglas antes de empezar

1. **Filtrar** filas donde:
   - col **Z** contiene el nombre del **mes en curso** (`junio`, `julio`, …)
   - col **E** ∈ {`INIC`, `PROG`}
   - col **L** **no** contiene `denegado` ni `cancelado` (se aceptan vacío y `SOS`)
   - cols **O–T** completas (la transcripción dice "de la O a la T", interpretado
     como el bloque de datos del relevamiento — el código exige al menos N/O/P/Q/AF
     no vacíos para procesar)
2. Las filas `denegado` / `cancelado` se manejan en script aparte
   **`_cancelar_denegados_extracciones.py`** (HECHO, sesión 35, 17/07/2026). Filtra
   col E == `INIC` + col L con `denegado`/`cancelado`, cancela en IW22 (texto largo →
   PLAN → CANC → grabar → verificación anti-falso-positivo) y marca col E = `CANC`.
   **A diferencia de puntuales NO fuerza el grupo planif. a ARP** (extracciones no lo
   necesita; si algún aviso disparara el popup de Prestaciones/Grp. Planif, usar
   `--forzar-grupo <COD>`). Wireado como paso 4 de `run_extracciones.bat` (10:00).
3. **Una fila del Drive = una orden ARRE** (sin agrupador por aviso, igual que
   corte-raíz).
4. **Fechas de la orden:** primer día del mes en curso → último día del mes en
   curso.

---

## PARTE A — Crear orden en SAP (IW22 con aviso / IW31 sin aviso)

### Camino 1 — con aviso (col B tiene `S00######/##`) — caso normal

#### Paso 1 — Abrir aviso en IW22
1. `/n IW22` → Enter
2. Escribir el aviso en `QMNUM` → Enter

#### Paso 2 — Avanzar estado del aviso a VERI
3. Si está en `INIC` → fijar `PLAN` → fijar `VERI`.
4. Si está en `PLAN` → fijar `VERI`.
5. Si está en `VERI` o posterior → no se toca.

#### Paso 3 — **(NUEVO vs corte-raíz)** Setear Criticidad
6. Ir a la solapa **Criticidad** del aviso (`tabsTS_4000` o equivalente,
   pendiente de calibrar).
7. En el desplegable **Riesgo**, poner el valor de la col Q del Drive,
   **normalizado**:
   - quitar prefijo `muy ` (case insensitive)
   - lowercase
   - mapeo final: `bajo` / `medio` / `alto` / `extremo`
   - ej: `"Muy alto"` → `alto`, `"Muy extremo"` → `extremo`, `"bajo"` → `bajo`.

#### Paso 4 — Grabar el aviso
8. Menú *Aviso PM > Grabar*. SAP vuelve a la pantalla de acceso.
9. **Importante:** si la Criticidad no quedó seteada, SAP tira error
   *"El campo de riesgo de la solapa criticidad es obligatorio"* — el código
   tiene que detectarlo y abortar la fila (no dejarla a medias).

#### Paso 5 — Reabrir el aviso y disparar la creación de orden
10. Enter (el QMNUM quedó cargado).
11. Presionar el ícono *Crear orden* al lado del campo Orden (`btnXICON_ORDER`).
12. Popup *Crear orden desde aviso*:
    - Clase de orden: `ARRE`
    - Puesto trabajo resp.: `C14-0001`
    - Enter.
13. **El título lo trae el aviso** — no se pisa.


### Varios avisos en la celda — se VINCULAN (Guido 21/08/2026)

Una celda puede traer **dos o tres** avisos (separados por espacio o por salto de línea). **No es un
error y no se saltea:**

1. Todos los avisos tienen que estar en **VERI**. Al principal lo lleva el flujo de siempre; a los
   demás los lleva `_preparar_aviso_secundario` (sólo el status — no les crea orden ni les toca el
   título).
2. La orden se crea desde el **primer** aviso, como siempre.
3. Con la orden ya armada y **antes** de los status VERI/PROG, los demás avisos se pegan en la
   columna *Aviso* de la pestaña **Objetos** (`_vincular_avisos`). SAP autocompleta ubicación técnica
   y descripción.
4. Después de grabar, `verificar_vinculacion` reabre la orden en **IW33** y confirma que quedaron.

**Al aviso secundario no se le inventa la criticidad.** Si SAP la exige para grabarlo, ese aviso no
se vincula y el caso va al PDF de Guido. Lo mismo si ya tiene orden propia o está cancelado: la orden
se crea igual con los avisos que sí llegaron a VERI, y el que quedó afuera se informa.

IDs de la pestaña: `docs/ids-sap-calibrados.md`. Evidencia: `docs/decisiones.md` (raíz).

### Camino 2 — sin aviso (col B vacía) — caso raro
1. `/n IW31` → Enter
2. Clase de orden `ARRE`, Ubic. técnica `B-VP` → Enter.
3. Título: la dirección de la col A del Drive (si existe — si no, dejar lo
   que SAP precargue).

### Paso 6 — Cabecera de la orden (común a ambos caminos)
- Grupo plan: `AR1`
- Resp. puesto de trabajo: `C14-0001`
- Cl. actv. PM: `MT1`
- Fecha inicio: primer día del mes en curso (ej `01.06.2026`)
- Fecha fin: último día del mes en curso (ej `30.06.2026`)
- Doble Enter → solapa **Oper**.

### Paso 7 — Oper (una sola fila)
| Op | Clv.mod | Trabajo | Duración |
|---|---|---|---|
| 0010 | **col AF del Drive** | (vacío — SAP no lo pide) | **1** |

> En corte-raíz se cargan 2-3 filas (AR-RV35, AR-RV37, tipo de corte).
> En extracciones es **una sola fila** con la clave que viene en la col AF.

### Paso 8 — Ampliación (sobre la única fila)
- Seleccionar la fila → botón **Ampliación**.
- Clave de campo: `ARB-DG` → Enter.
- **Especie:** col **N** del Drive (USR00, max 20).
- **DAP (cm):** col **O** del Drive (USR04, max 18).
- **Altura de copa (m):** col **P** del Drive (USR05, max 18).
- Volver a Oper. Si aparece popup *"cambiar a texto"* → Sí.

### Paso 9 — Emplazamiento
- Emplazamiento: `0022`
- Área de empresa: `C14` (suele venir autocompletada)
- Campo clasif.: `MM/AAAA` del mes en curso (ej `06/2026`).

### Paso 10 — Estados y grabar
- Status → doble clic en `VERI`.
- Status → doble clic en `PROG`.
- Grabar (Ctrl+S).
- Leer ARRE de la barra inferior → pegar en col **C** del Drive.

---

## PARTE B — Crear ARME en IW36

1. `/n IW36` → Enter.
2. Clase de orden `ARME`, Orden superior = ARRE, Orden = ARRE → Enter.
3. Popup *"Tomar texto estándar"* → Sí.
4. **Título:** título del aviso + **` EXT`** (Guido 10/06/2026 — el equivalente
   del ` PPU` de puntuales).
5. Cl. actv. PM: `MT1`
6. Grupo plan: `ARC`
7. Resp. puesto de trabajo: `AR-MA-14`
8. Fechas del mes (igual que ARRE).
9. Status → doble clic en `EJEC`.
10. F3 → banderita (Liberar) → Grabar.
11. Leer ARME de la barra inferior → pegar en col **D** del Drive.

---

## PARTE C — Actualizar Drive

Para cada fila procesada:

| Columna | Acción |
|---|---|
| C | Pegar número de ARRE |
| D | Pegar número de ARME |
| E | Cambiar `INIC` / `PROG` por **`OPER`** |

---

## Resumen de valores fijos

| Campo | Valor | Notas |
|---|---|---|
| Transacción crear orden | `IW22` (con aviso) / `IW31` (sin aviso) | |
| Clase de orden | `ARRE` | |
| Ubic. técnica (IW31) | `B-VP` | sólo si no hay aviso |
| Grupo plan (orden) | `AR1` | |
| Resp. puesto de trabajo (orden) | `C14-0001` | |
| Cl. actv. PM | `MT1` | (vs `PPU` de puntuales) |
| Clave de Oper | col **AF** del Drive | una sola fila, duración 1 |
| Clave de campo (Ampliación) | `ARB-DG` | igual que corte-raíz |
| Especie / DAP / Altura | col N / col O / col P | DAP y Altura **invertidas** vs corte-raíz |
| Emplazamiento | `0022` / `C14` | igual que corte-raíz |
| Campo clasif. | `MM/AAAA` mes en curso | |
| Riesgo (Criticidad) | col Q normalizada (`muy X` → `X`, lowercase) | **paso nuevo**, pendiente de calibrar |
| Transacción ARME | `IW36` | |
| Sufijo título ARME | ` EXT` | (vs sin sufijo en corte-raíz; vs ` PPU` en puntuales) |
| Grupo plan (ARME) | `ARC` | |
| Resp. puesto de trabajo (ARME) | `AR-MA-14` | |
| Estado final en Drive (col E) | `OPER` | (igual que corte-raíz y plantaciones) |

---

## Pendiente — Calibración Criticidad

Los IDs de la solapa Criticidad de IW22 (`tabsTS_4000/tabpXXXX` + nombre del
campo Riesgo) no están calibrados todavía. Se calibra con `_dump_criticidad.py`
contra el primer aviso real que cargue Ale. Hasta entonces, `_setear_criticidad`
loguea un warning y aborta la fila para no dejar avisos a medias.

---

*Documento generado el 10/06/2026 (sesión 17) a partir de la transcripción de la videollamada con Guido.*

---

## Historial consolidado (movido del CLAUDE.md el 06/08/2026)

Este bloque vivía en el `CLAUDE.md` del proyecto y se cargaba en todas las sesiones. Se movió acá,
que es donde corresponde: se lee cuando se toca este flujo.

### Qué es (sesión 17, 10/06/2026)
Solapa `EXTRACCIONES` del Drive. Cuando el usuario diga "corrida de extracciones" se usa
**únicamente** `main_extracciones.py` + `extracciones_drive.py` + `sap_extracciones.py` +
`report_extracciones_pdf.py` + `skip_extracciones.txt`.

**Filtro:** col Z contiene el mes en curso + col E ∈ {`INIC`, `PROG`} + col L ≠ denegado/cancelado
(se aceptan vacío y `SOS`).

**Flujo:** IW22 con aviso (caso normal) o IW31 sin aviso (raro).

**Delta clave vs corte-raíz:** paso NUEVO de **Criticidad** en el aviso antes de grabar (campo
Riesgo = col Q normalizada — se quita el prefijo `muy `, lowercase → `bajo` / `medio` / `alto` /
`extremo`). Oper: una sola fila con la clave de col **AF**, duración 1. Ampliación `ARB-DG` con las
columnas **invertidas** respecto de corte-raíz: Especie=N, DAP=O, Altura=P. ARRE: `AR1` / `B-VP` /
`C14-0001` / `MT1`, status INIC→VERI→PROG. ARME: título + ` EXT`, `MT1` / `ARC` / `AR-MA-14`,
status EJEC + liberar. Estado final col E = `OPER`. Confirmado con Guido 10/06/2026.

### Calibración de Criticidad (11/06/2026)
Calibrado contra el aviso `S00647762/26`: tab `tabsTAB_GROUP_10/tabp10\TAB09`, combo
`cmbQMEL-ZZRIESGO` con keys literales `'Riesgo Bajo'` / `'Riesgo Medio'` / `'Riesgo Alto'` /
`'Riesgo Extremo'`. `_setear_criticidad` es **idempotente**: lee el valor actual antes de escribir,
porque SAP devuelve el display en MAYÚSCULAS para campos read-only.

**Primera carga real OK** ese día: fila 78 → ARRE `408334934` + ARME `408334935`.

### Corrida masiva de junio (sesión 19, 11/06/2026) — 8/10 OK
Filas OK: 73 / 75 / 79 / 81 / 82 / 83 / 84 / 86. Quedaron 2 abortadas por desincronización
Drive↔SAP (fila 34 = aviso ya `OPER`; fila 40 = criticidad Alto/Extremo en conflicto) + 2
incompletas que debía completar Ale (85 / 91).

Antes de la masiva se **portó al flujo la defensa anti-desfase de filas de la sesión 18**
(`_localizar_fila_para_escribir` en `extracciones_drive.py`): la escritura al Drive ya no confía
ciegamente en el `row_index`.

**Pendiente:** `skip_extracciones.txt` **NO está wireado** en `main_extracciones.py` todavía.

### Cancelación de extracciones (sesión 35, 17/07/2026)
El flujo de carga **NUNCA cancela**: sólo carga y saltea las filas con col L = denegado/cancelado.
La cancelación la hace **`_cancelar_denegados_extracciones.py`**: filtra la solapa EXTRACCIONES por
col E == `INIC` + col L con `denegado`/`cancelado`, cancela en IW22 (texto largo → PLAN → CANC →
grabar → verificación anti-falso-positivo) y marca col E = `CANC`.

Reusa los helpers ya calibrados de `_cancelar_denegados.py` (editor de texto largo, popup de
status, verificación). **A diferencia de puntuales NO fuerza el grupo planif. a `ARP`** —
extracciones no lo necesita, confirmado en vivo: ningún aviso disparó el popup de Prestaciones /
Grp. Planif. Si alguno lo hiciera, usar `--forzar-grupo <COD>`.

Wireado como **paso 4/4 de `run_extracciones.bat`** (corre a las 10:00 tras la carga, en la misma
tarea `ArboladoGCBA_Extracciones_Diaria`).

Corrida masiva 17/07/2026: **18/18 avisos cancelados** (filas 91–129). Varios estaban en `VERI` en
SAP con el Drive en `INIC` y el flujo fue directo a `CANC`.

### Guarda Q29 — avisos ya cerrados en SAP (sesión 39, 30/07/2026)
Las filas 37/38 (avisos `S00719483/26` y `S00719475/26`) estaban **CANC en SAP** pero `INIC` en el
Drive con col L vacía. Ni el flujo de carga ni el cancelador las resolvían, y venían fallando 2/2
todas las mañanas desde el 28/07 (`No se encontró el combo de criticidad` + ALERTA en el Escritorio).

**Fix (guarda portada de corte de raíz):** `_entrar_orden_via_aviso` pasó de devolver `bool` a
devolver **`"ok"` / `"skip"` / `"error"`**: si el estado del aviso al abrirlo no contiene `INIC` /
`PLAN` / `VERI`, la fila se saltea limpio (ya tiene orden o está cerrada). `crear_orden_arre`
devuelve `"(saltada)"`, `procesar_fila` la marca `saltada` **sin tocar el Drive**, el resumen
distingue **OK / SALTADA / FALLO** y el exit code pasó a `0 if not errores` → las salteadas ya no
disparan la ALERTA.

Validado en vivo: `OK: 0/2 | salteadas: 2 | errores: 0`, exit=0.
