# Flujo REPOSICIONES — GCBA Arbolado

> **Flujo NUEVO y SEPARADO.** Es el **tercero** que lee la solapa `PLANTACIONES`, junto con
> *Agrandar plantera* (`main_plantaciones.py`) y *Plantaciones* (`main_aceptar_plantaciones.py`).
> Comparten la solapa pero son cosas distintas, con filtros, constantes y estado final propios.
> Cuando el usuario pida "corrida de reposiciones" → usar **SOLO** `main_reposiciones.py`.
> **NO mezclar** con los otros dos.

> **Nació como corrida ÚNICA y hoy es semanal.** Guido, 10/08/2026: *"es para hacerlo una vez sola
> nada más, porque hay un montón y ya esto no se hace más"* — y así se corrió, a mano y supervisada.
> Desde el **01/09/2026** (decisión de Jonathan) quedó **programada los lunes 09:00**, para que un
> lote nuevo se cargue solo en vez de esperar a que alguien se acuerde: `run_reposiciones.bat` +
> tarea `ArboladoGCBA_Reposiciones_Semanal`, con ancla en el watchdog (Canal C, cadencia semanal) y
> en el watcher (Canal A, `reposiciones.log`), y ya entraba en el reporte diario consolidado.
> Un lunes sin lote nuevo da 0 pendientes, verifica la estructura y termina en segundos.
> El **segundo lote —14 filas— se cargó a mano el 01/09/2026, 14/14**: ver el final de este archivo.

Documentado tras la videollamada con Guido del 10/08/2026 (transcripción al final).

---

## Archivos del flujo

| Archivo | Rol |
|---|---|
| `reposiciones_client.py` | Lectura y escritura del Drive. Resuelve columnas por header |
| `sap_reposiciones.py` | Motor SAP: IW31 (ARRE) + IW36 (ARME aceptado) + relectura en IW33 |
| `main_reposiciones.py` | Orquestador. Filtros, skip, reporte |
| `report_reposiciones_pdf.py` | PDF + historial JSON del día |
| `skip_reposiciones.txt` | Skip list |
| `_inspect_reposiciones.py` | Diagnóstico read-only del lote (no toca SAP ni escribe) |
| `reposiciones_ordenes.json` | Memoria anti-duplicado. **No borrar** |
| `reposiciones.log` | Log propio (no `arbolado.log`, para no ensuciar el watcher) |
| `docs/flujo-reposiciones.md` | Este archivo |

Se reusan sin duplicar: `_estructura.py` y los helpers de `sap_client.py`.

---

## Solapa Drive (PLANTACIONES) — columnas usadas

Las columnas se resuelven **por nombre de header**, nunca por posición. Las letras de abajo son
dónde estaban el 10/08/2026, a título informativo.

| Col | Header | Uso |
|---|---|---|
| B | `Direccion` | Título de la orden. Es también la identidad de la fila al escribir |
| C | `Aviso` | Sólo informativo, y para el skip. **El flujo no lo usa: la orden se crea siempre por IW31, nunca por IW22, tenga aviso o no** |
| D | `ARRE` | Se lee para la guarda anti-duplicado y **es donde se escribe el nº de ARME** |
| E | `ARME` | Se lee para la guarda anti-duplicado. **No se escribe** |
| F | `Estado \nSAP` | Filtro (`INIC`) y estado final (`REOK`) |
| P | `Observaciones` | **Driver del filtro** (`reposición realizada`) |
| T | `Especie` | Ampliación (ARB-DG → USR00) |
| V | `Clave modelo` | Clave de la operación (`AR-PEC1` / `AR-PEC2` / `AR-PEC3`) |

Headers en la fila 2, datos desde la fila 4 (1 y 3 son banners).

### Dos headers están repetidos en la solapa — cómo se desambiguan

Esto no es un detalle: leer la columna equivocada acá significa cargar una orden con la clave de
otro flujo. Ninguna de las dos reglas usa el número de columna.

- **`Observaciones` aparece dos veces** (col P y col AI). La buena es la de la zona de gestión: se
  toma la que está **a la izquierda de `Especie`**. La otra vive al final, en el bloque del
  formulario de campo (`FOTO PLANILLA` / `IMAGEN` / `realizado` / `Observaciones` / …).
- **`Clave Modelo` aparece tres veces** (col V, Z y AC). Dos son la pareja de una cantidad (`Cant` →
  Z, `Cantidad` → AC) y las usa *agrandar plantera*. La de este flujo es **la suelta**: la que **no**
  tiene una cantidad inmediatamente a su izquierda — la que Guido llamó *"la columna ve corta"*.

Si alguna de las dos reglas queda ambigua (dos candidatas, o ninguna), el flujo **revienta con
`ColumnasError`** y no procesa nada. Nunca adivina.

---

## Filtro principal

```
col Observaciones == "reposicion realizada"     (normalizado: sin tildes, MAYÚS, espacios colapsados)
AND col Estado SAP == "INIC"
AND col Direccion  no vacía
AND col ARRE y col ARME vacías                  <- guarda anti-duplicado (Sheet)
AND la dirección no está en reposiciones_ordenes.json   <- guarda anti-duplicado (local)
    (salvo que esa orden, completa, ya esté anotada en otra fila: ver abajo)
AND col Clave modelo válida                     (no vacía, no #N/A / #REF!)
```

La comparación de `Observaciones` es por **igualdad**, no por "contiene". La columna es texto libre
escrito por una persona y hay observaciones que hablan de una reposición que **no** hay que cargar
(`"ya fue realizado y liquidado"`, `"realizada y marcado con otro ARME"`). Las filas en `INIC` cuya
observación menciona una reposición pero no matchea exacto se **listan en el log** para revisión
manual — no se cargan solas ni se descartan en silencio.

**Desde el 04/12/2026 esa lista va al PDF de Guido** (WARNING): antes era INFO y no la veía nadie
(12 filas ese día, de `"reposicion"` a `"REQUIERE REPOSICION DE EJEMPLAR"`). Si la reposición ya se
hizo, se cambia la observación a `REPOSICION REALIZADA` y entra el lunes siguiente. Las que dicen
**`NO ES REPOSICION`** no se listan: ya son la respuesta de Ale (5 filas). Ídem la fila marcada
como reposición pero **sin dirección**: va al PDF con el **N° de la col A** (`n`, opcional), porque
no tiene otro dato que la identifique. Lo traduce `..\_alertas\incidencias.py` y lo fijan
`test_canal_reposicion_sin_direccion.py` y `test_canal_reposiciones_agrupadas.py`.

---

## Las dos guardas anti-duplicado

Una orden de más se liquida y se paga, así que hacen falta las dos.

1. **El Sheet.** Si la fila ya tiene algo en `ARRE` o en `ARME`, no se toca.
2. **`reposiciones_ordenes.json`** — memoria propia, mismo patrón que `eevv_ordenes_por_pdf.json`.
   Se escribe **apenas SAP devuelve el nº de ARRE**, antes de tocar el Drive.

La segunda existe por un agujero concreto: si la ARRE se crea y después falla el IW36, no se escribe
nada en el Drive (anotar un ARME que no existe sería peor). La fila queda en `INIC` con la col D
vacía — **idéntica a una sin procesar** — y la corrida siguiente crearía una ARRE duplicada. El
registro se acuerda aunque el Sheet no.

Cuando eso pasa, la fila queda listada en el log con su dirección y su ARRE: hay que terminarla a
mano en SAP y anotar el ARME en la col D.

### La misma dirección puede volver como reposición nueva (26/10/2026)

El registro va por dirección, y una dirección puede tener más de una reposición: otro árbol, otra
fecha de plantación, otra fila. Pasó con `Darwin 1601 LA1`, `Darwin 1601 LA4` y `Céspedes 2280
Exacta`: ARRE/ARME del 10/08 (filas 644, 643 y 487, en `REOK`) y recargadas en ago/sep como filas
nuevas con la col D vacía. El registro las frenaba como si fueran la misma orden.

Regla (pedido de Jonathan): **si la orden del registro está completa (ARRE + ARME) y ya figura
anotada en OTRA fila del Sheet** (col `ARRE` o `ARME`), esa orden es de aquella fila y la nueva se
carga con ARRE y ARME propios, fechados en el mes en curso. Queda en el log como `INFO`.

Sigue frenando cuando al registro le falta el ARME (falló el IW36) o cuando su orden no está anotada
en ninguna fila (se cayó antes de escribir al Drive): es el agujero para el que existe.

Al crear la ARRE nueva, `registrar_orden` mueve la orden vieja a `anteriores` de la misma entrada:
mezclar la ARRE nueva con el ARME viejo la haría parecer completa antes del IW36.
Test: `test_reposicion_direccion_repetida.py`.

---

## Constantes SAP

| Campo | Valor | ¿Distinto de *aceptar plantaciones*? |
|---|---|---|
| Clase de orden (IW31) | `ARRE` | no |
| Ubicación técnica | `B-VP` | no |
| Título (KTEXT) | la dirección, **sin sufijo** | **sí** (aquel usa `+ " PLAN"`) |
| Cl.actv.PM (ILART) | `MT1` | no |
| Grupo planificador ARRE (INGPR) | **`ARR`** | **sí** (aquel usa `AR1`) |
| Resp. pto. trabajo (VAPLZ) | `C14-0001` | no |
| Fechas (GSTRP / GLTRP) | 1º y último día del mes en curso | no |
| Operación | **una sola** clave (col V), duración `1` | **sí** (aquel carga dos: col V y col W) |
| Ampliación | `ARB-DG` → especie (col T) en `USR00` | no |
| Emplazamiento | **se escriben los tres**: `0022` (STORT) / `C14` (BEBER) / campo clasif. `MM/AAAA` (EQFNR) | **sí** (allá los dos primeros vienen precargados) |
| Status de la ARRE | `INIC → VERI → PROG` | no |
| Clase de orden (IW36) | `ARME` | no |
| Grupo planificador ARME (INGPR) | **`ARR`** | **sí** (aquel usa `AR3`) |
| Resp. pto. trabajo ARME | `AR-MA-14` | no |
| Status del ARME | `INIC → EJEC → TFIN → ACEP` + liberar | no |
| Estado final en el Drive | col D = **nº de ARME**, col F = `REOK` | **sí** (aquel escribe D=ARRE y E=ARME) |

### El nº de ARME va a la columna D — sí, la que dice `ARRE`

Guido, textual: *"este número de ARME lo pegamos en el Excel… en la columna D"*. Se le mostró el
10/08/2026 que las **302** reposiciones ya cargadas a mano en esa misma solapa tienen la ARRE en la
col D y el ARME en la col E (y que **ninguna** tiene sólo la col D), y **ratificó la decisión**.

Consecuencia a tener presente: la ARRE **no queda en el Sheet**. Su única constancia es
`reportes/reposiciones_historial_AAAA-MM-DD.json` y `reposiciones_ordenes.json`. No borrarlos.

### Estado final `REOK`

Guido no lo dijo en la videollamada. Se eligió `REOK` porque es **terminal para los tres flujos** que
leen esta solapa: sin un estado terminal la fila la volvería a levantar la corrida de las 16:15
(*aceptar plantaciones* filtra por lista negra y agarra todo lo que no sea `REOK`/`CANC`/`ANUL`), y
se crearía un ARME de más.

---

## Uso

```sh
py main_reposiciones.py --dry-run          # lista lo que haría, no toca SAP ni Drive
py main_reposiciones.py --fila 475         # una sola fila
py main_reposiciones.py --limit 5          # lote de prueba
py main_reposiciones.py --parar-en-error   # corta apenas una fila falla
py main_reposiciones.py                    # el lote completo

py _inspect_reposiciones.py                # diagnóstico read-only del lote
```

Salidas: `reposiciones.log`, `reportes/reposiciones_reporte_AAAA-MM-DD.pdf`,
`reportes/reposiciones_historial_AAAA-MM-DD.json`, `reposiciones_ordenes.json`.

**Antes de correr contra SAP a mano:** hay **una sola sesión de SAP GUI** compartida por los tres
proyectos, sus tareas programadas y el keep-alive. Chequear `schtasks /query` — la ventana
**16:00–16:30** es la peligrosa, porque ahí corren los otros dos flujos de esta misma solapa — y
pausar `_sap_keepalive.py`.

**Y en el slot programado de los lunes 09:00, el límite es corte de raíz a las 09:30**: 30 min, y la
ventana previa del supervisor abre 09:15. A ~75 s por fila entran ~10 filas. **Si un lunes aparece un
lote grande, se corre a mano con las tareas que usan SAP pausadas** (o se mueve el horario): dejarlo
corriendo se pisa con corte de raíz, extracciones (10:00) y Rubro B (11:00) sobre la sesión única, y
además el `ExecutionTimeLimit` de la tarea es `PT2H`. Ver `..\..\docs\decisiones.md`.

---

## Lo que Guido dejó a medias en la videollamada — resuelto el 10/08/2026

| # | Qué | Respuesta |
|---|---|---|
| 1 | Grupo planificador (INGPR) de la ARRE: en la llamada alternó entre *"se le va a poner ARR"* y *"se va a poner igual a AR3"* (suenan casi igual al dictado) | **`ARR`** |
| 2 | Grupo planificador del ARME — no lo mencionó al describir el IW36 | **`ARR` también**. Ojo: *aceptar plantaciones* usa `AR3` acá |
| 3 | Las claves que iba a hablar con Alexis | **Ya están cargadas** en la col V de las 177 filas (`AR-PEC1/2/3`). El flujo las toma del Sheet |
| 4 | ¿El título lleva sufijo? | **No.** Va la dirección pelada |
| 5 | La fila 474, que ya tiene ARRE y le falta el ARME | **Se saltea** (la guarda anti-duplicado ya lo hacía) |

`sap_reposiciones.py` tiene `CONSTANTES_CONFIRMADAS = True` desde entonces. Si alguna vez aparece un
campo nuevo sin confirmar, poner el flag en `False`: la corrida **frena antes de abrir SAP**
(exit 3) y el `--dry-run` sigue andando.

### El emplazamiento y el área de empresa hay que escribirlos (calibrado 10/08/2026)

En el flujo gemelo, emplazamiento y área de empresa vienen precargados por la ubicación técnica y
no se tocan. **Acá no.** En la primera carga de prueba (ARRE `408360519`) los dos quedaron
**vacíos**, mientras que la orden que Guido cargó a mano en la demo (ARRE `408360014`) los tiene en
`0022` / `C14` — y ésa era la **única** diferencia entre las dos órdenes, campo por campo.

`_completar_campos_emplazamiento` escribe los tres (`ILOA-STORT`, `ILOA-BEBER`, `ILOA-EQFNR`), cada
uno **sólo si está vacío**. En el ARME los tres se heredan de la ARRE, así que ahí sólo verifica.

---

## El lote se cargó el 10/08/2026 — 177/177

**Ese lote se cerró completo.** Se corrió el mismo día que se escribió y quedó terminado: al cerrar,
las **536** filas de reposición de la solapa estaban en `REOK` y ninguna en `INIC`.

**Pero siguieron entrando filas.** El dry-run del 01/09/2026 (11:33) encontró **14 filas pendientes**
—claves `AR-PEC1`/`AR-PEC2`— acumuladas desde el 10/08. Nadie las estaba cargando: el flujo era a mano
y no se volvió a correr. Por eso pasó a semanal.

## El segundo lote — 14/14 el 01/09/2026

Las 14 no entraban en el slot de los lunes (a ~75 s por fila son ~18 min: arrancando 09:00 terminan
~09:18, ya dentro de la ventana previa del supervisor y a 12 min de corte de raíz), así que se
corrieron **a mano el 01/09 de 12:01 a 12:19**, con `run_reposiciones.bat`, en la ventana libre entre
corte de raíz (12:00, que ese día cerró 12:00:25) y el margen previo de puntuales (12:45). **14/14, sin
un solo error.** ARRE `408368457`…`408368607` / ARME `408368458`…`408368608`.

No hizo falta pausar nada: desde que el keep-alive consulta `entorno.procesos_de_carga()` y
`main_reposiciones.py` está en `SCRIPTS_DE_CARGA`, se calla solo mientras la corrida vive.

Verificado releyendo, que es lo único que vale: cada ARME confirmado en IW33 (`ACEP`) por el propio
motor, una muestra de ARRE y ARME reabierta a mano (ARRE en **`TFIN`** — SAP lo propaga al aceptar el
ARME, es lo normal), las 14 filas del Sheet releídas contra el historial (col D = nº de ARME, col F =
`REOK`) y un `--dry-run` de cierre que da **0 pendientes + estructura OK**.

### Ahora sí hay filas con aviso, y no cambia nada

El lote del 10/08 no tenía ninguna; el del 01/09 trajo tres, una de ellas (fila 450, `VEGA, NICETO,
CNEL. 5032 LD2`) con **dos avisos en la misma celda**. **No se vinculan.** La regla de vinculación del
`CLAUDE.md` raíz es para los flujos que crean la orden **desde el aviso** (IW22); acá la orden nace
suelta en IW31 y la col C es informativa. Precedente: **58 reposiciones ya cerradas en `REOK` tienen
aviso**, incluida la fila 55 con dos avisos en la celda (`S00088043/25 S00088048/25`).

### Diez filas quedaron afuera a propósito

Filas 773, 774, 775, 777, 778, 780, 781, 783, 784 y 789: observación `REPOSICION` a secas, que no es
el valor exacto que pide el filtro. Quedan **listadas en el log** para que Ale las complete en el
Drive — no se cargan solas ni se descartan en silencio. Es el mismo caso que `GUEMES 3602` y
`SCALABRINI ORTIZ, RAUL AV. 2114` en el lote del 10/08.

Ritmo real: ~75 s por fila (38 s el IW31, 30 s el IW36, 6 s la verificación y el Drive). Las 177
llevaron unas 4 horas de reloj, con una caída de SAP en el medio.

> **Si hay que correrlo de nuevo, no dejar la sesión de SAP a mano de nadie.** El 10/08 se cayó a
> las 16:09 en mitad del lote (la sesión había quedado en `ZAVISOSFULL`). Hay **una sola** sesión
> GUI para los tres proyectos: hay que pausar las tareas que la usan y el keep-alive, y no tocar SAP
> mientras corre.

## Estado del lote al escribir el flujo (10/08/2026, antes de cargarlo)

- **536** filas con `Observaciones = "reposición realizada"`: **358** ya cargadas a mano (`REOK`) y
  **178** pendientes (`INIC`).
- De las 178, **177 entran al flujo**. La que queda afuera es **`Acuña de Figueroa Francisco 1437
  Exacta`** (fila 474), que ya tiene la ARRE `408360015` y le falta el ARME → se saltea por la
  guarda anti-duplicado. Hay que terminarla a mano o confirmar con Guido qué hacer.
- Claves (col V): `AR-PEC2` ×132, `AR-PEC1` ×34, `AR-PEC3` ×12. Ninguna vacía ni con `#N/A`.
- **Ninguna** de las 177 tiene aviso → el camino es siempre IW31, nunca IW22.
- Ninguna dirección se repite dentro del lote → la reubicación por contenido al escribir siempre
  encuentra una sola candidata.
- Una dirección supera los 40 caracteres del título (`Figueroa Alcorta Presidente Av 3446 FRENTE1`,
  fila 480) y SAP la va a truncar. Es el comportamiento esperado, queda en el log como warning.
- Dos filas en `INIC` mencionan una reposición sin ser el valor exacto y quedan **fuera** del lote,
  listadas en el log: `GUEMES 3602` (fila 451, *"Reposicion, esta en mantenimiento"*) y
  `SCALABRINI ORTIZ, RAUL AV. 2114` (fila 458, *"REPOSICION"*).

---

## Calibrado en vivo (10/08/2026) — las dos cargas de prueba

La referencia es **la orden que cargó Guido en la demo de la videollamada**: fila 474 del Sheet,
ARRE `408360014` + ARME `408360015`. Dato importante que sale de ahí: **el número que Guido dejó en
la col D (`408360015`) es el del ARME**, no el de la ARRE. Confirma que lo que va a esa columna es
el ARME.

| Campo | Guido (`408360014`) | Robot, 2ª prueba (`408360521`) |
|---|---|---|
| Título | dirección, sin sufijo | ídem |
| Clase / ILART / INGPR | `ARRE` / `MT1` / `ARR` | ídem |
| VAPLZ ARRE / ARME | `C14-0001` / `AR-MA-14` | ídem |
| Ubicación técnica | `B-VP` | ídem |
| Fechas | `01.08.2026` – `31.08.2026` | ídem |
| Operación | `AR-PEC2`, duración 1 | ídem |
| Emplazamiento / área / clasif. | `0022` / `C14` / `08/2026` | ídem |
| Status sistema ARRE / ARME | `ABIE DMNV KKMP PREC` / `LIB. KKMP PREC` | ídem |
| Status usuario ARRE / ARME | **`TFIN`** / `ACEP` | ídem |

> **El status de usuario de la ARRE queda en `TFIN`, no en `PROG`.** El flujo pone `VERI` y después
> `PROG` como dictó Guido, pero al aceptar el ARME (`ACEP`) SAP propaga `TFIN` a la orden madre. La
> orden de Guido quedó igual, así que **es lo normal** — no es un fallo del robot ni hay que
> "arreglarlo".

Las dos corridas de prueba:

| Fila | Dirección | ARRE | ARME | Nota |
|---|---|---|---|---|
| 475 | Acuña de Figueroa Francisco 1785 Exacta | `408360519` | `408360520` | Salió **sin** emplazamiento ni área de empresa (fue lo que destapó el problema). Corregidas con IW32 el mismo día y verificadas releyendo |
| 476 | Guatemala 4391 Exacta | `408360521` | `408360522` | Ya con el fix: idéntica a la de Guido |

## Cómo verificar la primera carga

1. `--dry-run` y contrastar el total con lo que ve Guido filtrando a mano en el Drive.
2. Resolver los pendientes de arriba con Guido y poner `CONSTANTES_CONFIRMADAS = True`.
3. Una sola fila: `py main_reposiciones.py --fila 475 --parar-en-error`, con SAP libre.
4. Abrir la ARRE y el ARME en **IW33** y revisar a mano: título, grupo planificador, la operación
   con su clave y duración 1, la ampliación con la especie, el emplazamiento y los status
   (`PROG` en la ARRE, `ACEP` en el ARME). Que Guido lo valide.
5. `--limit 5`, releer las 5 en SAP, revisar el Sheet.
6. El lote completo, mirando el log.

---

## Transcripción de la videollamada (10/08/2026)

> **Guido:** Bueno, vamos a empezar con esto, reposiciones. Igual es para hacerlo una vez sola nada
> más. Sí, es una vez para ahora, porque hay un montón y ya esto no se hace más.
>
> Como dice, bueno, esto la verdad que es igual a todo lo que venimos haciendo. Literal.
>
> **Jonathan:** ¿Cuál es el flujo más parecido, así lo duplico en base a?
>
> **Guido:** O sea, se va a crear la orden, todo, después el grupo planificador se va a poner igual
> a AR3, se va a aceptar la orden. Lo único que va a cambiar va a ser el… ahora no me acuerdo cómo
> se llama. Que se le va a cambiar un código y se le va a poner ARR. Lo único que va a llevar.
> Después el resto está igual.
>
> Bueno, acá en el Drive de arbolado, en plantaciones, lo filtramos por la columna P, que es
> observaciones, y acá lo vamos a filtrar por "reposición realizada". Acá filtramos también por la
> columna F, los que están ahí en INIC. Y todos estos son los que hay que hacer.
>
> Ahí vamos con uno. Por ejemplo, hay que copiar la dirección de la columna B. Acá ir a SAP, y vamos
> a ir al IW31. Crear la orden. Acá, bueno, clase de orden ARRE, ubicación técnica B-VP, enter, acá
> ya entramos a la orden. Y acá lo que vamos a hacer, vamos a poner el título. Esto es lo único que
> cambia con respecto a las otras cargas: acá en grupo plan va a ir ARR, el puesto responsable
> C14-0001, la clave de actividad MT1, y acá la fecha del mes, uno del ocho al treinta y uno del
> ocho.
>
> Lo que vamos a agregar va a ser… ah, esta no tiene… son las únicas. Bueno, acá vamos a tener que
> agregar la clave de la columna ve corta. Ahora igual voy a hablar con Alexis para ver cuáles son
> las que van acá. Está tomando la fórmula. Bueno, lo hacemos con este de acá abajo. Se copia la
> clave. En duración va uno.
>
> Y acá seleccionás la fila y te vas a ampliación. Acá en ampliación va a ir ARB-DG, y la especie
> del árbol está en la columna T: se copia de la columna T y se pega en especie. Y ahí se vuelve a
> operaciones.
>
> Y en operaciones, lo último que se hace antes de cerrar la orden es ir a emplazamiento, y acá es
> cargar todos los datos. En emplazamiento va 0022, en área de empresa C14, y acá en campo de
> clasificación 08/2026. Y ahí lo que se hace es, se cambia el estatus: de INIC se pasa a VERI, y de
> VERI a PROG. Para atrás, se guarda.
>
> Ahora, ya con el número de orden que tenemos acá —esta es la ARRE—, vamos a hacerle el ARME y
> terminamos de aceptar la orden. Volvemos para atrás. Vamos a abrir IW36. En clase de orden, ARME.
> Orden superior es el número de orden, y en orden lo mismo, el número de orden. Se le da enter, y
> acá se copia el título. En la clave de actividad se pone MT1 otra vez, y acá en el responsable
> puesto de trabajo se pone AR-MA-14. Y acá lo que se hace: de INIC se pasa a EJEC, de EJEC a TFIN,
> y de TFIN a mediciones aceptadas. Vamos para atrás. Liberamos, y guardamos la orden.
>
> Y ahora este número de ARME lo que hacemos, lo pegamos en el Excel. Sería este, en la columna D. Y
> ahí está. Es simplemente eso. Viste que es igual que lo que venimos haciendo.
>
> **Jonathan:** Sí. Bueno, ahora en un toque hago prueba y te mando.
>
> **Guido:** Dale, yo ahora hablo con Alexis para ver qué claves van acá, así ya queda listo.

### Notas de lectura de la transcripción

- *"la columna be corta"* es **"ve corta"**, o sea la **columna V** (`Clave modelo`), no la col B.
- *"doble v treinta y seis"* es **IW36**; *"arre"* / *"arme"* son las clases `ARRE` y `ARME`;
  *"la clave DAC"* es la Cl.actv.PM (`ILART`); *"de bedi a pro"* es `VERI → PROG`; *"mediciones
  centavos"* es *"mediciones aceptadas"* (`ACEP`); *"ubicación técnica BP"* es `B-VP`.
- La contradicción `ARR` / `AR3` en el grupo planificador es el pendiente #1 de arriba.
