# Por qué cada regla — arbolado

Evidencia detrás de las reglas del `CLAUDE.md` de arbolado. El `CLAUDE.md` tiene la regla; acá está
el incidente, con fechas y números.

Para las reglas transversales a los tres proyectos: `..\..\docs\decisiones.md`.

---

## Los dos motores de anexo son gemelos y ya divergieron una vez

**El popup "¿Está seguro asignar archivo?" se cierra con `btnBUTTON_1`, no con `btnSPOP-OPTION1`.**

Vale para los dos motores de anexo, que hacen lo mismo en proyectos distintos:

- `arbolado\cargar_caso_eevv.vbs`
- `espacios verdes\cargar_caso.vbs`

Faltaba en el de EEVV. La consecuencia medida: ese popup **se comía los 90 s del timeout** en EEVV,
mientras Rubro B lo cerraba en **1 segundo** con el mismo SAP y el mismo popup.

**Regla que queda:** al tocar uno de los dos motores, revisar si el otro necesita lo mismo. Son
gemelos y ya divergieron una vez.

**Y en los VBS, loguear el _texto_ del popup, no sólo el índice del `wnd`.** Sin el texto no se puede
comparar un motor contra el otro, que es exactamente cómo se encontró esta diferencia.

---

## EEVV: por qué hacen falta las tres barreras anti-duplicado

Una orden de más se liquida y se paga. Por eso la guarda **frena** en vez de avisar y seguir.

Las tres barreras, y el agujero que tapa cada una:

| Barrera | Qué tapa |
|---|---|
| `leer_pendientes` compara el `file_id` contra las filas con nº en col T | El caso normal: el PDF ya tiene orden anotada en el Sheet |
| **`eevv_ordenes_por_pdf.json`** — memoria propia, escrita apenas la carga sale OK y **antes** de tocar el Drive | El Sheet es hoja de respuestas de un Form: **pierde filas**. Cuando desaparece la fila que tenía el nº, el Sheet solo no alcanza |
| **`fusionar_clusters_por_pdf`** | Dos filas del mismo PDF caen en claves distintas si a una le pusieron texto en la col K, y se cargarían dos veces **en la misma corrida**, cuando todavía no hay nada anotado |

El duplicado que lo motivó: **07/08/2026, IW36 `4709802`.**

Detalle de implementación: `docs/flujo-eevv.md` y `docs/sesiones/sesion-42_2026-08-08.md`.

**La col K sirve como clave sólo si tiene algún dígito.**

**Para permitir una recarga legítima** (p. ej. la orden se anuló en SAP):
`py _seed_eevv_ordenes.py --olvidar <file_id>`. Ojo: `skip_eevv.txt` **no** sirve de override —
saltea la fila, que es lo contrario de lo que se busca.

### Los dos mensajes de la guarda van a canales distintos — no unificarlos

| Situación | Qué significa | Canal |
|---|---|---|
| El Sheet **todavía** tiene el nº en otra fila | Fila trabada, la destraba Ale | **PDF de Guido**, con su texto original (hay un patrón que lo matchea en `_alertas\incidencias.py`) |
| El Sheet ya no lo recuerda y sólo lo frenó el registro local | Falla nuestra | **Telegram**, con el prefijo `DUPLICADO: el PDF` |

Fijado en `..\_alertas\test_canal_duplicado.py`.

---

## Reposiciones: por qué está documentado un flujo que no corre

Fue una **corrida única y ya se hizo**: 177/177 el 10/08/2026. Guido lo dio por cerrado — era el lote
acumulado, "ya esto no se hace más".

Por eso no tiene `.bat`, ni tarea programada, ni ancla en el watcher, ni entra al reporte diario, y
hoy da 0 pendientes.

Queda documentado por si aparece otro lote. **Si se vuelve a correr: pausar las tareas que usan SAP y
no tocar la sesión mientras corre** — el 10/08 se cayó a mitad del lote justamente por eso.

Ver `docs/flujo-reposiciones.md`.

---

## IW36: la orden hija con el número de la madre

**Si el número de la orden hija es igual al de la madre, NO es OK.** Es el falso positivo clásico de
cuando IW36 no llegó a abrir: el motor lee la pantalla que quedó y devuelve el número que ya tenía.

Verificar releyendo antes de escribir al Drive.

### La regla estaba escrita pero no implementada en puntuales (03/09/2026)

Estaba en `sap_reposiciones`, `sap_plantaciones` y `sap_aceptar_plantaciones` desde la sesión 12, y
en el `CLAUDE.md` del proyecto. **Faltaba justo en `sap_client.py`**, el motor de puntuales. Costó
una orden sin ARME.

Aviso `S00964153/26` (DEL LIBERTADOR AV. 2677, fila 274), corrida de las 15:00. La orden ARRE
`408369962` se creó bien. Después IW36 abrió la pantalla de acceso pero **nunca llegó a la cabecera
del ARME**: fallaron los cuatro campos (KTEXT, ILART, INGPR, VAPLZ), la pestaña `tabpIHKZ`, el botón
de status y la liberación, todos con `The control could not be found by id` y **en 4 ms**, sin
reintento. `_guardar()` cayó al fallback de menú (`Ctrl+S no habilitado`) y seleccionó
`menu[0]/menu[7]` a ciegas sobre una pantalla que no era la esperada.

**La barra de estado no se limpia sola.** Lo que quedaba ahí era el mensaje de la ARRE recién
creada, así que `_extraer_numero_orden` devolvió el número de la **madre**. El Drive quedó con
`C=D=408369962, E=PROG` y la corrida cerró con `Resumen: 3/3 avisos procesados correctamente`:
**un error reportado como éxito**. Y como la col E quedó en `PROG`, el caso no vuelve a aparecer
como pendiente — la orden se queda sin su ARME para siempre y no lo detecta nadie.

Verificado en IW33 el mismo día: `408369961` es *Orden de Medición* (un ARME real, del aviso que sí
funcionó) y `408369963` resultó ser una *Orden de Replanteo* de una extracción ajena. El ARME de
`408369962` **no existe**.

Es el **reverso** del caso "la sbar tapada" del 27/08: allá la barra sin leer daba un falso
negativo; acá la barra sin limpiar da un falso positivo. Los dos se arreglan igual — **no confiar en
la sbar sin contrastarla con algo**.

Fijado en `test_arme_igual_a_orden.py`, que incluye el caso de control (un ARME legítimo, con número
propio, se devuelve normalmente): sin ese tercer caso la guarda podría comerse una corrida buena.

---

## Completar posiciones: grabar y no poder verificar deja el caso listo para duplicarse (03/09/2026)

`_completar_ordenes.py` **grabó** la posición faltante de la fila 220 (aviso `S00921673/26`,
CARRANZA, ANGEL JUSTINIANO 2045, orden `408365559`) y acto seguido no pudo reabrir la pestaña Oper.
para verificarla. `verificar_posiciones_agregadas` cortó con `RuntimeError` y `_marcar_filas_prog`
**nunca corrió**.

Eso es exactamente lo que tiene que pasar: ante la duda, el Drive no se toca. **El problema es lo
que viene después.** La fila sigue detectándose como faltante, `_completar_ordenes.py` corre en cada
corrida de puntuales (13/15/17) y `completar_orden()` escribe a partir de `fila = existentes` **sin
chequear si la posición ya está**. La corrida siguiente se la agrega de nuevo, y una posición de más
se liquida y se paga.

En este caso la grabación **sí** había funcionado: IW33 mostró 6 operaciones —0010/0020 `AR-PP01`,
0030/0040 `AR-RP01` y las nuevas 0050 `AR-PP01` + 0060 `AR-RP01`— que es justo lo que esperaba el
flujo (`antes`=4 + 2 por posición). Se marcó la fila a mano con
`_reparar_completar_2026-09-03.py` antes de la corrida de las 17:00.

**Queda pendiente de decisión** hacer idempotente a `completar_orden()` (leer las claves que la
orden ya tiene y saltear las que estén). Cerraría el agujero sin depender de que alguien marque la
fila, pero es lógica nueva en el único paso del flujo que modifica órdenes ya existentes, por un
caso que apareció una vez. Hasta entonces: **si una corrida deja un error de "no se pudo releer" en
`_completar_ordenes`, hay que mirar esa orden antes de la corrida siguiente.**

---

## Puntuales: los valores que se fuerzan

Confirmado con Guido:

- **El grupo planificador se fuerza a `ARP`.** SUACI a veces manda `ARS`.
- **Las claves U/V vacías se autocompletan:** `U=AR-PP01`, y `V=AR-RP0X` según condición.

---

## 0 pendientes ⇒ verificar la estructura

Un "0 pendientes" falso es **el modo de falla más caro que tuvo este proyecto**: se lee igual que
"todo al día" y nadie se entera hasta que alguien reclama.

Cada flujo revalida los headers del Sheet por nombre (`_estructura.py` + el `verificar_estructura()`
de su cliente de Drive). Si no coinciden: ERROR, `ALERTA_ESTRUCTURA_<flujo>_<fecha>.txt` en el
Escritorio y exit ≠ 0. Headers en **fila 1 para EEVV, fila 2 para el resto**.

**El agujero que la verificación de estructura NO cubre:** extracciones filtra por mes en curso
(ídem corte de raíz). Si Ale no cargó la planificación del mes, da 0 pendientes **legítimamente** y
la estructura está perfecta. Ante un 0 sospechoso a principio de mes, mirar el Drive antes de dar
el OK.

---

## Puntuales: por qué también tiene guarda anti-duplicado

**18/08/2026, corrida de las 15:00.** Ale creó a mano en SAP la orden `408363281` para el aviso
`S00899053/26` (ZABALA 2112 / 2136) y la escribió en la col C, pero dejó la col E en `INIC`.
`leer_avisos_pendientes()` filtraba **sólo** por `E == INIC` + condición válida: nunca miraba la col
C. El flujo tomó el aviso como pendiente y fue a IW22 a crearle una **segunda orden**.

Zafamos de casualidad. SAP no mostró el popup de clase de orden — el aviso ya tenía una, así que el
ícono abrió la orden existente, no editable (`arbolado.log:30638`,
`wnd[1] DESPUES del click: NO HAY POPUP`). `_completar_popup_crear_orden()` logueaba el error y
**seguía**, así que la corrida arrastró 90 s contra esa pantalla (status, pestañas) hasta morir al
grabar: `Ctrl+S no habilitado` + menú Grabar inexistente. Si el popup hubiera aparecido, hoy habría
una orden ARRE de más para un aviso ya cargado — y las órdenes se liquidan y se pagan.

La secuencia quedó registrada en los tres backups del Sheet commiteados ese día
(`backup_operativo/arbolado/PUNTUALES.csv`): a las 13:00 sin orden, a las **15:00 con la orden en la
col C y la col E todavía en INIC**, a las 17:00 con el ARME y `REOK` puestos a mano.

No es un caso raro: en la solapa PUNTUALES hay **95 filas en `REOK`** (carga manual de Ale) contra
**11 en `PROG`** (las del robot). La ventana se abre cada vez que Ale carga a mano y todavía no
actualizó la col E.

Por eso hay **dos barreras**, y hacen falta las dos:

1. **Drive** — `filtrar_ya_cargados()`: si **cualquier** fila de un aviso trae orden en la col C, el
   aviso **entero** queda afuera (un aviso a medio cargar, con unas filas en PROG y otras en INIC, es
   justamente el caso peligroso). Frena antes de abrir SAP.
2. **SAP** — `procesar_iw22()` lee `ID_AVISO_ORDEN` apenas abre el detalle y **antes** de tocar
   título, grupo planificador o status: si el aviso ya tiene orden vinculada, larga `OrdenYaExiste`
   con el aviso intacto. Cubre la orden que existe en SAP pero todavía no está en el Sheet — que es
   exactamente lo que pasó entre las 14:50 y las 15:01 de ese día.

Y `_completar_popup_crear_orden()` ahora **aborta** en vez de seguir: sin popup no estamos en la
pantalla de la orden nueva, y todo lo que viene después opera contra otra cosa.

**Los tres mensajes no van al mismo canal**, y eso está fijado en
`..\_alertas\test_canal_guarda_orden.py`: las dos guardas van al **PDF de Guido** (las destraba Ale
marcando la col E), y el popup ausente va a **Telegram** (si las dos guardas dejaron pasar el caso y
aun así no hay popup, es problema nuestro). Ojo al redactarlos: `RE_AVISO_INVALIDO` lee `aviso ` en
minúscula seguido de una palabra como campo mal cargado y desvía el caso al PDF — el motivo del
popup ausente decía "el aviso probablemente ya tiene una orden" y dejaba de alertar.

La col C entró a `HEADERS_ESPERADOS` porque de ella depende ahora una guarda de seguridad: si la
movieran, la guarda dejaría de ver la orden ya cargada.

---

## Puntuales: la fila de 2ª/3ª posición viene con la col E vacía

**25/08/2026.** Guido preguntó por qué había órdenes "que dicen segunda posición" sin cargar. La
condición nunca fue el problema: `ESTADOS_VALIDOS` acepta `segunda posicion` y `tercera posicion`
desde la sesión 8, y `DEFAULT_V_POR_CONDICION` les asigna `AR-RP02` / `AR-RP03`. Lo que fallaba era
la **col E**.

Cuando un reclamo tiene varias posiciones, **Ale marca `INIC` sólo en la fila principal** (la "… ex")
y deja las de 2ª/3ª posición con la col E **vacía**. El filtro pedía `estado == "INIC"` literal, así
que esas filas nunca entraban al lote: la orden nacía con una sola posición y, apenas la principal
pasaba a `PROG`, el aviso dejaba de estar pendiente y la hermana no volvía nunca más.

La evidencia está en el backup del Sheet del **24/08 13:01** —paso 0 de `run_main.bat`, tomado
**antes** de la corrida (commit `1879355`)—:

```
206, MALABIA 2222 ex , S00922183/26, , , INIC, aceptado        , fresno, 15
207, MALABIA 2222 LA1, S00922183/26, , ,     , segunda posicion, fresno, 16
```

Las dos filas estaban ahí al mismo tiempo. La corrida de las 13:01 creó la orden `408365264` con
`"posiciones": 1` (`reportes/historial_2026-08-24.json`). **No es la "hermana tardía" de corte de
raíz**, donde la segunda fila aparece días después: acá el dato estaba completo y el filtro lo
descartó.

**Daño medido al 25/08/2026: 11 posiciones en 9 avisos.** Se verificó una por una en SAP con IW32
(read-only): las 9 órdenes tienen 2 operaciones —una U + una V, o sea **una** posición— salvo
`408359910`, que tiene 3 (`AR-PP01`, `AR-RP03`, `AR-PP02`: le falta la V de su segunda posición).
Ninguna era "sólo falta escribir el Drive": **faltan de verdad en SAP** y esas órdenes se están
liquidando por menos árboles de los relevados.

Es la segunda vez que pasa lo mismo por otra causa: el bug del filtro sin tildes de la sesión 8 dejó
**35 órdenes incompletas**, reparadas con `_completar_ordenes.py`.

**Lo que se hizo** (`drive_client.py`):

- `agrupar_pendientes()` trabaja en **dos pasadas**: la 1ª toma las filas en `INIC` (lo de siempre);
  la 2ª suma las de **col E vacía** con condición válida, **sólo si su aviso ya entró en la 1ª**. Una
  fila con col E vacía nunca puede abrir un aviso por su cuenta. Con el snapshot del 24/08, MALABIA
  carga con **2 posiciones**; los otros dos avisos de esa corrida siguen con 1 (sin falsos
  positivos).
- `localizar_filas_para_escribir()` reubicaba por `col B == aviso AND col E == "INIC"`. Había que
  tocarlo **junto**: con una hermana de col E vacía, un desfase reubicaba menos filas de las
  esperadas, no cerraba la cuenta y **abortaba la escritura de una orden ya creada en SAP**. Ahora
  usa `ESTADOS_SIN_PROCESAR`, el mismo criterio con el que se armaron las posiciones.

Riesgo del cambio, medido antes de hacerlo: en toda la solapa hay **exactamente 4 filas con la col E
vacía, y las 4 son posiciones secundarias de avisos que ya tienen orden**. Ninguna es la primera
posición de un aviso, así que la 2ª pasada no puede inventar una orden.

Fijado en `test_posiciones_hermanas.py`, que reproduce las filas reales de MALABIA 2222, SINCLAIR
2955 y el caso de ZABALA (guarda anti-duplicado) sin tocar SAP ni el Drive.

## Puntuales: `tercer posicion`, y por qué el descarte por condición dejó de ser mudo

Mismo día, mismo hilo. Dos cosas más que salieron al mirar el Sheet:

**`tercer posicion`, sin la "a".** Así está escrito en las filas 43, 51 y 121. `_normalizar()` arregla
tildes, mayúsculas y espacios, pero no una letra que falta, así que no matcheaba `tercera posicion` y
la fila se descartaba. Se agregó la variante explícita a `ESTADOS_VALIDOS` y a
`DEFAULT_V_POR_CONDICION` (`AR-RP03`). **Es lista blanca por texto y no escala**: la próxima
redacción rara va a fallar igual, y por eso hace falta lo de abajo.

**El descarte era `logger.debug` con el logger en `INFO`** (`main.py:47`): no quedaba ni en el log.
No generaba incidencia, no salía por Telegram, no llegaba al PDF, y `_audit_incompletas.py` tampoco
lo veía porque miraba sólo las filas en `INIC`. Una condición que el flujo no entiende se comía la
fila **en silencio** — el mismo modo de falla que el "0 pendientes falso".

Ahora `msg_condicion_no_reconocida()` lo emite en `WARNING`, pero **sólo** si la condición no está
vacía y no empieza con `denegado`/`cancelado`: la col O vacía son 137 filas que los inspectores
todavía no relevaron, y las denegadas las procesa `_cancelar_denegados.py`. Sin ese recorte serían
~143 alertas por corrida y taparían lo que importa; con él, hoy son 3 casos reales.

Y `detectar_posiciones_huerfanas()` informa las posiciones que le faltan a una orden ya creada — que
no las miraba nadie, porque el aviso ya no está pendiente. `_audit_incompletas.py` fue reescrito para
usar **esa misma función** en vez de tener criterio propio.

Los dos mensajes se redactan con el formato `Fila N (dirección / aviso): motivo`, que
`..\_alertas\incidencias.py` ya sabe convertir en incidencia con el caso identificado: **no hizo
falta agregar ningún patrón**. Van al **PDF de Guido** (Canal B) porque son datos del Sheet, no
fallas del robot, y llevan el nº de aviso dentro del paréntesis para no caer en `RE_AVISO_INVALIDO`.
Fijado en `..\_alertas\test_canal_posicion_huerfana.py`.

## Puntuales: el fondo blanco del Sheet manda sobre las columnas

**25/08/2026, mismo día, después de reparar las primeras.** El criterio con el que se detectaban las
posiciones faltantes —fila con col C **y** col D vacías, con condición válida, cuyo aviso ya tiene
orden— daba **6 falsos positivos**: filas 42, 43, 51, 81, 83 y 141, todas en **verde** y en `REOK`.
El trabajo ya estaba hecho; lo que no estaba era el nº de orden escrito en el Sheet.

Guido lo dijo directo: *"siempre tenés que hacer las que veas que el Excel tiene toda la fila de
fondo blanco y en observaciones diga segunda posición o tercera posición"*.

El Sheet lleva un código de colores propio, puesto a mano, y es **más confiable que las columnas**:

| Color | Significa | col E típica |
|---|---|---|
| **blanco** | nadie la tocó — **es la única que hay que cargar** | vacía |
| naranja | cargada en SAP | `PROG` |
| verde | ejecutada / planificada (fecha e inspector cargados) | `REOK` |
| azul | | `OPER` |
| rojo | denegada | `CANC` |

Medido sobre la solapa entera ese día: de 22 filas con condición válida y sin nº de orden en la col
C, **4 estaban en blanco** (170, 171, 186, 207) y las otras 18 en verde, naranja o azul. Las 4
blancas se cargaron; las 18 no había que tocarlas.

`leer_filas_blancas()` lo lee con `fetch_sheet_metadata` (una llamada por corrida, acotada a la col
A). Lo aplican los tres: la 2ª pasada de `agrupar_pendientes()`, `detectar_posiciones_huerfanas()` y
`_completar_ordenes.py`.

**Si el color no se pudo leer, no se suma ni se repara nada.** `leer_filas_blancas` devuelve `None`
—distinto de `set()`— y quien llama frena: sin el color no se distingue una fila pendiente de una ya
resuelta, y una posición de más se liquida y se paga. La carga normal de órdenes nuevas (1ª pasada,
filas en `INIC`) **no** mira el color y sigue igual: el criterio es sólo para las de 2ª/3ª posición.

## Completar posiciones pasó a correr solo (paso 4 de `run_main.bat`)

Pedido de Guido el 25/08/2026. `_completar_ordenes.py` es **lo único del flujo que modifica una orden
que ya existe** —todo lo demás crea órdenes nuevas y tiene dos guardas para no tocar las existentes—
así que va como **paso propio del `.bat`, no dentro de `main.py`**: si falla, no arrastra la carga de
órdenes nuevas, y su exit no corta la corrida.

Se reescribió para eso:

- **El selector** compartía el defecto del auditor viejo: pedía fila en `PROG` + hermana en `INIC`, y
  usaba la col B entera como nº de aviso. No veía **ninguno** de los 11 casos. Ahora usa
  `detectar_posiciones_huerfanas` + `leer_filas_blancas`, los mismos que el flujo.
- **Auto-rellena U/V** con `DEFAULT_U` / `DEFAULT_V_POR_CONDICION`: en el Drive suelen venir vacías y
  `completar_orden` saltea la fila de Oper si la clave está vacía — la posición quedaba a medio poner.
- **Verifica releyendo** (`verificar_posiciones_agregadas`) y sólo entonces escribe al Drive. Marcar
  la fila como cargada sin que la posición esté en SAP es **peor** que no haber reparado: deja de
  aparecer como faltante.
- **No pisa con `PROG` una col E más avanzada** (`ESTADOS_PISABLES`). `REOK`/`OPER` son posteriores a
  `PROG`: escribirles `PROG` retrocedería el seguimiento de Ale. La fila se completa igual con orden
  y ARME, que es lo que le faltaba.
- **Guarda por status de la orden** (`ESTADOS_ORDEN_REPARABLES = ("EJEC",)`). `TFIN` —técnicamente
  finalizada— es un status de **usuario** del GCBA: a nivel sistema la orden sigue en `ABIE` y SAP
  dejaría grabar, pero agregarle trabajo a una orden que el circuito dio por terminada cambia lo que
  se liquida. Se informa al PDF y lo decide Guido. `--cualquier-estado` lo saltea a mano.
- **Historial propio** (`reportes/completar_historial_*.json`), **no** `report_pdf.registrar_corrida`.
  De ese historial salen las "órdenes creadas" que ve el cliente; acá no se crea ninguna orden, se le
  agregan posiciones a órdenes que ya existen. Desde que esto corre tres veces por día, mezclarlo
  inflaría la métrica.

**Reparado el 25/08/2026:** 4 posiciones, todas verificadas releyendo la pestaña Oper y el Drive —
`408363282` SINCLAIR 2955 LA1 y LD1 (2→6 operaciones), `408363740` paraguay 5499 (2→4) y `408365264`
MALABIA 2222 LA1 (2→4), la que había arrancado todo. Las otras 18 ya estaban hechas.

## Puntuales: la especie con nombre científico no entra en `USR00` (27/08/2026)

El 27/08 la corrida de las 13:00 informó `Resumen: 12/12 avisos procesados correctamente`, y **9 de
esas 12 órdenes quedaron sin especie y sin altura de copa**. Cada una había dejado esta línea:

```
[WARNING] Error completando Ampliación: (-2147352567, 'Ocurrió una excepción.',
  (613, 'SAP Frontend Server', 'The method got an invalid argument.', None, 0, 0), None)
```

`USR00` ("Especie común") admite **20 caracteres**. Ese día el Sheet empezó a traer el nombre
científico en vez del común, y la correlación con las filas que fallaron es exacta:

```
fila 230  platano                            7   OK
fila 233  fresno                             6   OK
fila 240  fresno                             6   OK
fila 241  Fraxinus sp. (Fresno)             21   613
fila 244  Platanus x acerifolia (Platano)   31   613
…
```

Dos cosas lo volvieron caro:

1. **`_completar_ampliacion` capturaba la excepción, logueaba WARNING y seguía.** La orden se creaba
   igual, el Drive se actualizaba y el resumen la contaba como OK. Nadie del lado del negocio veía
   nada — y una orden sin especie ni altura se liquida y se paga igual.
2. **`USR05` (altura) se escribe después, en el mismo `try`.** Al fallar la especie, la altura
   tampoco se escribía. Un solo dato largo dejaba los dos campos vacíos.

**El recorte ya existía en los motores gemelos.** `sap_aceptar_plantaciones._cargar_ampliacion` y
`sap_reposiciones` truncan al `MaxLength` desde el 24/06/2026, con el comentario "si la especie lo
supera, SAP rechaza el `.Text` con invalid argument". El motor de puntuales nunca lo recibió: es la
tercera vez que estos motores divergen (antes fue el popup `btnBUTTON_1` y el sufijo de los
títulos). **Al tocar la Ampliación de uno, revisar los otros dos.**

`_escribir_campo_ampliacion` usa la **misma redacción** que ellos —"supera el máx del campo"— y eso
no es cosmético: ese fragmento ya está en la `LISTA_BLANCA` de `..\_alertas\incidencias.py`, así que
el truncado no genera incidencia. Truncar es el comportamiento correcto.

Además, ahora se **verifica releyendo** los dos campos y, si algo no quedó, sale
`_msg_ampliacion_incompleta` con `Fila N (dirección / aviso)` y el token técnico
`no se pudo completar la ampliacion` (sin acentos, para no depender de `_tolerante_token`). Es
técnico y no operativo: el dato del Sheet es legítimo, la falla era nuestra.

**Decidido por Guido el 27/08/2026, con la captura de la orden `408366782` a la vista: se recorta
lo que entre, hasta 20 caracteres, y no se avisa nada.** Se le mostró cómo queda —
`Platanus x acerifoli`, cortado a mitad de palabra — y lo aprobó así. O sea que **no hay que mapear
el nombre científico al común ni "arreglar" el truncado**: es el comportamiento acordado. Si alguien
lo ve en el log y le parece un bug, es esto.

Fijado en `..\_alertas\test_lista_blanca_truncados.py`, que además cubre el caso con los acentos
mutilados del `.bat`. Ahí apareció un agujero que venía de antes: `"supera el máx del campo"` y su
gemelo ASCII no cubren la línea cuando el `.bat` la escribe como `"m?x"`, así que el truncado
**volvía a alertar**. El token bueno es **`"se trunca a"`** — el fragmento sin acentos de esa misma
frase, que dicen los tres motores y no aparece en ningún otro mensaje. Es la regla de siempre:
elegir el pedazo que no depende de `_tolerante_token`.

Las 9 órdenes de ese día se repararon con `_reparar_ampliacion_2026-08-27.py` (idempotente,
`--dry-run`), a las 14:19, **9/9 verificadas releyendo con la orden reabierta**.

## Puntuales: la col O mal escrita, y las 4 posiciones que nadie veía (31/08/2026)

Salió de una lectura del PDF semanal del 24-28/08. Jonathan marcó dos redacciones de la col O que el
filtro no reconocía. Las dos terminaron siendo el mismo modo de falla de siempre —una condición que
el flujo no entiende se come la fila— pero con desenlaces distintos.

**`denegaod no hay motivos de poda`** (ACUÑA DE FIGUEROA 1637 / S00930072/26). La `od` transpuesta
alcanzaba para que no matcheara el prefijo `denegado`, y ahí la fila caía **entre las dos sillas**:
`drive_client` no la cargaba porque no está en `ESTADOS_VALIDOS`, y `_cancelar_denegados` no la
cancelaba porque no arranca con `denegado`. Resultado: reaparecía en el PDF de Guido corrida tras
corrida —5x, 3x, 1x en la misma semana— pidiendo que se revisara algo que nadie podía resolver desde
el Sheet.

Ahora los dos módulos comparan con **`es_condicion_no_se_carga()`**, que vive en `drive_client` y
tolera **un** paso de edición (Damerau-Levenshtein restringida, o sea contando la transposición de
dos letras contiguas como un paso) sobre la **primera palabra sola**. El resto del texto es el motivo
y es libre. Que la use también `_cancelar_denegados` es el punto: mientras cada uno tenía su propio
criterio, podían discrepar, y discrepar significa exactamente esta fila en el limbo.

**Riesgo medido antes de tocar nada**, sobre las 357 filas del Sheet: `denegaod` es el **único** typo
—las otras ~30 denegadas están bien escritas— y ninguna condición que SÍ se carga se le acerca
(`aceptado` está a distancia 5). O sea que el fuzzy no puede robarle una fila al flujo de carga. El
falso positivo concebible es una primera palabra ajena a distancia 1, tipo `delegado`; no aparece en
el Sheet, y si apareciera el caso hoy termina en el PDF igual. Y cuando no matchea nada, la fila no
se pierde: la sigue reportando `msg_condicion_no_reconocida`.

**`2da posicion` / `3ra posicion`**, con el número en vez de la palabra. Acá lo importante no fue lo
que Jonathan marcó, sino lo que apareció al censar la col O entera. De las 9 filas así, las 4 del
informe (Nicaragua 6028, 6042, 6045 LA4 y LA5) **ya estaban cargadas**: `REOK`, con ARME, y la fila
coloreada. Cargarlas habría **duplicado posiciones que se liquidan y se pagan** — el fondo blanco
otra vez diciendo lo que las columnas no dicen. Van a `..\_alertas\casos_resueltos.txt`.

Las otras 4 sí estaban perdidas, y **no las estaba mirando nadie**: filas 229, 230, 232 y 233 —FITZ
ROY 2406 LD1/EX y GASCON 1744 EX/1750—, en blanco, col E vacía, C y D vacías, con la orden del
reclamo ya creada. `detectar_posiciones_huerfanas()` filtra por `ESTADOS_VALIDOS`, así que la
redacción con número las hacía invisibles **para las dos vías a la vez**: no se cargaban y tampoco
se reportaban como huérfanas. Dos órdenes —408366725 y 408366728— liquidándose por menos árboles de
los relevados, en silencio. Es lo mismo que las 11 posiciones perdidas del 25/08, con otra máscara.

Se agregaron las dos variantes a `ESTADOS_VALIDOS` y a `DEFAULT_V_POR_CONDICION` (`AR-RP02` /
`AR-RP03`), igual que se hizo con `tercer posicion`. **Sigue siendo lista blanca por texto y sigue
sin escalar**, pero desde que el descarte dejó de ser mudo la próxima redacción rara al menos avisa.

Resuelto el mismo día, a mano y fuera de la ventana de corridas: el aviso cancelado con
`_cancelar_denegados.py` (verificado releyendo, `CANC`) y las 4 posiciones agregadas con
`_completar_ordenes.py` (relectura OK, 6 operaciones en cada orden). Fijado en
`test_condiciones_mal_escritas.py`, que reproduce las filas reales de las tres direcciones —incluida
la guarda de que las de Nicaragua **no** vuelvan al lote— sin tocar SAP ni el Drive.
