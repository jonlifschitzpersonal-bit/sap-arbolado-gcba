# Flujo ACEPTAR PLANTACIONES — GCBA Arbolado

> **Flujo NUEVO y SEPARADO del de plantaciones "normal"** (`main_plantaciones.py`).
> Comparten la misma solapa `PLANTACIONES` del Drive, pero son cosas distintas.
> Cuando el usuario pida **"corrida de aceptar plantaciones"** → usar SOLO
> `main_aceptar_plantaciones.py`. NO mezclar con puntuales, campaña,
> extracciones, EEVV ni con el flujo de plantaciones normal.

Documentado tras la videollamada con Guido del **24/06/2026** (transcripción al
final). Guido lo describió como "igual a corte de raíz / extracciones, solo
cambian las claves y posiciones del Drive". En la práctica es el flujo de
plantaciones normal con la diferencia de que la orden **se acepta** en el mismo
paso (son órdenes ya listas para liquidar y pagar — col K = Mes de Liquidación).

---

## Archivos del flujo

| Archivo | Rol |
|---|---|
| `aceptar_plantaciones_client.py` | Lectura/escritura de la solapa PLANTACIONES (filtro col K) |
| `sap_aceptar_plantaciones.py` | Flujo SAP — IW31 (Caso A), IW22 (Caso B), IW36 + aceptación (todos) |
| `main_aceptar_plantaciones.py` | Orquestador — filtros, skip, clustering, reporte |
| `report_aceptar_plantaciones_pdf.py` | Reporte PDF separado |
| `skip_aceptar_plantaciones.txt` | Filas/avisos a saltear |
| `docs/flujo-aceptar-plantaciones.md` | Este archivo |

---

## Solapa Drive (PLANTACIONES) — columnas usadas

| Col | Header | Uso |
|---|---|---|
| B  | Direccion          | título de la orden (en IW31 se le agrega `" PLAN"`) |
| C  | Aviso              | nº de aviso (puede estar vacío) — formato `SXXXXXXXX/YY` |
| D  | ARRE               | nº de orden ARRE (vacío si no fue creada) |
| E  | ARME               | nº de ARME (vacío si no fue creado) |
| F  | Estado SAP         | INIC / PROG / vacío = a procesar · **REOK** = aceptado |
| K  | Mes de Liquidación | **driver del filtro** (nombre de mes, ej "junio") |
| T  | Especie            | para la Ampliación (ARB-DG → USR00) |
| V  | Clave Modelo 1     | 1ª clave de Oper (lleva la ampliación). **Duración 1** |
| W  | Clave Modelo 2     | 2ª clave de Oper. **Duración 1** |

Datos desde la fila 4 (1=banner, 2=headers, 3=banner intermedio).

---

## Filtro principal

```
col K (Mes de Liquidación)  contiene  el mes objetivo  (default = mes actual, ej "junio")
AND col F (Estado SAP)      NO es terminal   (todo salvo REOK / CANC / ANUL)
```

**Cambio del 27/07/2026 (Guido): "se acepta todo lo que tenga mes de liquidación en
curso".** El criterio pasó de lista blanca (`INIC`/`PROG`/vacío) a **lista negra**
(`ESTADOS_TERMINALES` + `_es_procesable` en `aceptar_plantaciones_client.py`). Con eso
entran también **`OPER`** y **`OPER S/VISUALIZACION`** — filas que ya cargó "agrandar
plantera" y a las que solo les falta aceptar el ARME (**Caso D**) — y cualquier estado
nuevo que aparezca no se saltea en silencio.

El match de col K es "contiene", normalizado (sin tildes, minúsculas). Se puede forzar
otro mes con `--mes julio`.

---

## Sub-casos (resueltos por `FilaAceptarPlantacion.caso()`)

| Caso | Detector (Drive) | Flujo SAP |
|---|---|---|
| **A** | col C vacía **y** col D vacía | **IW31** (crear orden) + **IW36** (ARME + aceptar) |
| **B** | col C llena **y** col D vacía | **IW22** (crear orden desde aviso) + **IW36** (ARME + aceptar) |
| **C** | col D llena **y** col E vacía | solo **IW36** (la ARRE ya existe; la clave de **col W** se agrega en la Oper del ARME) |
| **D** | col D **y** col E llenas | solo **IW32**: acepta el ARME que YA existe (no crea nada) |

Al terminar OK: col D = orden, col E = ARME, col F = **`REOK`**.

> **Caso D — aceptar un ARME existente (27/07/2026).** Son las filas que ya cargó
> **"agrandar plantera"** (`main_plantaciones.py`), que termina en `OPER` dejando el ARME
> en status **`EJEC`**, con grupo planificador **`ARC`** y **sin la ampliación `ARB-DG`**.
> Secuencia confirmada por Guido: **(1)** agregar la especie del árbol (ampliación
> `ARB-DG`, col T) desde **IW32**, **(2)** recién ahí cambiar el grupo planificador a
> **`AR3`**, **(3)** y después el paso de status **`EJEC → TFIN → ACEP`**. **NO se
> libera**: estos ARMEs ya vienen con status de sistema `LIB`. Si el ARME no queda
> verificado en `ACEP`, **el Drive no se toca** (pisar la col F borraría el estado que
> dejó "agrandar plantera") y la fila vuelve a entrar en la próxima corrida.
> Implementado en `sap_aceptar_plantaciones.aceptar_arme_existente`.
>
> Una fila con **ARME pero sin ARRE** es un dato inconsistente y cae en `INDEFINIDO`
> a propósito: si cayera en A/B crearía una orden nueva duplicando una que ya existe.

> **Caso C — clave de col W:** la ARRE existente ya tiene la clave de col V. La
> de col W se agrega en la pestaña **Oper del ARME** al crearlo en IW36 (Guido
> 24/06/2026: "se puede poner la clave tranquilamente desde el ARME, para no
> entrar en el ARRE"; equivale a hacerlo por IW32). Si col W viene rota/vacía,
> se omite (se crea el ARME igual).

> **Col C con varios avisos (Guido 24/07/2026):** una manzana puede traer DOS o
> más avisos en la misma celda separados por espacio (ej. `S00386034/26
> S00386019/26`). En IW22 va **uno solo** y Guido confirmó que **da igual cuál**,
> así que el lector toma **el primero** automáticamente (`_primer_aviso` en
> `aceptar_plantaciones_client.py`, por regex `SXXXXXXXX/YY`) y lo deja logueado.
> Antes estas filas quedaban trabadas (QMNUM inválido) o iban al skip; ahora se
> cargan solas. Aplica también al detector de caso y al clustering (que pasan a
> usar el aviso único). El cambio es **solo del flujo de aceptar plantaciones**;
> el de "agrandar plantera" (`main_plantaciones.py`) todavía no lo tiene.

Clustering igual que en plantaciones normal (Caso A = fila propia; Caso B = por
aviso; Caso C = por orden). La fila representante dispara SAP; las demás del
cluster reciben los mismos D/E/F sin re-tocar SAP.

> El caso "ya tiene ARME pero no fue aceptado" lo hace Guido a mano (es uno
> solo) — no está automatizado.

---

## Constantes SAP (confirmadas con Guido 24/06/2026)

| Campo | Valor | ¿Distinto del flujo plantaciones normal? |
|---|---|---|
| Clase de orden | `ARRE` / `ARME` | igual |
| Ubicación técnica (IW31) | `B-VP` (texto fijo) | igual |
| Puesto trab. responsable (ARRE) | `C14-0001` | igual |
| Cl. actv. PM (ILART) | `MT1` | igual |
| Grupo planificador ARRE (INGPR) | `AR1` | igual |
| Status orden ARRE | `INIC → VERI → PROG` | igual |
| Emplazamiento | `0022` (precargado) + campo clasif. = `MM/AAAA` mes actual | igual |
| **Ampliación** | **ARB-DG → especie (col T = USR00) en la 1ª clave (col V)** | **SÍ (normal no tiene)** |
| **Claves de Oper.** | **col V (1ª) + col W (2ª), duración 1 fija** | **SÍ (normal: col Y/AB, dur col X/AA)** |
| **Título IW31 (Caso A)** | **col B + `" PLAN"`** | **SÍ (normal: col B literal)** |
| Clase de orden ARME | `ARME` | igual |
| Cl. actv. PM ARME | `MT1` | igual |
| **Grupo planificador ARME (INGPR)** | **`AR3`** | **SÍ (normal: ARC)** |
| Resp. pto. trab. ARME | `AR-MA-14` | igual |
| **Status ARME (aceptación)** | **`INIC → EJEC → TFIN → ACEP`** + liberar (menú Orden > Liberar) + grabar | **SÍ (normal: INIC → EJEC)** |
| **Estado final Drive (col F)** | **`REOK`** | **SÍ (normal: OPER)** |

En Caso B (con aviso) NO se modifica el título del aviso.

---

## Uso

```sh
py main_aceptar_plantaciones.py                 # corrida normal (col K = mes actual)
py main_aceptar_plantaciones.py --dry-run       # lista qué procesaría sin tocar nada
py main_aceptar_plantaciones.py --limit 3       # lote acotado
py main_aceptar_plantaciones.py --fila 7        # solo la fila 7 del Sheet
py main_aceptar_plantaciones.py --mes julio     # filtra col K con ese mes
```

Reporte PDF: `reportes/aceptar_plantaciones_reporte_YYYY-MM-DD.pdf` (acumula
corridas del día). Historial JSON: `aceptar_plantaciones_historial_YYYY-MM-DD.json`.

---

## Confirmado y CALIBRADO EN VIVO (24/06/2026)

**Los tres sub-casos calibrados y verificados (ARME en ACEP):**

| Caso | Fila | ARRE | ARME |
|---|---|---|---|
| A | 588 | `408339583` | `408339644` |
| B | 490 (aviso S00521985/26) | `408339787` | `408339788` |
| C | 383 | `408277390` (existente) | `408339789` (+ clave col W) |

Detalles SAP calibrados:

- **Status `ACEP`** = "Medición Aceptada", **núm 80**, en la tabla "Status con
  núm.clasif." del ARME (esquema `PM-ORD10` "Subórdenes MAYEP: Arbolado").
  **Aparece recién después de pasar a TFIN** y queda debajo de CANC, fuera de las
  filas visibles → se selecciona con un setter que **scrollea** la tabla
  (`_fijar_status_orden_scroll`). El ARME va `INIC → EJEC → TFIN → ACEP`.
- **Ampliación**: el `ctxtAFVGD-SLWID` viene precargado en `ARB-DG`; igual hay que
  mandar **Enter** para activar los campos de usuario antes de escribir la especie
  en `ctxtAFVGD-USR00`. Además **`USR00` tiene largo máximo 20**: las especies más
  largas (ej. "Jacaranda mimosifolia" = 21) hacían fallar con "invalid argument";
  ahora se **truncan a 20** automáticamente (igual que al pegar a mano).
- **El ARME hereda la ampliación de la ARRE** al crearse (orden de referencia =
  ARRE). Por eso ACEP ("Medición Aceptada") funciona: el ARME ya trae la medición
  ARB-DG con la especie. Si la ARRE se crea con la ampliación vacía, el ARME hereda
  vacío y NO se puede aceptar ("Se debe guardar la orden con la ampliación ARB-DG
  antes de realizar el cambio de estado").
- **Caso C — clave de col W**: se agrega desde el ARME (IW36), no desde la ARRE
  (Guido: "es lo mismo que por IW32; lo expliqué así para no entrar en el ARRE").
- **col K**: nombre de mes en minúscula (`junio` ×112, `diciembre` ×14) —
  filtro "contiene" normalizado, OK.
- **col F (estado final)**: el Sheet real usa **`REOK`** (384 filas), no "REOC"
  (era mala transcripción). Procesables = `INIC / PROG / ""`; quedan fuera
  `REOK / OPER / CANC`.
- **Ampliación sobre la 1ª clave**: confirmado por la imagen de la videollamada
  (IW31 "Crear Arbolado - Orden de Replanteo", op 0010 = clave de col V con el
  texto/ampliación, op 0020 = clave de col W; duración 1H cada una).

## Calibrado en vivo (27/07/2026) — Caso D + campo clasif. obligatorio

**Caso D, 2/2 OK** (las únicas de julio en `OPER`), ambos verificados en `ACEP`:

| Fila | Dirección | ARRE | ARME aceptado |
|---|---|---|---|
| 485 | GUATEMALA 4531 | 408333152 | `408333153` |
| 486 | GUATEMALA 4515 LD1 | 408333154 | `408333155` |

Estado real de esos ARMEs antes de tocarlos (leído con IW33): status usuario `EJEC`,
status sistema `LIB. KKMP PREC`, `INGPR = ARC`, ampliación `AFVGD-SLWID` **vacía** —
exactamente lo que deja "agrandar plantera".

**Bug de raíz encontrado en el Caso C (no era del D):** la fila 472 (`JUNCAL 3353`,
ARRE `408313149` de **abril**) fallaba siempre con "ARME vacío / probable falso positivo
IW36". Instrumentando el IW36 paso a paso apareció el motivo real en la barra al grabar:

```
Campo clasificación (solapa emplazamiento) obligatorio.
```

El ARME **hereda** el campo clasif. (`ILOA-EQFNR`, MM/AAAA) de su ARRE, pero cuando la
ARRE es de un mes viejo nace vacío y SAP rechaza el Grabar — la orden queda en pantalla
sin número y el flujo lo leía como falso positivo. Fix: **`_asegurar_emplazamiento`**,
que antes de grabar completa el campo con el mes en curso **solo si está vacío** (si lo
heredó, se respeta). Aplicado al ARME de todos los casos (A/B/C) y al Caso D. Además, el
`crear_arme_iw36_aceptado` ahora **loguea el mensaje de SAP** cuando no obtiene número,
en vez de dejar solo "ARME vacío". Con el fix, la fila 472 cargó: ARME **`408353750`**
(ACEP), col F = REOK.

## Pendiente

- **Commitear en git** y, si Guido quiere, sumar al cronograma / Task Scheduler.
- (Eventual) corrida masiva del resto de junio una vez que Ale/Guido completen
  las filas con col V rota (`#N/A`).

## Resuelto

- **Fila 586** (primera prueba, había quedado incompleta): reparada con
  `_reparar_586.py` → ARRE `408339536` con especie + ARME `408339537` en ACEP.
- **Fila 516** (aviso `S00630286/26`, BULNES 1955), antes en `skip` por estar
  mal clasificada (prestación `6.11` = EXTRACCIÓN). El 25/06/2026 Guido/Ale
  indicaron cambiar la prestación a `6.10` (PLANTACIONES) en IW22 > Prestaciones.
  Hecho con `_cambiar_prestacion.py` (`6.11` → `6.10`, grabado y verificado) y
  luego cargada por el flujo normal (caso B) → ARRE `408340552` / ARME
  `408340554` (ACEP), Drive col F = REOK. Ver sesión 29.

---

## Transcripción de la videollamada (24/06/2026)

> **Tema:** SAP order creation workflow — plantations with liquidation setup.
> **Nota:** este flujo se llama "aceptar plantaciones" porque la orden ya está
> lista para liquidar/pagar y se acepta en el mismo paso. Igual a corte de raíz
> y a extracciones; solo cambian las claves y posiciones del Drive.

**Filtro:** solapa PLANTACIONES, filtrar por col K (Mes de Liquidación) = el mes
en el que estemos (ej junio). Hay filas con número de aviso, otras sin aviso
(crear la orden directo) y otras que ya tienen ARRE (solo falta el ARME).

**Con número de aviso (IW22):** copiar el aviso (col C), ir al IW22, pegar,
entrar. Cambiar el status del aviso INIC → PLAN → VERI (y volver). En orden,
"crear". Guardar y volver a entrar al aviso. Ir a orden, ARRE, puesto de
trabajo `C14-0001`, continuar. Clave `MT1`. Fecha de inicio/fin = la del mes
(01/06 al 30/06). Doble Enter. En Oper cargar las claves del Drive: clave de
col V con duración 1, y clave de col W con duración 1. Seleccionar la 1ª fila
(col V), ir a Ampliación, clave de campo `ARB-DG`, Enter, y copiar la especie
de col T. Volver. Chequear emplazamiento 0022, área de empresa C14, y campo de
clasificación = mes a liquidar (06/2026). Status INIC → VERI → PROG. Volver y
grabar. Copiar el nº de ARRE → col D del Drive.

> IW36 (ARME): clase de orden ARME, orden superior = nº de ARRE, orden = nº de
> ARRE. Copiar el título y pegarlo. Clave `MT1`. Grupo plan = **AR3** (porque ya
> vamos a aceptar la orden). Puesto responsable de trabajo = `AR-MA-14`. Status:
> antes íbamos de INIC a EJEC; ahora **de INIC a EJEC, de EJEC a TFIN, y de TFIN
> a ACEP** (la última). Volver, tocar la banderita para liberar la orden, y
> guardar. Copiar el nº de ARME → col E. En col F del estado del Drive poner
> **REOK** (queda en verde).

**Sin número de aviso (IW31):** copiar la dirección de col B. IW31, clase de
orden ARRE, ubicación técnica `B-VP`. Enter. Título = col B + `" PLAN"` (de
plantación). Grupo plan `AR1`. Puesto responsable `C14-0001`. Clave `MT1`.
Fecha 01/06/2026 al 30/06/2026. Enter. Oper: clave de col V dur 1, clave de col
W dur 1. Seleccionar la 1ª fila (col V), Ampliación, clave de campo `ARB-DG`,
Enter, especie de col T. Volver. Como la orden es nueva, no aparecen automáticos
los códigos de Palermo ni C14: emplazamiento 0022 (Palermo), área C14, campo de
clasificación 06/2026. Status INIC → VERI → PROG. Volver, guardar. Copiar nº de
ARRE → col D. IW36 igual que arriba (ARME, AR3, AR-MA-14, status INIC → EJEC →
TFIN → ACEP, liberar, guardar). Copiar nº de ARME → col E, y col F = REOK.

**Con ARRE ya cargada (solo IW36):** entrar directo al IW36 y generarle el ARME
(mismo flujo de aceptación). Tener en cuenta que esas órdenes ya tienen cargada
la clave de col V; habría que agregarles la de col W.

---

## Historial consolidado (movido del CLAUDE.md el 06/08/2026)

Este bloque vivía en el `CLAUDE.md` del proyecto y se cargaba en todas las sesiones. Se movió acá,
que es donde corresponde: se lee cuando se toca este flujo.

### Qué es y con qué NO confundirlo (sesión 25, 24/06/2026)
Comparte la solapa `PLANTACIONES` del Drive con `main_plantaciones.py`, pero es **otro flujo**:
estas órdenes ya están listas para liquidar/pagar y se **aceptan** en el mismo paso. De cara al
cliente se llama **"Plantaciones"** (mientras que `main_plantaciones.py` es "Agrandar plantera").

Cuando el usuario diga "corrida de aceptar plantaciones" se usa **únicamente**
`main_aceptar_plantaciones.py` + `aceptar_plantaciones_client.py` + `sap_aceptar_plantaciones.py` +
`report_aceptar_plantaciones_pdf.py` + `skip_aceptar_plantaciones.txt`.

**Filtro:** col K (Mes de Liquidación) contiene el mes en curso + col F NO terminal (se procesa
todo salvo `REOK` / `CANC`; ver sesión 38).

**Deltas vs "agrandar plantera":** Oper con claves de **col V (1ª) + col W (2ª), duración 1 fija**;
**Ampliación** `ARB-DG` → especie de **col T** (`USR00`) sobre la 1ª clave; **título IW31 = col B +
" PLAN"**; **grupo plan ARME = `AR3`** (no `ARC`); **status ARME = INIC→EJEC→TFIN→ACEP** + liberar
(acepta la orden); **estado final col F = `REOK`** (no `OPER`).

Resto igual: ARRE = `ARRE` / `B-VP` / `AR1` / `C14-0001` / `MT1`, status INIC→VERI→PROG;
emplazamiento `0022`/`C14` + clasif. MM/AAAA; ARME `MT1` / `AR-MA-14`; defensa anti-falso-positivo
IW36; escritura defensiva al Drive. El lector saltea filas A/B con col V rota (`#N/A` / vacía).

**Caso C:** la ARRE ya tiene la clave de col V; el flujo le agrega la clave de **col W en la pestaña
Oper del ARME** al crearlo en IW36. Guido, 24/06/2026: *"se puede poner la clave tranquilamente
desde el ARME, para no entrar en el ARRE"* — equivale a hacerlo por IW32.

### Detalles SAP calibrados (24/06/2026)
- **`ACEP`** = "Medición Aceptada", **núm 80**, en la tabla "con núm.clasif." del ARME (esquema
  `PM-ORD10`). Aparece **después de TFIN** y queda fuera de la ventana visible → se setea con
  `_fijar_status_orden_scroll`, que scrollea la tabla.
- La **ampliación** requiere mandar Enter aunque `SLWID` venga en `ARB-DG`, y **`USR00` tiene un
  máximo de 20 caracteres** → la especie se trunca a 20.
- El **ARME hereda la ampliación de la ARRE** al crearse (por eso `ACEP` funciona). Si la ARRE tiene
  la ampliación vacía, el ARME no se puede aceptar.
- El **título tiene tope de 40 chars** (`KTEXT`) → `_set_ktext` lo trunca a `MaxLength`. Era la causa
  del fallo de las filas 713/750 ("Cabecera central").

**Dry-run del 24/06/2026:** 91 filas de junio (89 A / 8 B / 11 C, 17 rotas salteadas). La col K es el
nombre del mes en minúscula; la col F real usa `REOK`, no "REOC".

**Los 3 casos calibrados en vivo el 24/06/2026:** caso A fila 588 → `408339583`/`408339644`; caso B
fila 490, aviso `S00521985/26` → `408339787`/`408339788`; caso C fila 383 → ARME `408339789` sobre
la ARRE existente `408277390` + clave de col W. Los 3 ARMEs verificados en `ACEP`. La fila 586 se
reparó con `_reparar_586.py`.

**Corrida masiva de junio (24/06/2026): 90/91 filas elegibles OK.** Commiteado y pusheado a `main`.

### Fila 516 — prestación mal clasificada (sesión 29, 25/06/2026)
El aviso `S00630286/26` estaba mal clasificado con prestación **6.11 (EXTRACCIÓN)**. Guido/Ale
indicaron cambiarla a **6.10 (PLANTACIÓN)** en IW22 > Prestaciones. Hecho con `_cambiar_prestacion.py`
y luego cargada por el flujo normal (caso B) → ARRE `408340552` / ARME `408340554` (`ACEP`), col F =
`REOK`. Ya no está en el skip. Ver `cambiar-prestacion.md`.

Robustez agregada en esa sesión: el caso B reintenta el popup de clase de orden; flag
`--parar-en-error`; `_cargar_skip` soporta comentarios inline.

### Multi-aviso en la col C (sesión 37, 24/07/2026)
Guido confirmó que cuando una fila trae varios avisos en la col C separados por espacio (ej.
`S00386034/26 S00386019/26`), para IW22 va **uno solo y da igual cuál**. El lector toma el primero
automáticamente (`_primer_aviso`, por regex `SXXXXXXXX/YY`, en `aceptar_plantaciones_client.py`);
antes esas filas se trababan o iban al skip. Aplica al detector de caso **y** al clustering.

Con eso + la col V ya corregida por Ale se cargaron 3 filas de julio que habían quedado colgadas:
**827 Vidt 1690** (ARRE `408353200` / ARME `408353201`), **833 Vidt 1908**
(`408353202`/`408353203`) y **465 CABRERA 5793** (`408353204`/`408353205`), las 3 REOK/ACEP.

**El cambio es SÓLO de este flujo:** "agrandar plantera" (`main_plantaciones.py`) sigue sin
multi-aviso.

### Caso D — aceptar un ARME que YA existe (sesión 38, 27/07/2026)
Guido: *"se acepta todo lo que tenga mes de liquidación en curso"* → el filtro de col F pasó de
lista blanca (`INIC`/`PROG`/`""`) a **lista negra** (`ESTADOS_TERMINALES = {reok, canc, anul}` +
`_es_procesable`), así entran `OPER` y `OPER S/VISUALIZACION`.

Esas filas **ya tienen ARRE y ARME** (las cargó "agrandar plantera", que deja el ARME en `EJEC`,
`INGPR=ARC`, sin ampliación y ya liberado) → **Caso D**: `aceptar_arme_existente` abre el ARME en
**IW32** y hace, en este orden: **(1)** ampliación `ARB-DG` con la especie de col T, **(2)** `INGPR`
→ **`AR3`**, **(3)** status `EJEC → TFIN → ACEP`, grabar.

**No libera** (ya está en `LIB`) y **verifica el `ACEP` releyendo en IW33**; si no quedó aceptado
NO toca el Drive. Una fila con ARME pero sin ARRE cae en `INDEFINIDO` **a propósito**: si cayera en
A/B duplicaría la orden.

Calibrado 2/2 en vivo: filas 485 (ARME `408333153`) y 486 (`408333155`).

**Bug de raíz del Caso C arreglado de paso:** el ARME hereda el campo clasif. de Emplaz.
(`ILOA-EQFNR`) de su ARRE, pero si la ARRE es de un mes viejo nace vacío y SAP rechaza el Grabar con
*"Campo clasificación (solapa emplazamiento) obligatorio."* — la orden quedaba sin número y el flujo
lo reportaba como "falso positivo IW36". Fix: `_asegurar_emplazamiento` (completa con el mes en curso
**sólo si está vacío**) + ahora se loguea el mensaje real de SAP. Con eso cargó la fila 472 → ARME
`408353750`.
