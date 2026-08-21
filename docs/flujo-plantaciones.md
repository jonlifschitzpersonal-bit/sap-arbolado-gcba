# Flujo PLANTACIONES — GCBA Arbolado

> **Este flujo es exclusivo de PLANTACIONES (apertura y cierre de plantera).
> NO mezclar con puntuales (`main.py`) ni con campaña (`_campana_a_poda.py`).
> Cuando el usuario pida "corrida de plantaciones" → usar SOLO
> `main_plantaciones.py`.**

Documentado tras la videollamada con Guido del **05/06/2026**. Fuente de
verdad del proceso: ver "Transcripción" al final de este archivo.

---

## Archivos del flujo

| Archivo | Rol |
|---|---|
| `plantaciones_client.py` | Lectura/escritura de la solapa PLANTACIONES del Drive |
| `sap_plantaciones.py`    | Flujo SAP — IW31 (Caso A), IW22 (Caso B), IW36 (todos los casos) |
| `main_plantaciones.py`   | Orquestador — filtros, skip, reporte, manejo de errores |
| `report_plantaciones_pdf.py` | Reporte PDF separado del de puntuales |
| `skip_plantaciones.txt`  | Filas a saltear (separado del `skip_avisos.txt` de puntuales) |
| `docs/flujo-plantaciones.md` | Este archivo |

---

## Solapa Drive — estructura

| Fila | Contenido |
|---|---|
| 1 | Banner azul (descartable) |
| 2 | Encabezados (n / Direccion / Aviso / ARRE / ARME / Estado SAP / ...) |
| 3 | Banner intermedio "DIRECCIONES LIQUIDADAS PARA REMPLAZAR" (descartable) |
| 4+ | Datos |

### Columnas usadas por el flujo

> ⚠️ **Las columnas se resuelven POR HEADER, no por posición fija** (desde la sesión 36,
> 17/07/2026). El 17/07 insertaron columnas nuevas y todo el bloque de Oper se corrió +1
> → el flujo falló 24/24 leyendo la columna equivocada. `plantaciones_client.resolver_columnas`
> ahora busca cada campo por el nombre del header (normalizado) y revienta con `ColumnasError`
> si falta alguno. Las letras de abajo son las **actuales** (17/07/2026), pueden volver a
> moverse — lo estable es el **nombre del header**.

| Header (estable) | Col actual | Uso |
|---|---|---|
| n          | A  | nº interno (no se usa) |
| Direccion  | B  | título de la orden (se pega tal cual, sin sufijo) |
| Aviso      | C  | nº de aviso (puede estar vacío) — formato `SXXXXXXXX/YY` |
| ARRE       | D  | nº de orden ARRE (vacío si no fue creada) |
| ARME       | E  | nº de ARME (vacío si no fue creado) |
| Estado SAP | F  | INIC / PROG / vacío = a procesar &nbsp;·&nbsp; OPER = cerrado |
| Fecha de liberacion de orden | L | driver del filtro principal |
| Cant       | Y  | cantidad/duración para la 1ª clave de Oper |
| Clave Modelo (a la derecha de `Cant`) | Z | 1ª clave de Oper |
| Cantidad   | AB | cantidad/duración para la 2ª clave de Oper |
| Clave Modelo (a la derecha de `Cantidad`) | AC | 2ª clave de Oper |

**Nota sobre las claves de Oper:** el header "Clave Modelo" aparece 3 veces en la solapa
(col V de otro bloque + las 2 de Oper), así que la clave NO se resuelve por nombre sino por
**adyacencia**: es la columna inmediatamente a la derecha de la cantidad (`Cant` → 1ª clave,
`Cantidad` → 2ª clave). Columnas nuevas que aparecieron y HOY no se cargan (a confirmar con
Guido si son operaciones): `MO PLANTACION`, `Apertura` (SI/no), `Otros`, `M2 AR-RV35`,
`m lineal (AR-RV37)`.

---

## Filtro principal

```
col L (Fecha de liberación)   ==  fecha de HOY  (default; configurable con --fecha)
AND col F (Estado SAP)        ∈   { INIC, PROG, "" }
```

`OPER` queda fuera (ya está cerrado). Si después aparecen otros estados de
col F que no calzan, ajustar `ESTADOS_PROCESABLES` en `plantaciones_client.py`.

---

## Sub-casos (resueltos por `FilaPlantacion.caso()`)

| Caso | Detector (Drive) | Flujo SAP |
|---|---|---|
| **A** | col C vacía **y** col D vacía | **IW31** (crear orden) + **IW36** (ARME) |
| **B** | col C llena **y** col D vacía | **IW22** (crear orden desde aviso) + **IW36** (ARME) |
| **C** | col D llena **y** col E vacía | sólo **IW36** (la orden ARRE ya existe) |

Al terminar OK: col D = orden, col E = ARME, col F = **`OPER`**.

### Agrupación en clusters (sesión 14 — 05/06/2026)

Igual que en puntuales (1 aviso = 1 orden = 1 ARME = N filas del Drive),
en plantaciones varias filas pueden compartir un mismo aviso/orden cuando
una "manzana" tiene varias posiciones (ej. CABRERA 3500 / 3626 LA1 / LA2 / LA3 / LA4).
`main_plantaciones.py` agrupa las filas en **clusters** antes de tocar SAP:

| Caso | Key del cluster |
|---|---|
| A | `A:row{N}` (cada fila es su propio cluster) |
| B | `B:{nº de aviso}` |
| C | `C:{nº de orden ARRE}` |

La **fila representante** (la primera del cluster en el orden del Sheet)
es la que dispara la carga real en SAP. Las otras filas del cluster reciben
los mismos `D` (excepto en Caso C donde la orden ya estaba) y `E`+`F=OPER`.

Sin esta agrupación, SAP rechazaría las filas repetidas con "esta orden ya
tiene suborden" → falso negativo (incidente del 05/06/2026 con las filas
461-465 de la manzana CABRERA, que tuvimos que rellenar a mano).

---

## Constantes SAP (confirmadas con Guido 05/06/2026)

| Campo | Valor |
|---|---|
| Clase de orden | `ARRE` |
| Ubicación técnica (IW31) | `B-VP` (texto fijo) |
| Puesto trab. responsable | `C14-0001` |
| Cl. actv. PM (ILART) | `MT1` |
| Grupo planificador ARRE (INGPR) | `AR1` |
| Status orden ARRE | `INIC → VERI → PROG` |
| Emplazamiento | `0022` (precargado) + campo clasif. = `MM/AAAA` mes actual |
| **Sin Ampliación** (no se entra a la pantalla) | — |
| **Sin parche defensivo de INGRP** del aviso en Caso B | — (Guido no lo mencionó) |
| Clase de orden ARME | `ARME` |
| Cl. actv. PM ARME | `MT1` |
| Grupo planificador ARME | `ARC` |
| Resp. pto. trab. ARME | `AR-MA-14` |
| Status ARME | `INIC → EJEC` + liberar (menú Orden > Liberar) + grabar |

**Diferencias clave vs Puntuales** (para no confundirlos):

| | Puntuales | Plantaciones |
|---|---|---|
| Cl.actv.PM | `PPU` | `MT1` |
| Grupo plan ARRE | (no se toca) | `AR1` |
| Claves de Oper. | col U + col V (duración=1) | col Y + col AB (duración = col X / col AA) |
| Drive: orden ARRE | col C | col **D** |
| Drive: ARME | col D | col **E** |
| Drive: estado final | `PROG` | **`OPER`** |
| Filtro | col E = `INIC` + col O válida | col L = hoy + col F ∈ {INIC, PROG, ""} |
| Ampliación (especie + altura) | Sí, por cada U | **No** |
| Título de la orden | título original + `" PPU"` | literal de col B (sin sufijo) |
| Sufijo en Caso B (con aviso) | sí | **no se modifica el título del aviso** |

---

## Uso

```sh
py main_plantaciones.py                  # corrida normal del día (col L = hoy)
py main_plantaciones.py --dry-run        # lista qué procesaría sin tocar nada
py main_plantaciones.py --limit 3        # lote acotado
py main_plantaciones.py --fila 7         # solo la fila 7 del Sheet
py main_plantaciones.py --fecha 2026-06-05
                                         # filtra col L con esa fecha (default = hoy)
```

Reporte PDF: `reportes/plantaciones_reporte_YYYY-MM-DD.pdf` (acumula
corridas del mismo día). Historial JSON: `plantaciones_historial_YYYY-MM-DD.json`.

---

## Pendientes / a confirmar con Guido

- **Caso B**: cuando aparezca el primer aviso con col C llena, validar paso
  a paso. La transcripción dice que el paso extra es solo "INIC→PLAN→VERI +
  guardar + reabrir + crear orden con ícono"; el resto del flujo se reusa
  igual que en Caso A.
- **Filas con `REOK` en col F**: están fuera del filtro actual
  (`ESTADOS_PROCESABLES`). Confirmar con Guido si en algún momento hay que
  procesarlas o son "ya hechas" de otro proceso.
- **`INGRP` defensivo del aviso (Caso B)**: no se aplica. Si el popup
  *"Las prestaciones no corresponden al Grp. Planif seleccionado"* aparece
  en el primer Caso B real, evaluar si forzar `INGRP=AR1` antes de guardar
  (como hicimos en puntuales con `ARP` — sesión 13).
- **Falso positivo IW36** (sesión 12 de puntuales): defendido en
  `crear_arme_iw36` con `numero_arme == numero_orden → ""`. Si dispara,
  `main_plantaciones.py` escribe sólo col D, deja col E vacía y col F en
  `PROG` para que la próxima corrida lo levante como Caso C.

---

## Transcripción de la videollamada (05/06/2026)

> **Tema:** Order loading workflow — plantations, notices, and system steps with Guido.
> **Mis notas:** En el medio del flujo puede aparecer un popup de "Tomar texto
> estándar", hay que ponerle siempre que **sí**.

**Guido:** Bueno, lo que tiene que cargar ahora son las plantaciones, que son
apertura y cierre de plantera. Para ver cuáles tendríamos que cargar, yo filtro
el Excel por la columna L, que es la fecha de liberación de orden, y le pongo
la fecha del día (en este caso 5/6). Son todas estas las que hay que cargar.
Siempre lo que vamos a buscar es liberarle la orden a la empresa para que
ejecute el trabajo y pasarlo a OPER.

> Las que ya están pasadas a OPER, listo. Las que están en PROG tienen sólo
> la ARRE. Las que tienen nada más número de aviso. Y las que directamente
> no tienen número de aviso — esas hay que crearles la orden desde IW31.

**Yo:** ¿Qué diferencia hay entre las que tienen aviso y las que no?

**Guido:** No, es lo mismo. La diferencia es que las que tienen aviso, la
orden se crea desde el aviso (IW22). Las que no tienen aviso, se crea
directamente desde IW31. Y las que ya tienen ARRE, sólo hay que copiar la
ARRE, ir al IW36 y crearle el ARME.

### Caso A — crear desde cero (IW31)

> Copiamos el nombre/dirección de la columna B. Vamos al IW31. En "Clase de
> orden" va ARRE, en "Ubicación técnica" va **B-VP** (texto fijo). Enter. En
> el título pegamos el título de la col B del Drive. En "Grupo plan" va
> **AR1**. En "Responsable puesto de trabajo" va **C14-0001** (con tres
> ceros). En "Clave act. PM" va **MT1**. La fecha siempre es del mes en
> curso (01/06 al 30/06). Doble Enter para que tome la fecha.
>
> Vamos a Oper. Cargamos la clave de la **col Y**, y la cantidad de la
> **col X** en duración. Después la clave de la **col AB** y la cantidad
> de la **col AA** en duración. Enter. Acá ponemos que sí siempre (popup).
>
> Vamos a Emplaz. Ya viene cargado `0022 área de empresas C14`. En "Campo de
> clasificación" ponemos la fecha que vamos a liquidar la orden (`06/2026`).
>
> Antes de guardar cambiamos el status: de INIC pasamos a VERI (doble clic),
> de VERI pasamos a PROG (doble clic). Volvemos atrás con el botón verde y
> grabamos. Copiamos el número de ARRE → col D del Drive.

### IW36 — ARME (todos los casos)

> Vamos al IW36. Clase de orden = ARME. Orden superior = el nº de ARRE.
> Orden = el mismo nº. Enter. Acá ponemos que sí (popup).
>
> Copiamos el título y lo pegamos en el título de la orden. Clave act. =
> **MT1**. Grupo plan = **ARC**. Responsable pto. trab. = **AR-MA-14**.
>
> Cambiamos el estado de INIC a EJEC (doble clic). Volvemos atrás. Tocamos
> la **banderita** para liberar la orden. Grabamos la orden. Copiamos el
> nº de ARME → col E del Drive.
>
> Por último cambiamos el estado en el Drive (col F) a **OPER**.

### Caso B — fila con número de aviso

> Lo mismo que A pero el paso extra al principio: copiamos el nº de aviso y
> nos metemos al IW22. Pegamos el aviso. Cambiamos el status del aviso de
> INIC → PLAN → VERI (doble clic en cada uno). Volvemos atrás, grabamos.
> Volvemos a entrar al aviso. Ahora sí, en la fila de "Orden" tocamos el
> botón crear. Se abre el popup de clase de orden: ARRE / C14-0001.
> Continuar, doble Enter y entra a la orden. Y desde ahí la carga es **igual
> a Caso A** (mismo Cl.actv.PM = MT1, mismas claves Y/X y AB/AA, etc.).

### Caso C — sólo ARME

> Ya tienen la ARRE. Hay que hacerle el ARME. Copiar la ARRE, ir al IW36 y
> hacer exactamente el flujo de IW36 (idéntico a los otros casos).

### Comentarios de cierre

**Yo:** ¿Este flujo es muy parecido al de puntuales?

**Guido:** Sí, las cargas son iguales: desde crear la orden hasta hacerle la
regla son los mismos pasos. Lo único que cambia entre prestaciones es la
clave de actividad — en puntuales es PPU, acá es MT1 — y el grupo plan.
Después en la ARRE siempre es AR1 + C14-0001, y en el ARME siempre ARC +
AR-MA-14, en cualquier prestación.

---

## Historial consolidado (movido del CLAUDE.md el 06/08/2026)

Este bloque vivía en el `CLAUDE.md` del proyecto y se cargaba en todas las sesiones. Se movió acá,
que es donde corresponde: se lee cuando se toca este flujo.

### Qué es este flujo y con qué NO confundirlo
Flujo dedicado a la solapa `PLANTACIONES` del Drive: **apertura y cierre de plantera**. De cara al
cliente se llama **"Agrandar plantera"**. Cuando el usuario diga "corrida de plantaciones" se usa
**únicamente** `main_plantaciones.py` (orquestador) + `plantaciones_client.py` (Drive) +
`sap_plantaciones.py` (SAP, cubre IW31/IW22/IW36 según sub-caso) + `report_plantaciones_pdf.py`
(PDF separado en `reportes/plantaciones_reporte_YYYY-MM-DD.pdf`) + `skip_plantaciones.txt`.

**NO mezclar con puntuales ni con campaña, y NO mezclar con "Plantaciones" (aceptación)**, que es
`main_aceptar_plantaciones.py` y comparte la misma solapa del Drive.

Filtro: col L = hoy + col F ∈ {`INIC`, `PROG`, `""`}. Sub-casos A/B/C. Constantes `MT1` / `AR1` /
`ARC` / `AR-MA-14` / `B-VP`. Estado final = `OPER`. Confirmado con Guido el 05/06/2026.

### Fallo 24/24 por corrimiento de columnas (sesión 36, 17/07/2026)
El flujo falló **24 de 24** en la corrida automática porque insertaron columnas nuevas en la solapa
y el bloque de Oper se corrió +1: el código leía por índice fijo la columna equivocada y SAP tiraba
`Entrada sólo en la forma _.__~,_`.

**Fix:** `plantaciones_client` resuelve ahora las columnas **por header**
(`resolver_columnas` / `ColsPlant` / `ColumnasError`), y las claves de Oper **por adyacencia** a
`Cant` / `Cantidad`, porque el header "Clave Modelo" está repetido 3 veces y no sirve como ancla.

Layout al momento del fix: `Cant`=Y / `Clave`=Z + `Cantidad`=AB / `Clave`=AC.

Ese día se cargaron 13/13 filas limpias. Las filas 502 (doble aviso) y 843–852 (col C = "Aperturas
Sharon") fueron al skip por datos rotos, para que las corrija Guido.

### Pendiente conocido — skip desincronizado (sesión 37, 24/07/2026)
`skip_plantaciones.txt` quedó desincronizado por corrimiento de filas: apunta a 502 y 843–852, pero
las filas rotas reales pasaron a ser 481 y 722–731. **Follow-up pendiente.**

Ojo también: el **multi-aviso en la col C** (varios avisos separados por espacio) se implementó
**sólo** en aceptar-plantaciones. Este flujo sigue sin soportarlo.

---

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
