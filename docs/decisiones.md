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
- ~~**Las claves U/V vacías se autocompletan:** `U=AR-PP01`, y `V=AR-RP0X` según condición.~~
  **Reemplazada el 26/11/2026**: sólo se completa la U de la 1ª posición. Ver la entrada de esa fecha.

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

## Extracciones: el popup que tapaba su propia causa, y un aviso que no era de esa dirección (04/09/2026)

Corrida de las 10:00, **6/7**. Único fallo: **fila 98 — `HUMBOLDT 1420`, aviso `S01312752/13`**,
AR-EA09, criticidad bajo. Las otras seis filas crearon ARRE + ARME sin problema, así que no fue SAP
caído ni sesión degradada.

```
10:00:09 Estado aviso al abrir: 'INIC'
10:00:11 Status aviso: PLAN   10:00:13 Status aviso: VERI
10:00:15 Criticidad seteada: bajo -> key='Riesgo Bajo'
10:00:33 ERROR Error completando popup 'Crear orden desde aviso': … 619 'control could not be found by id'
```

El `Press()` del ícono *Crear orden* no falló: falló el `.Text` sobre `ctxtRIWO00-AUART`. En `wnd[1]`
había otro popup, o ninguno — y el log guardó la excepción de COM en vez de lo que decía SAP. **Es
exactamente el incidente que corte de raíz tuvo el 01/09/2026** (fila 295, `S00702747/26`, popup
`Defecto en insp.status`, `..\docs\decisiones.md`). Aquel arreglo quedó sólo en
`..\corte-raiz\sap_client.py`; `sap_extracciones.py` nunca lo recibió, así que el instrumento volvió
a mirar el lugar equivocado.

**Y salió por el canal equivocado, duplicado.** `telegram.log 10:01:02 — alerta en vivo de
extracciones (2 caso/s tecnico/s)`, de una sola fila: ganó 🔴 por descarte (`excepción`,
`control could not be found`) y la línea de `sap_extracciones` —sin `[fila N]` ni `Aviso X:`— entró
como `sin identificar` junto a la buena. Si la causa era un dato, Guido no se enteraba.

**Lo que se cambió.** Se portó el criterio, no el módulo (son proyectos separados): `_texto_popup`
baja al contenido de `wnd[1]`, `_detalle_popup` aprieta *Info detallada* —donde SAP nombra el status
que prohíbe la operación—, `_cerrar_popup` cierra con **Cancelar (F12)** porque el `'Sí'` ciego de
`_manejar_popups` sobre un aviso a medio cargar graba, y `_neutralizar_aviso` capitaliza `aviso` →
`Aviso` antes de que el texto de SAP dispare `RE_AVISO_INVALIDO`. La guarda va **entre** el `Press()`
y la escritura en el popup: si el título no está en `TITULOS_POPUP_CREAR_ORDEN`, corta con lo que
dice SAP.

**Faltaba además la otra mitad: `ultimo_error()`.** `main_extracciones.py` escribía
`"Creación ARRE falló"` fijo en el historial y el PDF — un texto que se clasifica como falla técnica
y nunca llega al PDF de Guido, aunque la causa sea un dato. Ahora el motivo real viaja, con la misma
mecánica que corte de raíz.

Medido pasando el log por `..\_alertas\incidencias.py`: **antes** 2 técnicas / 0 operativas;
**después** 0 técnicas / 1 caso operativo identificado por aviso. El PDF no lo duplica —
`_fusionar_aviso_con_fila` une `aviso S…` con `fila 98 (aviso S…)`, igual que con la fila 295 de
corte de raíz. Y un popup desconocido **sin** rechazo por status sigue yendo a Telegram, que es lo
correcto: ahí no hay nada que Guido pueda corregir. Lo fija `test_guarda_popup_extracciones.py`
(11/11, sin abrir SAP), con el camino feliz (`Abrir orden`) como control negativo.

### Qué tiene ese aviso (IW23, read-only, 12:30 del mismo día)

- **No tiene orden vinculada.** La hipótesis de que Q29 se hubiera quedado corto por mirar el estado
  y no `txtVIQMEL-AUFNR` **queda descartada**: no hay orden que saltear.
- **Status de sistema `MEAB` — "Mensaje abierto" + "Existe(n) med.pendiente(s)"**, esquema `PM-AVI01`
  (Avisos MAYEP). Es el análogo del `AQU` de la fila 295. Se cita el código tal cual, **sin
  interpretarlo**: qué medida está pendiente y quién la cierra no está en la doc del proyecto.
- **Status de usuario `VERI`**, que es donde lo dejó el bot esa mañana: entró `INIC` y quedó grabado
  en VERI con Riesgo Bajo antes de fallar. La fila reincide el lunes porque el filtro mira la col E
  del Drive, que sigue en `INIC`.
- **El aviso no es de esa dirección.** El Drive dice `HUMBOLDT 1420`; el aviso dice **`HUMBOLDT
  1439`**, con ubicación técnica `B-VP-08036-01401-IMP` = *HUMBOLDT 1401-1499 Acera Impar*. 1420 es
  vereda par. Sumado a que el aviso es del **08.11.2013** (texto: *"Arbol casi seco - ramas se
  quiebran a menudo y caen… real peligro para terceros"*, solicitud de 2014) y a que la fila trae
  **fecha límite `19/01/1900`**, es una fila vieja con un aviso que no le corresponde. Eso lo
  resuelve el área, no el robot.

---

## 08/09/2026 — Extracciones: el popup que NO aparece, y los mensajes anónimos

Corrida de las 10:00: `OK: 0/3 | salteadas: 1 | errores: 2`, y una alerta de Telegram que decía
**"5 caso/s tecnico/s"** habiendo **dos** casos. Ninguno dejó SAP trabado: el keep-alive siguió
pingueando y `_cancelar_denegados_extracciones.py` corrió limpio a las 10:00:21.

### El agujero de la guarda del 04/09

La guarda que se agregó el 04/09 cubre *"SAP abrió **otro** popup"*. Ese día faltó el caso
complementario: **SAP no abre ningún popup**, rechaza la operación y deja el motivo en la **barra**.
Con `wnd[1]` inexistente el título quedaba vacío, la guarda no cortaba y el flujo escribía a ciegas
en `RIWO00-AUART` — el mismo `control could not be found by id` que la guarda vino a eliminar, con
el agravante de que acá SAP **sí** había dicho la causa, en castellano: *"Antes de crear la orden
debe guardar el Aviso"* (fila 98, `S01312752/13`).

Ahora `_entrar_orden_via_aviso` distingue los tres caminos: popup esperado → sigue; popup ajeno →
corta con lo que dice el popup (04/09); **sin popup → corta con lo que dice la barra**.

**Se descartó que fuera un estado sucio del aviso.** Inspección read-only de esa mañana (10:13,
keep-alive pausado): el aviso abre **sin popup**, en `VERI`, **sin orden vinculada**, con la
criticidad ya puesta (`RIESGO BAJO`) y el combo **no modificable**. Y se descartó también que fuera
una regresión: el bloque *Grabar → reabrir → Press* es **idéntico** al del 11/06/2026, cuando la
fila 78 (`S00647762/26`) tomó esa misma rama idempotente —VERI + criticidad ya seteada— y **funcionó**
(`git show c3b21e2:sap_extracciones.py`). El diff lo mostraba como bloque nuevo sólo porque la
función se movió de lugar.

**Por qué SAP pide grabar un aviso que nadie modificó sigue sin explicación.** Reproducirlo requiere
tocar SAP productivo, que no se hace. Lo que sí quedó es que el caso ya no muere con un mensaje que
no nombra la causa. Y la causa de fondo de ESE aviso ya estaba documentada el 04/09: status de
sistema **`MEAB`** (medida pendiente) y, sobre todo, un aviso de 2013 que **no es de esa dirección**
(el Drive dice HUMBOLDT 1420; el aviso, HUMBOLDT 1439). Eso lo resuelve el área.

### Los mensajes anónimos inflaban el conteo y llegaban ilegibles

De los "5 casos técnicos" de esa alerta, **tres eran líneas sin identificador** que caían en
`sin identificar` y contaban cada una como un caso aparte. La peor era la de la fila 57:

> `Combo Riesgo en read-only y valor actual ('RIESGO MEDIO') no matchea con criticidad esperada
> ('Riesgo Extremo'). El aviso necesita intervención manual.`

Llegó al **PDF de Guido** —correctamente, es un dato— pero como `sin identificar`: un renglón que le
pide corregir un conflicto de criticidad **sin decirle en qué caso**. Es exactamente lo que la regla
de los dos puntos pegados al nº de aviso existe para evitar.

Ahora `_setear_criticidad` recibe el nº de aviso y lo antepone (helper `_quien`), igual que
`_cerrar_popup` y los dos mensajes del Grabar. **De paso se corrigió un `RE_AVISO_INVALIDO` latente**:
el mensaje `"SAP rechazó el Grabar del aviso por criticidad obligatoria"` tenía `aviso por` — el
regex lo leía como campo mal cargado (`'por'`), así que ese fallo **dejaba de alertar** por Telegram
y encima llegaba al PDF pidiendo corregir un dato correcto. Nunca se había disparado.

### El motivo ya no arrastra el `repr` del COM

El motivo concatenaba el error COM entero
(`(-2147352567, … 'sapfront.HLP', 393215, 0)`). Ilegible en el reporte, y además **`sapfront` y
`control could not be found` están en `PATRONES_TECNICOS`**: el token técnico le ganaba siempre a lo
que hubiera dicho SAP. Ahora el COM va a `logger.debug` y el motivo lleva la barra y el popup.

### La causa: el Grabar rechazado — y por qué el renglón es de Guido

Buscando el token nuevo en los logs apareció la respuesta, en **corte de raíz, 05/08/2026**, fila 327
(`S00838158/26`). Su `[diag]` tiene la secuencia entera, que en extracciones era invisible:

```
13:17:48 IW22: tras grabar -> barra=[E] 'El campo Riesgo de la solapa Criticidad es obligatorio'
13:17:48 WARNING El aviso S00838158/26 no confirmó el grabado en la barra
13:17:50 [diag] después de btnXICON_ORDER: barra=[E] 'Antes de crear la orden debe guardar el aviso'
```

**"Antes de crear la orden debe guardar el Aviso" es la consecuencia, no la causa.** SAP rechaza el
Grabar por un campo obligatorio, el aviso queda sin persistir, y recién por eso el ícono *Crear
orden* pide guardarlo. Corte de raíz lo resolvió ese día cortando en el Grabar; **extracciones nunca
lo portó**: miraba sólo `_barra_es_error` más tres palabras sueltas y **no logueaba la barra nunca**.
Son gemelos y ya habían divergido antes. Ahora extracciones tiene el mismo chequeo — `tipo_grabado`
en `("E","A")` corta con el texto literal de SAP, y la barra se loguea siempre.

**Decisión de Jonathan (08/09/2026): lo que no podemos resolver nosotros va al PDF semanal, con el
motivo explicado.** Un campo que SAP exige en el aviso no lo puede completar el robot sin inventar el
dato, así que el renglón es de Guido. Cómo queda repartido:

| Qué dice SAP | Canal | Por qué |
|---|---|---|
| `Antes de crear la orden debe guardar el Aviso` | **PDF** | falta un dato del aviso (`rechazo_por_aviso_sin_grabar`) |
| `El campo Riesgo … es obligatorio` (al grabar) | **PDF** | ídem, y ahora corta antes |
| un status que prohíbe la operación (`AQU`…) | **PDF** | lo destraba el área (`rechazo_por_status`) |
| criticidad read-only que no coincide con el Drive | **PDF** | hay que decidir cuál vale |
| barra desconocida, o sin barra | **Telegram** | sin saber qué dijo SAP no se puede afirmar que sea del área: hay que ir a mirar |

El default sigue siendo **Telegram**, vía el token `"el popup de crear orden"` en
`PATRONES_TECNICOS` — el fragmento **sin acentos** de la frase (`no abrió` llega como `no abri?`
desde los `scheduler*.log`), con **0 matches** sobre los 27 logs. Lo que lo rescata al PDF es
`causa_operativa_inferida`, igual que con el rechazo por status: **se conoce la causa ⇒ es de Guido;
no se conoce ⇒ es nuestra hasta demostrar lo contrario.**

**Y el motivo de la criticidad tenía que viajar.** `_setear_criticidad` sólo **logueaba**, así que
`main_extracciones.py` escribía su `"Creación ARRE falló"` fijo —técnico, y nunca al PDF—. Ahora
registra con `_registrar_error`, y el `logger.error` que el llamador repetía bajó a `INFO`: era una
segunda incidencia del mismo caso, y sin causa. Simulada la corrida de mañana con los mensajes
nuevos: **0 a Telegram, 2 casos al PDF**, los dos identificados por su aviso.

Lo fija `test_guarda_sin_popup_extracciones.py` (24/24, sin abrir SAP), que verifica el canal **y el
texto que leería Guido** end-to-end contra `incidencias.extraer()`, en vez de comparar strings.

## 13/10/2026 — Puntuales: `ACEPTADO.` y `ACEPTADO. EI Y BC` se cargan

**Lo que pasaba.** El informe semanal del 05/10 listó 5 avisos de puntuales con *"la col O dice
"ACEPTADO." … la fila se OMITE"*, 12-14 veces cada uno. No era por las mayúsculas —`_normalizar`
ya las baja—: el flujo pedía que la celda dijera **exactamente** `aceptado`, y el inspector le había
puesto un punto o una nota al lado.

| Fila | Dirección / aviso | Col O |
|---|---|---|
| 76 | SOLDADO DE LA INDEPENDENCIA 750 / S01059175/26 | `ACEPTADO.` |
| 78 | LAS HERAS GENERAL AV. 4288 / S01062879/26 | `ACEPTADO.` |
| 88 | MALABIA 2162 / S01075172/26 | `ACEPTADO. EI Y BC` |
| 90 | FRAY JUSTO SANTAMARIA DE ORO 1879 / S01078304/26 | `ACEPTADO. EJEMPLAR EN ORO 1887 EX. Necesitan que se realice antes del 16/10` |
| 91 | SALGUERO, JERONIMO 1654 / S01077994/26 | `ACEPTADO. EI CON EDIFICIO` |

**Decisión de Jonathan (13/10/2026): si dice aceptado se carga, en mayúscula o minúscula, y también
si dice aceptado y algo más.** `drive_client.condicion_canonica()` lleva a `aceptado` toda condición
cuya **primera palabra** sea `aceptado`; la usan `_parsear_fila`, `detectar_posiciones_huerfanas`,
`_completar_ordenes.py` y `_audit_incompletas.py`, para que no haya dos criterios.

**Por qué sólo la primera palabra.** El mismo día había 2 filas con `DENEGADO. YA ESTA ACEPTADO CON
OTRO RECLAMO` (124 y 125): buscando "aceptado" en cualquier parte se hubieran cargado dos denegados.

**Riesgo medido antes**, sobre el backup local del 13/10 (1.057 filas): de las 19 condiciones no
reconocidas, 12 arrancan con `denegado`, **5 con `aceptado`** —las de la tabla, todas en `INIC` y
sin orden—, y las otras 2 (`asociar…`, `cambio de prestacion. emergencia`) siguen omitiéndose con
su aviso. Ninguna fila con col E vacía cambia de lado.

**Lo que NO hace:** la nota que sigue al "aceptado" no se interpreta. La fila 90 dice que el
ejemplar está en ORO 1887 y la col A dice 1879: la orden sale con lo que dice la col A.

Las redacciones de 2ª/3ª posición no se tocaron: siguen por lista (`ESTADOS_VALIDOS`).
Fijado en `test_condiciones_mal_escritas.py`, sección 4.

## 14/10/2026 — Puntuales: el aviso cancelado que el cambio del 13/10 volvió a cargar

**El caso.** S01059175/26 (SOLDADO DE LA INDEPENDENCIA 750) estaba en **dos filas** del Sheet
(backups git de `PUNTUALES.csv`): la 153 `ACEPTADO.` y la 171 `DENEGADO. YA ENTRO CON OTRO NUM DE
RECLAMO`. `_cancelar_denegados` lo canceló el 05/10 17:09 por la 171. Entre el 06 y el 08/10
borraron esa fila; la aceptada quedó sola (fila 76), en `INIC`. Mientras `ACEPTADO.` no se
reconocía, se omitía; desde la corrida del 13/10 15:00 (regla de la entrada anterior) el flujo la
tomó tres veces: marcó PLAN + VERI, Grabar, y al crear la orden SAP abrió **`Defecto en
insp.status`**. El caso murió con `control could not be found by id`, reportado como "probablemente
ya existe una orden" y mandado a Telegram como técnico: Guido no se enteraba.

**SAP no quedó tocado**: leído en IW23 el 14/10 a las 13:56 — usuario `CANC`, sistema `MEAB MEAB`,
sin orden, título sin `PPU`. El Grabar sobre un aviso cerrado no persistió.

**Lo que se cambió (sap_client.py):**
- `aviso_cerrado()` + `AvisoCerradoEnSap`, justo después de la guarda de orden vinculada y antes de
  tocar nada: status de usuario fuera de INIC/PLAN/VERI (mismo criterio que
  `_preparar_aviso_secundario`) o `MEAB` en el status de sistema (`txtRIWO00-STTXT`). Status ilegible
  ('') no cuenta como cerrado. Va como WARNING al PDF de Guido: la decisión (reabrir o pasar a CANC)
  es del área.
- `_cortar_por_popup_inesperado` + `SapRechazaOrden`: portado de extracciones (`_texto_popup`,
  `_detalle_popup`, `_cerrar_popup` con F12). `main.py` lo loguea **sin traceback**. Si el detalle
  nombra el status, `rechazo_por_status` lo manda al PDF; si no, sigue siendo Telegram. En el log
  había además 2 popups `Prestaciones que corresponden al Grp.Planif. seleccionado` que corrían la
  misma suerte.

Fijado en `test_guarda_aviso_cerrado.py` (20/20) y `..\_alertas\test_canal_guarda_orden.py` (6/6).

**Corrección del 19/10/2026: `MEAB` salió de la guarda.** `MEAB` es "Mensaje abierto" (ver la
entrada de la fila 98 de extracciones): lo tiene cualquier aviso sano, y S01059175/26 estaba cerrado
por el **usuario** `CANC`, no por el sistema. El test usaba `MEOF` como status de un aviso abierto,
un valor que nunca se leyó en SAP. Efecto: del 14/10 13:00 al 16/10 17:00 las 9 corridas de
puntuales dieron **0 órdenes** (0/1 … 0/9), y 8 avisos `INIC` + `MEAB` fueron al PDF de Guido como
"cerrados" (filas 132, 133, 134, 139, 145, 147, 150 y 151). `STATUS_SISTEMA_CERRADO` queda vacío
hasta que se lea en SAP un código de cerrado real. Test: 21/21.
**Pendiente con Guido/Ale:** qué vale para S01059175/26, aceptado o denegado.

## 19/10/2026 — Puntuales: el Grabar rechazado que se leía como "ya existe una orden"

S01123445/26 (VILLANUEVA 1356, fila 151; uno de los 8 frenados por el `MEAB` del 14-16/10), corrida
de las 13:00. El flujo marcó PLAN y VERI y apretó Grabar; al presionar Crear orden la barra dijo
`[E] 'Antes de crear la orden debe guardar el aviso'`, sin popup, y el caso salió por Telegram como
"es probable que ya exista una orden". Releído en IW23: seguía en **INIC**, sin PPU, sin orden — el
Grabar no había persistido nada. En ese momento no se supo qué rechazó SAP: puntuales **no logueaba la barra tras
el Grabar** (el chequeo del 08/09 se había portado a extracciones, no acá). **La corrida de las
15:00, ya con el chequeo, lo dijo: `[E] 'El campo Riesgo de la solapa Criticidad es obligatorio'`.**
Esa mañana se había "descartado" Riesgo porque S01123421/26 y S01123408/26 también lo tenían vacío y
salieron OK: SAP no lo exige a todos los avisos, así que un Riesgo vacío en uno sano no descarta
nada. Ahora se loguea barra y popup tras el Grabar, barra E/A corta con el texto
de SAP, y la barra E sin popup al crear la orden corta con esa barra + la del Grabar. Canales según
la tabla del 08/09: 'debe guardar' y campo obligatorio → PDF; barra desconocida → Telegram. Un popup
tras el Grabar sólo se loguea: no sabemos si en el camino bueno aparece alguno (en las 7 corridas
con el chequeo no apareció ninguno). Test: 18/18.

## 29/10/2026 — EEVV: ESTADO sin título se reconoce por contenido

Entre la corrida del 28/10 14:30 (0 pendientes, OK) y el backup de las 17:01 le borraron el texto a
**P1** de la solapa EEVV. Los estados seguían todos en P; sólo faltaba el título. Como ESTADO es
crítica, `resolver_columnas` frenaba la corrida: la del 29/10 14:30 no llegó a verlo porque la VPN
estaba caída, pero la del 30/10 hubiera frenado igual. Mientras tanto ~30 filas habían pasado de
PRESUPUESTO ENTREGADO a PENDIENTE DE EJECUCIÓN (backups 27/10 → 29/10): **30 filas, 18 presupuestos**
sin cargar.

Decidido con Jonathan (29/10/2026), **sólo para ESTADO**: si falta su título, se busca la columna
cuyo contenido no vacío es ≥ 90 % estados conocidos (`ESTADOS_CONOCIDOS_EEVV`: pendiente de
ejecución, realizado, presupuesto entregado, solicitado), con ≥ 20 celdas, y entre las que no
reclamó otro campo. **Tiene que haber una sola**; ninguna o dos ⇒ frena como antes. No es leer por
posición: la columna se elige por evidencia, y si la mueven además de borrarle el título se la sigue
igual. Al Sheet del 29/10 P le da 262/262. Las otras críticas (LINK PRESUPUESTO, ORDEN SAP) **no**
tienen este camino: su contenido no se reconoce con seguridad, y ORDEN SAP es donde se escribe.

Deja un WARNING de **texto fijo** (`MSG_ESTADO_SIN_TITULO`, sin números que cambien entre corridas)
para que el watcher lo mande **una vez** por el canal operativo (🟡 + PDF de Guido): es un dato del
Sheet que corrige una persona. `verificar_estructura` usa el mismo camino con `avisar=False` para no
repetirlo. Tests: `test_columnas_eevv_por_nombre.py` (30/30) y
`..\_alertas\test_canal_estado_sin_titulo.py` (6/6).

**Cambio del 03/11/2026: el WARNING ya no va a ningún canal.** Llegó al PDF semanal de Guido del
02/11 ("4 veces, 29/10 al 30/10") pidiéndole volver a escribir ESTADO en P1. Jonathan: "si Guido
cambia el Excel o no, no pasa nada, porque el robot tendría que seguir reconociendo bien las celdas,
así que eso nunca debería ir en el resumen semanal". Está en `incidencias.LISTA_BLANCA` (warnings
que aparecen cuando la carga sale bien). Si la columna **no** se puede reconocer, la corrida frena
con `ColumnasEEVVError`, que sigue alertando. `test_canal_estado_sin_titulo.py` fija el canal nuevo.

## 03/11/2026 — Puntuales: `denegado` en cualquier parte de la col O

**BULLRICH, INT. AV. 300 / S01159434/26** (fila 217) decía `Reclamo por semaforo. denegado.` y llegó
**9 veces** al PDF semanal de Guido (27/10 al 30/10) como condición no reconocida: no arrancaba con
`denegado`, así que ni se cargaba ni se cancelaba. Jonathan: "si tiene la palabra denegado hay que
cargarlo [como cancelar denegado], no importa si después dice más cosas", y también si está mal
escrita pero se entiende.

`es_condicion_no_se_carga` ahora, además de la primera palabra, acepta **cualquier palabra** a
distancia ≤ 1 de `denegado` (mismo `_distancia_osa`). Como la usan `drive_client` y
`_cancelar_denegados`, los dos cambian juntos. `cancelado` sigue mirando sólo la primera palabra: no
se pidió. Y `condicion_canonica` ya no convierte en `aceptado` una col O que también diga
`denegado`: si no, la misma fila crearía una orden **y** se cancelaría el aviso.

**Riesgo medido** sobre las 1054 filas del Sheet al 03/11/2026: cambia de destino **sólo la 217**;
no hay ninguna palabra a distancia 1 de `denegado` que no lo sea, ni ninguna celda que diga
`aceptado` y `denegado` a la vez. Test: `test_condiciones_mal_escritas.py`, sección 4.

## 17/11/2026 — Puntuales: el secundario que "quedó en VERI" y seguía en INIC

**11 DE SEPTIEMBRE DE 1888 1180 / S01225624/26** (col B con S01223625/26 para vincular) falló
igual a las 13, 15 y 17 h: al pegar el secundario en Objetos, SAP abrió el popup *Defecto en
insp.status — no puede efectuarse: Asignar orden*. `_vincular_avisos` sólo miraba la barra, el popup
quedó abierto, los status de la orden no abrieron y la orden murió sin grabarse con un "número de
orden vacío" a Telegram que no decía la causa.

La causa de fondo: el log dijo **"quedó en VERI" las tres veces**, pero leído en IW23 después de la
corrida el secundario seguía en **INIC**. `_preparar_aviso_secundario` releía con un Enter sobre la
**misma pantalla**: si el Grabar no se completa, el detalle sigue abierto mostrando el VERI recién
marcado. Y no logueaba la barra del Grabar, así que no se sabe por qué SAP no lo grabó (el
secundario tiene grupo `ARS`; el principal se fuerza a `ARP` y el secundario no — sin confirmar).
Además el secundario es de **otra dirección** (GARCIA, TEODORO 2200): Jonathan pidió que el caso vaya
al PDF de Guido.

Cambios (`sap_client.py`, sólo puntuales):
- El Grabar del secundario loguea **siempre** barra y popup; un popup se cierra con F12.
- La relectura es **desde cero, en IW23** (visualizar, no bloquea). Si no da VERI, el secundario no
  se vincula: la orden se crea con el principal (regla del 21/08/2026) y el caso va al PDF de Guido
  con el **título que el secundario tiene en SAP** en vez de "ver el detalle arriba".
- Popup al pegar en Objetos ⇒ se lee, `Info detallada`, F12 y `SapRechazaOrden` **sin grabar** la
  orden: sacar el aviso de la lista no está calibrado. `rechazo_por_status` nombra al secundario
  (`RE_SECUNDARIO_RECHAZADO`), no "este aviso", que mandaba a destrabar el principal.

Test: `..\_alertas\test_canal_vinculacion.py` (25/25). `sap_extracciones._preparar_aviso_secundario`
tiene la misma relectura sobre la misma pantalla: **no se tocó** (otro flujo).

## 25/11/2026 — Puntuales: altura de copa no numérica se saltea antes de SAP

La fila 503 (CABRERA, JOSE A. 5650 LA1 / `S01257274/26`) traía **`?` en la col R**. `USR05` (altura de
copa, Ampliación de la operación) es un campo de cantidad: el `.Text` entra y la relectura da bien,
pero al salir con F3 SAP **no deja abandonar la Ampliación**. Desde ahí el flujo no encuentra
`tabpILOA` ni `tabpIHKZ` ni el botón de status, no graba la orden y aborta con "número de orden
vacío". Falló igual el 24/11 a las 17:37 y el 25/11 a las 13:08. Las dos veces llegó a Telegram como
"5 casos técnicos", aunque era uno solo y la causa era un dato. **No quedó orden**: el 25/11 SAP volvió
a abrir el popup "Abrir orden", y la relectura final del aviso en IW22 tenía el campo Orden vacío.
El aviso sí quedó en VERI / `ARP` / título con ` PPU` desde el 24/11, que es lo normal antes de crear
la orden.

Ya había pasado el **10/06/2026** con `bc` (fila 260, `S00686676`, sesión 18): mismo punto, mismas
dos corridas fallidas. Entonces se resolvió pidiéndole el dato a Ale, sin guarda.

Medido el 25/11 sobre las 915 filas: la col R trae enteros de 2 a 60; lo único no numérico era el `?`
(y el título "Altura"). La altura **vacía** sí carga (fila 499, mismo día, orden `408397794`).

Decisión (Jonathan): **al PDF semanal de Guido**, no a Telegram, y que quede para futuros casos.
- `drive_client.altura_valida()`: vacía o número (`\d+` con decimal opcional, `,` o `.`).
- `filtrar_altura_invalida()` corre en `leer_avisos_pendientes` después de `filtrar_ya_cargados`:
  saca el **aviso entero** (todas las posiciones van en una orden y una Ampliación trabada la deja
  sin grabar) y loguea `msg_altura_invalida` con el formato `Fila N (dirección / aviso): …`, que
  `incidencias.py` clasifica operativo. Como el caso ya no figura como listo,
  `pendientes_sin_cargar.py` tampoco lo cuenta como nuestro.
- `_completar_ordenes.py` aplica el mismo criterio y el mismo mensaje: ahí la Ampliación trabada
  sería sobre una orden **que ya existe**.

Test: `..\_alertas\test_canal_altura_invalida.py` (20/20). **Extracciones también escribe `USR05`**
(col P) y no tiene esta guarda; no se tocó (otro flujo, sin incidente).

## 26/11/2026 — Puntuales: las claves U/V vacías ya no se inventan (salvo la U de la 1ª)

Alexis le marcó a Guido la ARME `408397463` (OLLEROS 2325, `S01251626/26`): la 2ª posición (tilo,
5 m) salió con `AR-PP01` / `AR-RP02`, iguales a la 1ª. **El robot no pisó claves cargadas**: el backup
del Sheet de las 17:02 del 24/11 tiene la fila de la 2ª posición con U y V **vacías**. Se cargó a las
17:34 con la regla del 03/06 (sesión 11): U=`AR-PP01` siempre y V por condición (2ª ⇒ RP02, 3ª ⇒ RP03).
`AR-PP02` / `AR-RP01` se escribieron en el Drive el 25/11, entre las 15:02 y las 17:02, con la orden
ya hecha.

La regla no coincide con cómo cargan ellos. En las ~20 filas de 2ª/3ª posición que hoy tienen las
claves completas, sin excepción:
- **U = `AR-PP02`** (`AR-PP01` es "Poda primer árbol" en el texto de la operación);
- **V por altura**: ≤ 12 m ⇒ RP01, 12–20 m ⇒ RP02 ("Poda árbol desde 12 hasta 20 m de h."), > 20 m ⇒ RP03.

Alcance medido sobre `arbolado.log`: **38 posiciones de 2ª/3ª, en ~30 órdenes, desde el 31/08**
(cuando empezaron a sumarse las 2ª/3ª con col E vacía), todas con PP01 y varias con la V que no
corresponde a la altura. En la 1ª posición la V por condición (RP01) se usó en 22 cargas, 3 de ellas en
árboles de más de 12 m (CHARCAS 5042, MANSILLA, OLLEROS 2141); desde el 26/10 no volvió a pasar.

Guido eligió (WhatsApp, 26/11 11:24 y 11:34): **no completar nada en 2ª/3ª posición, y en la 1ª seguir
poniendo `AR-PP01` si la U viene vacía** — en el último mes 130 de 179 cargas usaron ese default, y ahí
es correcto. La V de la 1ª no la mencionó: **no se completa** (no inventar; 0 casos desde el 26/10).

- `drive_client.completar_claves(condicion, u, v)` → `(U, V, faltan)`; la usan la carga y
  `_completar_ordenes.py`, para que no diverjan.
- `filtrar_claves_faltantes()` corre en `leer_avisos_pendientes`, después de la de altura: saca el
  **aviso entero** y loguea `msg_claves_faltantes` (operativo → PDF de Guido).
- `DEFAULT_V_POR_CONDICION` sigue existiendo **sólo** porque la importa `puntuales_sin_aviso_client`
  (otro flujo, que todavía la usa y no se tocó).

Órdenes ya cargadas: Guido pidió corregir **las que no están aceptadas**. Relevadas en IW33 el 26/11
(`_reparar_claves_posiciones_2026-11-26.py --relevar`, sólo lectura) las 32 órdenes del log:
- **26 con la ARME en `ACEP` y las claves ya corregidas a mano en la ARME** (PP02 en 2ª/3ª, V por
  altura; a veces con otra cantidad de operaciones). La ARRE quedó en `TFIN` con las claves del robot.
  OLLEROS 2325 incluida: el 25/11 estaba en EJEC y para el 26/11 ya estaba corregida y aceptada.
  **No se tocó ninguna** — por pedido de Guido y porque una `TFIN` no se modifica sin él.
- **2 canceladas** (S01083513/26, S01247864/26).
- **5 en `EJEC`, sin corregir:** cuatro tienen U/V **vacías** en el Sheet todavía (11 DE SEPTIEMBRE
  DE 1888 1364 / `408381058`, 3 DE FEBRERO 1201 / `408396056`, GASCON 1716 / `408397456`, ARAOZ 2535 /
  `408398098`) y no se inventan; y AREVALO 2706 (`S01198773/26`, `408391577`) no cierra: se cargó con
  2 posiciones, hoy el Sheet tiene 3 y la ARRE tiene 3 operaciones contra 4 de la ARME.

Nada se modificó en SAP. Las tareas de carga estuvieron deshabilitadas de 11:44 a 11:59 (sin
ningún horario vencido en el medio).

Test: `..\_alertas\test_canal_claves_faltantes.py` (18/18). Se actualizaron las aserciones de la regla
vieja en `test_condiciones_mal_escritas.py` y `test_posiciones_hermanas.py`.

## 04/12/2026 — Puntuales sin aviso: se carga el mes en curso Y el anterior

**Qué pasó.** La regla del 24/11 era "col T = mes en curso". Entre el backup del 01/12 y el del
02/12, Ale completó la col T con `noviembre` en ~165 filas (110 que estaban vacías + filas nuevas) y
reorganizó la solapa (936 → 769 filas). Para entonces el flujo ya buscaba `diciembre`: desde el
01/12 todas las corridas dieron "0 orden(es) a crear" **sin avisar a nadie**, con 204 filas
esperando (121 órdenes / 179 posiciones; 19 filas al PDF de Guido, 2 que esperan la clave V de su
2ª posición y 4 con la col O vacía, 667–670, que no se cargan ni se avisan).

**Decisión (Jonathan, 04/12/2026).** "Cargar siempre las del mes en curso y también las del mes
anterior, porque ponen avisos que corresponden al mes anterior." Y la orden lleva **el mes de la
fila**: fechas 01–fin de ese mes y campo de clasificación `MM/AAAA` de ese mes, no el de hoy
(`periodo_de`, `GrupoSinAviso.periodo`). En enero, `diciembre` es el del año anterior. Una orden no
mezcla meses: el cambio de mes corta el bloque, y la 2ª posición de otro mes va al PDF como huérfana.

**Calibrado.** ARRE 408403426 / ARME 408403427 (filas 137–138, noviembre): SAP sólo advierte "fecha
de inicio/fin en el pasado" (el robot las confirma), el EQFNR queda `11/2026` y el ARME lo hereda.

**Lote.** Las 121 se cargaron el 04/12 con todas las tareas que usan SAP pausadas desde las 09:37.
~1,9 min por orden y sin degradarse. A las 13:18 se cayó la VPN en el medio del ARME de la orden
118 (ARRE 408403914, Vuelta de Obligado 1118): se confirmó en IW33 que el ARME no había grabado
(los nº siguientes eran de otra comuna) y se creó aparte (408403930); las 2 restantes, 2/2.

Test: `test_puntuales_sin_aviso.py` (`test_mes_en_curso_y_anterior`, `test_una_orden_no_mezcla_meses`,
`test_la_orden_lleva_el_mes_de_la_fila`).

## 04/12/2026 — Puntuales sin aviso: lo que no carga llega al PDF de Guido

**Qué pasó.** El flujo dejaba sus avisos (huérfanas, claves U/V vacías, col O que no entiende) en
`puntuales_sin_aviso.log`, pero ese log **no estaba entre las fuentes** de `..\_alertas\watcher.py`:
ni el PDF semanal ni el 🟡 los veían, y sus fallas tampoco llegaban a Telegram. Y la col O vacía
(filas 667–670) ni siquiera se avisaba.

**Decisión (Jonathan, 04/12/2026).** "Siempre que haya filas con datos que falten van al PDF semanal,
tiene que ser algo automático." Sin preguntar caso por caso.

**Qué se hizo.** La col O vacía se avisa (`agrupar`). El log entra a `FUENTES` como flujo
`puntuales_sin_aviso` ("Puntuales sin aviso"), con lector en `estado_sheet.py` para que el lunes se
saque lo ya corregido. Los errores propios del flujo (orden a medio crear, Drive sin anotar) y la
caída del SAP GUI ("desconectado de sus clientes") son técnicos: tokens en `PATRONES_TECNICOS`.
Medido sobre el log del 04/12: 19 casos al PDF, 8 líneas técnicas a Telegram.

Test: `test_col_o_vacia_se_avisa`.

## 04/12/2026 — Puntuales sin aviso: un corte no duplica, no traba y no se olvida

**Qué faltaba.** Sin aviso, nada en SAP frena una segunda orden para las mismas filas (en puntuales
la frena el aviso): lo único es `puntuales_sin_aviso_ordenes.json`. Y se escribía **después** de
IW31, así que un corte en el Grabar de la ARRE —el 04/12 a las 13:18 pasó en el del ARME— dejaba la
orden creada sin memoria y la corrida siguiente creaba otra. Además, un grupo en la memoria con el
Drive vacío cortaba **todas** las corridas siguientes, y una ARRE sin ARME avisaba una vez y quedaba
a medias en silencio (el grupo deja de ser candidato al anotarse la col C).

**Qué se hizo.**
- La marca va **antes** de IW31. El motor distingue `OrdenNoCreada` (falló antes de grabar o SAP
  rechazó el Grabar: se borra la marca) de `OrdenIncierta` (se cortó grabando: el grupo queda
  trabado hasta que alguien mire SAP).
- Grupo en la memoria con el Drive vacío ⇒ `_retomar`: si la memoria está completa, verifica en IW33
  y re-anota; si sólo tiene la ARRE, verifica, anota y sigue con el ARME (no se había abierto IW36);
  si la ARRE es incierta, `GrupoTrabado`, que **no corta la corrida**: se frenó antes de crear nada.
- `ordenes_sin_arme`: en cada corrida, 🔴 por cada ARRE de la memoria sin ARME y con la col D vacía.
  Si alguien la completó a mano, toma el ARME del Drive y se calla.
- Un error de SAP sale con el caso (`Fila N (dirección): falla al cargar en SAP — …`) y es técnico:
  antes salía como "sin identificar", que el watcher manda al PDF de Guido.
- Cómo se resuelve una orden a medias: `..\_alertas\SOLUCIONES_CONOCIDAS.md`.

Test: `test_puntuales_sin_aviso_memoria.py` (19 casos, con SAP y Drive simulados).

**Y se completa sola (04/12/2026, a pedido de Jonathan).** `completar_ordenes_sin_arme`, al principio
de cada corrida y antes de cargar nada nuevo: relee la ARRE en IW33; busca si el ARME quedó grabado
mirando los 40 números siguientes (clase ARME y **el mismo título**, que IW36 copia); si está, lo
verifica y lo anota; si no, relee la ARRE de nuevo —un "no existe" sólo vale si IW33 anduvo toda la
búsqueda— y lo crea. Se miran siempre los 40, sin cortar en números que no existen: cortar en un hueco
de la numeración podría no ver un ARME ya grabado y crear otro. Calibrado en SAP el 04/12: desde la
408403914 encontró la 408403930 en el número 16 (178 s, ~11 s por orden); un número inexistente vuelve
vacío en 5 s sin trabar nada.

## 11/12/2026 — Puntuales sin aviso: la col T se reconoce por su título, y el mes que falta se avisa

**Qué pasó.** A las 14:09 el flujo frenó con "estructura del Excel: movieron columnas" (🔴). No se
había movido ninguna. Entre el 10/12 y el 11/12 Ale archivó unas 620 filas de PUNTUALES (la solapa
pasó de 813 a 191) y en la col T quedaron 67 `diciembre` y 18 `Cancelado`, que es lo que llevan los
denegados en vez del mes. El control pedía que el 90 % de los valores fueran meses, porque el 24/11 la
columna no tenía título: con el Sheet lleno los cancelados eran pocos; recién archivado, 67 de 85 = 79 %.

**Qué se hizo.**
- La col T ya tiene título (`MES DE LIQUIDACION`, fila 2): con él queda identificada y no se cuentan
  meses, así que tampoco frena si el mes recién archivado la deja vacía. Si le borran el título
  vuelve el control por contenido, sin contar los `Cancelado`. Con otro título, frena como antes.
- Una fila en INIC, aceptada (o 2ª/3ª), sin aviso ni orden y con la col T vacía o con algo que no es
  un mes se avisa (PDF de Guido). Antes quedaba afuera en silencio: 11 de Septiembre de 1888 1306
  EXACTA y LD1 figuran sin cargar en todos los backups del 09 al 11/12. Es la regla del 04/12
  ("siempre que haya filas con datos que falten van al PDF semanal").

**Medido contra el Sheet de ese día (14:25).** Antes: frenado, "sólo 74 de 92". Después: estructura OK,
0 órdenes a crear y esas 2 filas avisadas. La corrida de las 14:08 no dejó nada sin cargar.

Test: `test_puntuales_sin_aviso.py` (`test_cancelados_no_son_columna_movida`,
`test_columna_movida_sigue_frenando`, `test_mes_faltante_se_avisa`, `test_mes_faltante_va_al_pdf_de_guido`).

## 13/12/2026 — Poda lineal: de dónde sale cada regla

La transcripción guardada el 11/12 no tenía el paso a paso (Jonathan pasó la completa el 13/12, y
además tiene el video). Lo que Guido **no dijo** se sacó de las órdenes manuales, leídas en IW33:

- **Una orden = calle + cuadra.** 90 de las 96 órdenes manuales de la solapa juntan una calle + centena
  de chapa; las 6 restantes son celdas sucias. El ejemplo del video (filas 1027–1046, ARRE 408386191)
  es exactamente Cnel. Díaz 1800–1899.
- **Una operación por árbol.** Cnel. Díaz (noviembre): 9 AE + 9 AF. Figueroa Alcorta 408384536
  (octubre, 27 filas) tiene 2 operaciones: es la práctica vieja, no la regla.
- **La ARRE va VERI → PROG y SAP la pasa sola a TFIN** al aceptar el ARME: 408397018 (puntuales sin
  aviso) quedó en PROG el 24/11 por el robot y el 13/12 estaba en TFIN. Todas las ARRE manuales de poda
  están en TFIN por eso, no porque alguien la pase a mano.
- **Destinatario es una columna de la tabla Oper** (no un campo de Ampliación) y lleva la chapa de la
  col C sólo en las de poda (video: 0010–0200 con 1876, 1870, 1862…; las de retiro, vacías). Ninguna
  orden manual lo tiene, ni el `ARB-DG`: se sigue lo que pidió Guido y se le pregunta.
- **Cl.actv.PM = V26** ("PODA VERDE 2026"); la transcripción dice "B-26".
- **La tabla Oper muestra 22 filas** y una cuadra llega a 40+ operaciones. El motor de puntuales
  escribe por índice y sólo deja un warning si falla: acá eso sería una orden con posiciones de menos,
  liquidada sin que nadie lo vea. Se escribe y se relee con `VerticalScrollbar.Position` y el fallo corta.
- **Salir sin grabar con el popup leído**: `_descartar_popup_cambios` aprieta 'Sí' en cualquier popup;
  sobre un "¿grabar?" eso graba. `salir_sin_grabar` lo lee antes. En la calibración del 13/12 el `/n`
  salió sin popup.
- **15/12/2026 — el scroll también al MARCAR para la Ampliación.** La primera orden real (Av. Costanera
  Rafael Obligado 1055, 28 árboles, filas 1218–1245, 56 operaciones) escribió bien las 56 con scroll,
  pero para la Ampliación ARB-DG marcaba las 28 de poda con `GetAbsoluteRow(i)` sin scrollear: la 23
  tiró `The method got an invalid argument` (613) y la IW31 se abortó sin grabar (nada quedó en SAP).
  `marcar_operaciones()` marca de a una ventana y relee las marcas; si el scroll desmarcara alguna,
  corta. `test_poda_lineal.py`, sección 8 (tabla falsa de 22 filas: el código viejo da el mismo error).

## 14/12/2026 — Puntuales aceptados: flujo propio, reparto en una sola función

Guido, videollamada del 14/12 (`transcripcion-videollamada-guido.md`, videollamada 4): el puntual que
entra a SAP con aviso y con mes de liquidación se acepta **en el mismo paso** en que se crea la orden
(*"una vez que vos generás en el 36 la orden, ahí ya directamente lo aceptás"*). Pasos del ARME: ARC →
AR3, EJEC → TFIN → ACEP, liberar, grabar — los mismos que puntuales sin aviso, así que
`sap_puntuales_aceptados` usa `crear_arme_aceptado` / `verificar_arme` de ese motor en vez de copiarlos.

Decisiones de Jonathan (14/12):
- **Flujo propio** (`main_puntuales_aceptados.py`, paso 3c de `run_main.bat`), no un cambio de `main.py`.
- **Mes en curso o el anterior**, como sin aviso (04/12). La orden lleva el mes de la fila
  (`procesar_iw22(..., periodo_orden=)`; sin el parámetro, el mes actual de siempre).
- **Sólo órdenes nuevas.** Las 7 filas que el 14/12 ya estaban en PROG con `diciembre` (PARAGUAY 5205,
  DUMONT, SANTOS 2453, SOLER 4501, soler 4514) no se tocan. CHARCAS 4599 la aceptó Guido a mano en la
  llamada (ARME `408406197`).

**El reparto vive en una sola función** (`drive_client.aviso_se_acepta`), que usan los dos flujos, y se
aplica **después** de las guardas de datos: así `main.py` sigue avisando una sola vez (huérfanas,
claves, altura) y el flujo nuevo no lo repite (silencia el logger de `drive_client`). Es la misma
lección de `denegaod` (31/08): dos criterios para la misma fila dejan casos en un limbo. Medido sobre
el Sheet del 14/12 a las 11:13: 5 avisos pendientes, 4 para `main.py` y 1 para aceptados (GUATEMALA
4477), disjuntos y completos.

- **Col T mixta** (una fila con mes y otra sin, o meses distintos) ⇒ `main.py` (`PROG`) + PDF de Guido:
  el robot no elige cuál vale.
- **Col del mes fuera de lugar** ⇒ todo a `main.py`, como antes del 14/12, y aceptados frena con
  alerta de estructura. Desde el cambio de columnas de ese mismo día el mes SÍ está en
  `HEADERS_ESPERADOS` de puntuales; sin aviso lo saca de su copia porque lo valida por su cuenta (por
  contenido si le borran el título, 11/12).
- **ARME que no quedó en ACEP al releer** ⇒ se anotan C y D con `PROG` (lo que es verdad) y 🔴 a
  Telegram. El nº de orden no se pierde.

## 14/12/2026 — PUNTUALES: la condición pasa a la col O `ESTADO` (columna insertada)

Pedido en la videollamada del 14/12 (Guido: *"ponerlo en esta misma columna, insertar acá"*). Esa
mañana Guido **insertó** la col O `ESTADO`, un desplegable con `Aceptado`, `segunda posicion`,
`tercer posicion`, `Cambiar prestacion y aceptado` y `Denegado`, y la completó para todas las filas
abiertas (91 Aceptado, 41 Denegado, 27 segunda, 12 tercer, 1 cambiar prestación; 32 vacías). Las
`Observaciones` pasaron a la P, y todo lo de la O en adelante se corrió un lugar: especie R, altura
S, mes de liquidación U, claves V/W.

Por qué no se migró a lectura dinámica por header en el momento: eran las 11:40, la corrida de las
13:00 la habría frenado `verificar_sheet.py` (🛑, sin cargar) y la migración toca cinco módulos que
importan las constantes. Se hizo lo que da la misma garantía con menos riesgo: índices nuevos y
**todas** las columnas leídas en `HEADERS_ESPERADOS`, que `verificar_sheet.py` chequea al principio
de cada corrida. Si vuelven a mover una, la corrida frena ruidosamente antes de SAP; nunca lee una
columna corrida en silencio. Los nombres `COL_Q/R/T/U/V` quedan como históricos (los importan los
módulos de puntuales, sin aviso, completar y cancelar). Los mensajes al PDF calculan la letra real
(`drive_client.letra`): decían "col R" para la altura, que ahora es la S.

- **ESTADO vacío con texto en Observaciones ⇒ PDF de Guido** (`msg_estado_vacio`). Antes ese texto era
  la condición y, si no se entendía, se avisaba: sin esto, 7 casos (filas 28, 31, 34, 35, 61, 68,
  180) habrían quedado en silencio. Con las dos vacías no se avisa (reclamo recién bajado, sin relevar).
- `Denegado` lo sigue cancelando `_cancelar_denegados.py` (mismo `es_condicion_no_se_carga`).
- ~~`Cambiar prestacion y aceptado` no se carga: va al PDF hasta que Guido diga quién cambia la
  prestación.~~ Guido lo había dicho en esa misma llamada; corregido el 18/12/2026 (ver esa entrada).
- El backup a git conserva ESTADO, Observaciones y el mes (whitelist actualizada).

Verificado contra el Sheet a las 11:43: `verificar_sheet.py` OK, los mismos 5 avisos pendientes que
antes del cambio, con especie, altura, claves y mes bien leídos, y el reparto con aceptados disjunto y
completo. Tests: todos los de `arbolado\` y los 42 de `_alertas\`.

## 14/12/2026 — Puntuales aceptados: el caso espera si otra fila del reclamo no está lista

Primera corrida real (13:00, paso 3c): 5/5 órdenes creadas y aceptadas, verificadas en IW33 (ACEP,
AR3). Pero tres salieron **con una sola posición**: COSTA, EDUARDO 3055 (`S01324623/26`, orden
408406709, le faltan las filas 175 y 176), CASTILLA, RAMON, MARISCAL 2971 (`S01328265/26`, 408406716,
falta la 189) y MARCHI, MARIA CATALINA 227 (`S01329851/26`, 408406723, falta la 208). A las 13:11:40
el flujo leyó esas filas hermanas sin un ESTADO que se cargue (la col O era nueva ese día y la estaban
completando); a las 13:28 `_completar_ordenes.py` ya las veía listas, pero no las agregó porque la orden
no está en EJEC. Las guardas anti-duplicado funcionaron: ninguna fila generó una segunda orden.

En `main.py` esto se arregla solo (la orden queda en EJEC y el paso 4 le suma la posición). En
aceptados no: **una orden ACEP no admite posiciones**. Desde ahí, `drive_client.hermanas_sin_listo`:
si el reclamo tiene otra fila sin orden que sigue sin procesar (INIC, o col E vacía con fondo blanco)
y no entró al lote, el caso no se crea en esa corrida y avisa por `logger_aceptados` (WARNING → PDF de
Guido, identificado por dirección + aviso). Las denegadas/canceladas no frenan. No lo toma tampoco
`main.py`: el reparto ya se lo asignó a aceptados. `test_puntuales_aceptados.py` (42/42).

Las 4 posiciones faltantes de esas tres órdenes quedan para Guido (agregárselas a una orden ya
aceptada cambia lo que se liquida).

## 14/12/2026 — Cronograma del cliente y bajada de reclamos en producción

**Cronograma**: Jonathan pasó la planilla del cliente con los horarios nuevos (L-V): bajada de
reclamos 09:00 y 12:00, extracciones 10:15, corte de raíz 10:30, agrandar plantera 12:45, puntuales
13:00 y 15:15, intervención 13:15 y 15:00, Rubro B 13:45, Arbolado en EEVV 14:00 (la planilla las
pone juntas en 13:45 como "rubro b eevv"; Jonathan: una a las 13:45 y la otra a las 14:00, para que no
se pisen), **puntuales aceptados 14:45 con tarea propia** (Jonathan: deja de ser el paso 3c de
`run_main.bat`; puntuales sin aviso sigue en las cargas de puntuales), poda lineal 16:30,
reposiciones 16:45, plantaciones 17:00. Cambiaron juntos el Task Scheduler, el watchdog, el semáforo,
el resumen diario, el mensual y el cronograma `demo`.

**Bajada de reclamos** (`docs/flujo-bajada-reclamos.md`):
- La consulta única desde 2025 recorría ~7.700 medidas haciendo scroll en la grilla (97 s) para
  quedarse con ~20. Jonathan: "¿no habría que ver los últimos avisos como dijo Alexis?". Pasó a dos
  consultas cortas con el filtro de la pantalla de selección ("Modificado el" para corte de raíz):
  62 medidas en 16 s, **mismos 18 nuevos, mismos 12 de corte de raíz** (comparadas en SAP).
- Aviso sin texto en IW23 (7 extracciones cargadas por inspección): era un ERROR técnico y mandó un
  Telegram. Es un comentario vacío; Alexis confirmó que se bajan igual.
- `--limit` guardaba la "última bajada OK": la corrida siguiente arrancaba desde ayer y perdía los
  reclamos del 11/12. Una corrida parcial ya no la mueve.
- La fecha límite en CORTE DE RAIZ (`=E{n}+35`) y EXTRACCIONES (`=F{n}+20`) la copia Alexis fila por
  fila; las filas nuevas quedaban vacías. Se copia la fórmula de la fila más cercana de arriba (hasta
  10), ajustada: una fila cargada a mano sin fórmula (CARCANO Y NOBLE) no corta la cadena.
- Puesta en marcha: 3 de prueba revisados por Alexis ("genial todo") y después los 16 restantes.

## 16/12/2026 — Bajada de reclamos: IW67 con un solo resultado abre el aviso

La bajada de las 09:00 del 16/12 cortó con `IW67 no mostró la lista (barra: '', pantalla:
'Visualizar aviso-MT: Incidente via SUACI')` y no copió nada (exit=1, alerta 4e2bd289). La 1ª
consulta (aviso desde 15/12) trajo 13 medidas; la 2ª (aviso desde 2025, modificado desde 15/12)
trajo **una sola**, y con un único resultado SAP salta la lista y abre directo el aviso. El día
anterior esa misma consulta había traído 3 (desde 14/12) y por eso no se había visto.

- `leer_lista` sólo conocía "grilla" o "barra que dice que no hay datos". Ahora reconoce la pantalla
  `Visualizar aviso…` (`UnSoloResultado`) y `consultar_ampliando` corre el piso que filtra
  ("modificado desde" o, en la 1ª consulta, la fecha de aviso) 1, 2, 4… días hacia atrás, hasta 32,
  hasta que SAP muestre la lista. Traer de más es inocuo: `seleccionar` descarta lo anterior a la
  ventana y lo que ya está en el Drive. Se eligió ampliar en vez de leer el aviso de la pantalla de
  detalle porque la grilla trae la medida (código, texto, modificado) y el detalle no sin calibrar.
- Test: `test_iw67_un_resultado.py` (con un doble de la consulta, el título real de la pantalla).
- Nada que recuperar: la ventana arranca en la última bajada OK (08:19), así que la de las 12:00
  copia lo que faltó.

## 17/12/2026 — Poda lineal: el título lleva la cuadra, no la chapa

- La primera orden (ARRE 408408614 / ARME 408408615, filas 972–973) salió `Zabala 2278 - PODA LINEAL`.
  Alexis: "como es poda de corredor tiene que ser de 100 en 100" ⇒ `Zabala 2200`. La agrupación ya era
  por centena; sólo el título usaba la chapa del 1er árbol. El destinatario de cada operación sigue
  siendo la chapa de su árbol (Alexis no lo objetó).
- Corregidas en SAP las dos órdenes con `_diagnostico_sap_titulo_poda_2026-12-17.py` (IW32, sólo si
  decían el título viejo; relectura IW33 OK). El ARME estaba en ACEP y SAP dejó editar el título.
- Sin numeración (Costanera Rafael Obligado 1055, árboles 1…28 — con la chapa formateada como fecha en
  el Sheet): Alexis, "pondría altura costanera rafael obligado 1000". Si la dirección termina en una
  altura, de ahí salen cuadra, título y la altura (destinatario) de cada poda; la chapa no se usa.
  "Altura" = destinatario: es la palabra que usa Alexis para esa columna ("cargarle las claves
  modelos altura").
- Test: `test_poda_lineal.py`, sección 4.

## 18/12/2026 — Puntuales aceptados: también la orden que YA existía

**Qué pasó.** CABELLO 3914 (`S01328501/26`): orden creada el 14/12 sin mes; `diciembre` se cargó el 16/12 y
nadie la aceptó. Lo vio Alexis con el plazo vencido (17/12). El flujo sólo miraba filas en INIC. En los
backups del Sheet del 14 al 17/12 hay **14 órdenes** con el mes puesto después de creadas; la IA no aceptó
ninguna.

**Regla (Alexis, WhatsApp 18/12 11:43):** "una vez que se genera la orden, se manda a hacer, una vez que se
hace se coloca el mes de liquidación … y ahí hay que pasarlo a REOK". Reemplaza el "sólo órdenes nuevas" que
habíamos decidido el 14/12.

**Cómo quedó:** `puntuales_existentes.py`, 2ª mitad de `main_puntuales_aceptados.py`. Activo en la
corrida de las 14:45 desde el mismo 18/12 (OK de Jonathan; `ACEPTAR_EXISTENTES`). A mano,
`--existentes --aviso …`. Test: `test_puntuales_existentes.py`.

**El ARME puede tener menos posiciones que la orden.** `_completar_ordenes.py` agrega la 2ª/3ª posición
sólo a la ARRE ("NO toca los ARMEs ya existentes"), y lo que se acepta es el ARME. Por eso se comparan las
claves del ARME con la planilla y, si no coinciden, no se acepta y avisa por Telegram. **Abierto:** agregar
la posición también al ARME (SALGUERO 1225, leída en IW33
el 18/12 12:05: la ARRE `408408288` tiene 6 operaciones y el ARME `408408289` sólo 2. Con OK de Jonathan se le
agregaron las 4 con `completar_orden` sobre el ARME y se aceptó).

**Supuesto, por analogía con extracciones y corte de raíz:** si el campo clasif. del ARME es de otro mes
(BAEZ 455, creada en noviembre), se pone el mes de liquidación. Para puntuales no lo dijeron.

**Primeras aceptaciones reales (18/12, con OK de Jonathan):** ORTEGA Y GASSET 1929 (ARME `408408286`) y BAEZ 455
(`408394961`, clasif. 11/2026 -> 12/2026), releídas en ACEP / AR3 y en REOK en el Sheet. CABELLO 3914
(`408406703`) la aceptó Alexis a mano: ACEP en SAP.

## 18/12/2026 — PUNTUALES: cambiar prestación + orden, y la Clave Modelo vacía ya no se completa

Alexis, por WhatsApp, sobre el documento de requisitos por flujo. Jonathan dio el OK a las dos cosas.

**`Cambiar prestacion y aceptado`.** Guido, 14/12/2026 10:34: *"cuando dice cambiar prestación, que vaya y
cambie la prestación a poda. Y después le genere la orden … como hace siempre"* (ej.: un reclamo de
extracción que viene puntual). Lo habíamos anotado como pendiente de definir: error nuestro. Ahora es
una 1ª posición más (`CONDICION_CAMBIAR_PRESTACION`), y antes de IW22 `sap_prestacion_puntual.cambiar_a_poda`:
- lee el reclamo en IW23: con orden, cerrado, con más de una prestación o con una que no es de arbolado
  ⇒ no se toca y va al PDF; si SAP falla ⇒ Telegram (`no se pudo cambiar la prestacion`). Nunca hay orden;
- si no, usa `sap_intervencion.derivar` (6.06 / ARP, releído). Si ya estaba en 6.06 / ARP no graba.
- Sólo el texto exacto del desplegable: "cambiar prestacion" suelto sigue yendo al PDF.
Probado con SAP simulado; **falta ver el primer cambio real** desde puntuales.

**Clave Modelo.** Alexis: *"si está vacía que no complete la orden, prefiero que en caso de faltar la clave
modelo sea un error de carga a que se genere una orden con una clave modelo que no corresponde"*. Reemplaza
lo que eligió Guido el 26/11 (U de la 1ª ⇒ `AR-PP01`). Medido: del 27/11 al 18/12, 41 de 83 reclamos
cargados llevaban la clave puesta por la IA. Puntuales sin aviso (Niño) no se tocó: no hablaron de él.

**Estado SAP (col E) vacía.** Un reclamo aceptado con la E vacía no se cargaba ni lo avisaba nadie: MAURE 2258
(`S01342573/26`) desde el 16/12, y REPUBLICA DE ESLOVENIA 1985, MATIENZO 1900 y COSTA RICA 5863 desde el
18/12, los cuatro derivados desde intervención. Con el OK de Jonathan:
- *(reemplazado el 21/12/2026: ahora esas filas se cargan, ver abajo)* `drive_client.detectar_sin_estado_sap` lo avisa (PDF de Guido y 🟡): 1ª posición aceptada, E vacía, fila en
  blanco y ninguna fila del reclamo con orden ni en INIC. La IA no pone el INIC sola en esas filas.
- `intervencion_drive.copiar_a_destino` deja `INIC` al copiar a PUNTUALES (Alexis había pedido sólo aviso y
  dirección; las otras solapas ya traen INIC precargado). Sin ESTADO elegido la fila igual no se carga.

## 18/12/2026 — Con varias posiciones, los datos del árbol caían todos en la primera

Alexis, por Uriarte 1816 (`S01348274/26`, orden `408410053`): la segunda posición no tenía los datos del
árbol; *"deberían figurar en la segunda y en la tercer posición siempre que se cargue la clave modelo AR-PP02"*.
Error nuestro: la IA ya tenía que hacerlo en todas (Guido mostró el paso con un solo árbol).

**Causa.** `_seleccionar_fila_oper` marcaba la fila de la posición sin desmarcar la anterior, y la marca no se
va al volver de la Ampliación (visto en IW33). Con dos filas marcadas el botón abre la primera: la 1ª quedó con
tilo 9 (era laurel 8) y la 2ª vacía. El log decía dos veces "Ampliación abierta" y la relectura inmediata daba
bien, porque releía lo que acababa de escribir en la operación equivocada. El ARME copia la orden.

**Medido en IW33 el 18/12** (las 28 órdenes de PUNTUALES con más de una posición): 23 con alguna posición
vacía (29 posiciones) y, de ésas, 16 con los datos de otro árbol en una posición. Completas, 5: `408407768`,
`408404246`, `408406013`, `408406091`, `408404229`. Los ARME no se leyeron, salvo el `408410055`.

**Arreglo.** `sap_client.cargar_ampliaciones`, compartida por los cuatro caminos: desmarca las demás filas, no
escribe si el nº de operación abierta no es el buscado (el número y no la clave: la 2ª y la 3ª son las dos
AR-PP02) y al final relee todas. Si algo no coincide sale el 🔴 de "no se pudo completar la ampliacion".
Selección y relectura probadas en IW33; **falta ver la primera orden real** con varias posiciones.

**Pendiente:** corregir las 23 ya hechas. Casi todas están aceptadas: falta que Alexis diga cómo. Las de meses que ya no están en la solapa no se revisaron.

## 21/12/2026 — Puntuales: la col E (Estado SAP) vacía ya no frena la 1ª posición

Alexis, por MAURE 2258, REPUBLICA DE ESLOVENIA 1985 y COSTA RICA 5863: *"el estado sap al figurar un reclamo que
se descarga desde el sap SIEMPRE VA A ESTAR EN INIC, por ende no deberia ser condicion necesaria que figure en
INIC. Lo que si tiene que verificar la IA es lo que figura en la columna O o si tiene el mes de liquidacion"*.

**Era regla explicada, no error nuestro.** Guido, primera videollamada: *"filtrar la columna e, cuando diga Inic"*;
y el 11/12 se lo repetimos a Alexis. Los cuatro los copió una persona a PUNTUALES con la E vacía; el 18/12 a las
13:00 se saltearon con el aviso al PDF. Esa tarde les pusieron INIC y mes, pero después de la corrida de
aceptados de las 14:45: esperaron hasta el 21/12 14:45.

**Cambio** (Jonathan, 21/12/2026), en `agrupar_pendientes`: la fila con la E vacía abre el reclamo en la 1ª
pasada si su col O es 1ª posición (`aceptado` / `cambiar prestacion y aceptado`), está en fondo blanco y
**ninguna** fila del reclamo tiene ARRE ni ARME (si no, duplicaría la orden; lo que le falta a una orden lo
informa `detectar_posiciones_huerfanas`). Una 2ª/3ª posición sola sigue sin abrir nada. Sin poder leer el
color, una E vacía no abre. Las E con PROG/REOK/OPER/CANC no cambian: son la marca de "ya procesada".
`detectar_sin_estado_sap` se sacó: lo que avisaba ahora se carga. Vale para `main.py` y puntuales aceptados
(comparten la función); sin aviso (Niño) no se tocó.

**Medido contra el Sheet del 21/12:** las filas con ESTADO cargable, sin ARRE/ARME y en blanco son 6 y las 6 ya
estaban en INIC; el lote de las dos corridas da lo mismo antes y después (aceptados: 235-236, 247, 253).
Las 3 en REOK sin orden (11, 26, 216) tienen color y quedan afuera.
Fijado en `test_posiciones_hermanas.py`, `test_condiciones_mal_escritas.py` y `test_puntuales_aceptados.py`.

## 22/12/2026 — Poda lineal: la orden que ya existe se agrupa por ARME con los árboles, y decide SAP

Videollamada 7 con Alexis: la poda lineal pasa a ser dos flujos, **Carga de órdenes · Poda lineal** (el
relevamiento: ARRE + ARME en `EJEC` liberado, Drive en `OPER`) y **Aceptación · Poda lineal** (el de
siempre, que ahora también acepta en IW32 el ARME que dejó la carga).

Leyendo la solapa `PODA` el mismo día:

- La carga deja **una fila cabecera por cuadra** (`Zabala | 2.300,00 | 2400`, del 2300 al 2400) con clave
  `-` o vacía, sin mes, y ARRE + ARME + `OPER`: 88 órdenes así, sin ningún árbol todavía. Las filas de
  árboles se agregan después con el ARME y el mes (Zabala 965–970 → ARME `408388048`). Agrupando por
  ARME **todas** las filas, la cabecera sin mes hacía esperar a cada orden ("árboles con y sin mes").
  Por eso se agrupan **sólo los árboles** (`es_cabecera`: sin clave de poda y sin mes).
- **El Estado SAP del Drive no dice si el ARME está aceptado**: Zabala 2300 tenía sus 6 árboles en
  `REOK` y el ARME `408388048` estaba en `EJEC` en la pantalla de las 10:51 (Alexis: *"todos estos hay
  que aceptarlos"*). Lo decide SAP al abrirlo; los que están `ACEP` se anotan en
  `poda_lineal_aceptadas.json` para no reabrirlos cada día.
- **Cnel. Díaz 2690**: un solo árbol con el ARME `408386249` y 12 árboles de la misma cuadra y mes sin
  él (filas 992–1003). Aceptar ese ARME lo dejaría liquidando 1 árbol de 13, y una orden aceptada ya no
  admite posiciones. Guarda: árboles de la misma cuadra y mes sin el ARME ⇒ espera y PDF.
- El Estado SAP de la carga (`OPER`) no alcanza como disparador: hay 41 filas en `OPER` sin nº de orden
  (cargadas a mano sin anotar) y 368 sin nada. El disparador quedó ilegible en el audio y se le pregunta
  a Alexis; mientras tanto la carga no carga nada (`DISPARADOR = None`).

## 23/12/2026 — Poda lineal es una orden por cuadra, tenga o no el nº en el renglón

Respuestas de Alexis (`transcripcion-videollamada-guido.md`, videollamada 7, §5). Lo que cambió:

- **El árbol sin nº va en la orden de su cuadra.** Hasta hoy sólo se miraba la ARRE de filas con el mismo
  mes: un árbol con mes en una cuadra que la carga ya había abierto (cabecera `CNEL DIAZ | 1.400,00`, sin
  mes) habría creado **una segunda orden**. Eran 23 cabeceras con la chapa `9.999,99` y 24 con `9999 9999`,
  que el código no leía como cuadra. No llegó a pasar: no había ningún árbol así. Dos órdenes en la cuadra
  (Del Libertador 2200, 11 de Septiembre 1800) ⇒ no se adivina, PDF.
- **`ACEP` en SAP no alcanza para dar por buena una orden**: se comparan las claves. El 22/12 16:30 se habían
  anotado 4 sólo por el status; sin `claves_ok` se vuelven a revisar.
- **Sin ampliación.** En el video del 11/12 había pedido la clave de campo `ARB-DG` sin especie; el 23/12
  escribió que en poda lineal eso no se carga. Las órdenes manuales nunca la tuvieron y en la carga que
  grabó el 22/12 tampoco la puso.
- **`INIC` es la marca de la carga**, y la tarea de las 11:00 ya estaba dada de alta: por eso la primera orden
  real espera en `CARGA_HABILITADA`, no en el disparador.

## 23/12/2026 — Aceptar una orden ya creada corrige la clave que había autocompletado la IA

OLLEROS 2141 (S01062211/26, ARRE 408378283 / ARME 408378284). El 05/10/2026 se cargó con U y V vacías en
la planilla y la IA puso `AR-PP01` / `AR-RP01`. Ellos escribieron después `AR-RP03` (tipa de 25 m) y el
22–23/12 el mes de liquidación. La corrida de las 17:40 frenó bien: "le faltan AR-RP03, le sobran AR-RP01".
Reintentarla no servía: la diferencia la habíamos creado nosotros. Guido ya había pedido (26/11/2026)
corregir las órdenes con claves de la IA que no estuvieran aceptadas; ésta tenía sólo la 1ª posición y
aquel relevamiento miraba 2ª/3ª.

- `claves_autocompletadas.json`: qué claves puso la IA en cada ARME, sacado de `arbolado.log` (395 órdenes).
  Es una lista cerrada: desde el 18/12/2026 no se autocompleta nada.
- `puntuales_existentes.claves_a_corregir`: sólo si TODA la diferencia con la planilla es de claves de esa
  lista y el ARME tiene sus 2 operaciones por posición. Cualquier otra diferencia frena como antes.
- Se corrige el ARME, que es lo que se liquida. La ARRE queda con la clave vieja, igual que en las que
  corrigieron ellos a mano (26/11/2026).
- Calibrado en IW32: al cambiar la clave, SAP cambia también el texto de la operación.
- La primera relectura en IW33 tras grabar ACEP no encontró la tabla Oper; un minuto después leía bien.
  `_releer_aceptado` la reabre hasta 3 veces.

Test: `test_puntuales_existentes.py`. Entre las que siguen en PROG hay otra con claves de la IA distintas
de la planilla: CARRANZA 2045 (S00921673/26, ARME 408365560). Además le falta la 3ª posición en el ARME,
así que cuando le pongan el mes va a frenar.

## 29/12/2026 — Bajada de reclamos: "Modificado el" buscaba un solo día

Alexis (29/12, 11:54): los cortes de raíz modificados el 28 y el 29/12 no estaban en el Drive. La consulta
de IW67 cargaba "Modificado el" desde (`AEDAT-LOW`) y dejaba vacío el hasta (`AEDAT-HIGH`): SAP lo toma
como **fecha exacta**. Las corridas del 28/12 buscaron el 23/12 y el 27/12 (dos veces), la de las 09:00 del
29/12 el 27/12, y recién la de las 12:00 el 28/12. El log lo mostraba desde el 15/12: "desde 13/12" sin
resultados y, cinco minutos después, "desde 14/12" con 3.

- Entraron tarde CABELLO 3331, DEMARIA 4550, HUMBOLDT 1591 (29/12 12:01) y MEDRANO 1429 (un día). Lo
  modificado un viernes o antes de un feriado podía no entrar nunca.
- Releído en SAP con el rango 11/12–29/12: de 19 cortes de raíz abiertos sólo falta 3 DE FEBRERO 1223, y es
  por otra causa (ya estaba en PUNTUALES): ver el punto siguiente.
- Ampliar hacia atrás con un solo resultado (16/12) tampoco servía con la fecha exacta: buscaba **otro** día.
  Con el rango hace lo que dice.
- La comparación del 14/12 entre la consulta vieja y la corta dio igual porque todo lo de corte de raíz de
  esa ventana se había modificado el mismo 11/12.

Test: `test_iw67_modificado_rango.py`. Consulta de control: `_diagnostico_sap_corte_raiz_modificado_2026-12-29.py`.

## 29/12/2026 — Bajada de reclamos: cada reclamo en la solapa de su prestación

3 DE FEBRERO 1223 (S01251978/26) estaba en PUNTUALES desde noviembre y el 29/12 pasó a corte de raíz (6.09). No
se bajaba porque el anti-duplicado miraba **todo** el Sheet: lo habíamos decidido nosotros a partir de "que no
estén repetidos" (Alexis, 14/12). Respuesta de Alexis a Jonathan (29/12): *"Si. En cada pestaña debería figurar
el reclamo según la prestación que tiene."*

- Repetido es estar en una solapa **de la misma prestación** (`destino_que_cubre`), con sus historiales.
  RUBRO B comparte 6.10 con PLANTACIONES, y PODA / EMERGENCIAS PODA comparten 6.06 con PUNTUALES.
- `SLA 18/12` contaba como "ya está en el Drive" y es un informe: ya no.
- "Modificado el" cuenta en todas las prestaciones, no sólo en corte de raíz: un reclamo viejo que pasaba a otra
  no entraba (CERVIÑO AV. 3301, S01336676/26: aviso 14/12, modificado 23/12). La fecha que se escribe sigue siendo
  la de aviso, salvo en corte de raíz.
- La fila de la solapa vieja no se toca. Alexis (29/12, 14:02): *"Está ok que quede en las dos pestañas yo lo corrijo
  cuando lo veo"*. Jonathan (29/12): en `Observaciones` va anotado a dónde pasó, para todas las prestaciones. Se
  agrega al final porque ahí está lo que escribió el inspector, y PUNTUALES la ignora: si no, cada reclamo
  cambiado iba al PDF pidiendo un ESTADO que ya no corresponde.
- La memoria guarda todas las solapas a las que se copió (`antes`).
- Convive con intervención: al derivar copia al destino, y la bajada lo encuentra ahí. Lo que ellos derivan a mano
  en SAP sin copiarlo (ARCOS 1320, `DERIVADO` sin Estado) ahora también aparece en su solapa.

## 29/12/2026 — Puntuales aceptados: también el mes de liquidación siguiente

**Qué pasó.** El 29/12 cargaron `Enero` en puntuales hechos el 28 y el 29/12. La corrida de las 14:45 anduvo bien
y no aceptó ninguno: el mes tenía que ser el en curso o el anterior, un límite que puso Jonathan el 14/12.

**Regla (Alexis, 29/12/2026, por Jonathan):** mes en curso, anterior o próximo pasan a REOK. Vale para la orden ya
creada y para la que se crea aceptada. Puntuales sin aviso (Niño) no cambió: no hablaron de él.

- **El año.** `periodo_de` toma un mes posterior al de hoy como del año pasado: en diciembre, `Enero` daba
  01/**2026**. `drive_client.periodo_de_aceptacion` lo fecha en 01/2027. El auditor (`auditor_sap._mes`) tenía el mismo error.
- **SAP lo permite:** CABRERA 6055 (ARME `408407018`), aceptada el 29/12 con clasif. 01/2027 y releída en ACEP / AR3.
- **Las órdenes nuevas con el mes siguiente** llevan también las fechas de ese mes (01 al 31/01/2027), por la regla
  de que la orden lleva el mes de la fila (14/12). Falta ver la primera real.
- **Sin tocar:** los `periodo_de` de poda lineal (lo usan emergencias, aceptación de extracciones y Rubro B arbolado) y
  de aceptación de corte de raíz conservan el error del año, y esos flujos leen todos los meses.

Test: `test_puntuales_aceptados.py`, `test_puntuales_existentes.py`.

## 29/12/2026 — Puntuales: el nº de reclamo y la Clave RP se copian de la fila de arriba

UGARTECHE 3306 (S01372030/26): la 2ª y la 3ª posición vinieron sin aviso y sin Clave RP, y con `Enero` la orden iba a
salir ya aceptada con 1 de 3 posiciones, como HONDURAS 3846 el 16/12. **Jonathan (29/12):** usar el aviso de la primera
posición en la 2ª y la 3ª; y *"cuando la clave rp está vacía copia la fórmula del de arriba"*.

- `completar_planilla.py`, al empezar `main.py` y `main_puntuales_aceptados.py`. Escribe en la planilla y relee.
- **Reemplaza** el "sólo avisar" del 17/12 (Jonathan) y, para la Clave RP, el "no se completa" del 18/12 (Alexis).
  La Clave RP no se adivina: es la fórmula de la planilla, que la saca de la altura (458 de 458 filas la tienen).
- **Sin altura no se copia:** la fórmula da `AR-RP01` con la celda vacía. **Con otra dirección tampoco se copia el
  aviso** (AGUADO 2871 debajo de GASCON 1372): se sigue avisando.
- La Clave Modelo sigue sin completarse. El fenómeno del Niño no cambió.

Test: `test_completar_planilla.py`.
