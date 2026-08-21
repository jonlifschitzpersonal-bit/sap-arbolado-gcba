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
