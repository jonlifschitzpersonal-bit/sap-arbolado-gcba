# Transcripción — Videollamada de relevamiento con el cliente

> Fuente de verdad sobre el proceso de negocio de arbolado, explicado por el equipo del GCBA (Guido y otro integrante).
> Consultar acá ante cualquier duda del flujo. Si lo que se necesita NO está acá, preguntarle a Guido.

**Título:** Tree maintenance service — work orders, SAP system, and punctual claims process
**Fecha:** 28 de mayo
**Participantes:** Jonathan

---

## Transcripción

**Them:** ¿No se escuchás? Ah, escuchaba. Un poco. Bueno, escuchá, lo que vamos a ver hoy es sobre la empresa de mantenimiento que se ocupa del arbulado público en la comuna. Esa empresa está encargada de todos los trabajos relacionados a árboles acá en Comuna, y nosotros, como teoría de aplicación, le órdenes de servicio a que la empresa ejecute y aceptamos los trabajos una vez que la empresa todo lo que nosotros le pedimos. Enarbolado hay distintas prestaciones. Una son los puntuales. Los puntuales vendrían a ser los reclamos de poda de vecinos que se quejan por porque tienen una rama que se le hace a la ventana, porque el viento les choca una con el balcón, etcétera. A eso denominamos puntuales. Reclamos de poda de vecinos. Después tenemos la prestación de cortes de que es cuando las raíces de un aval levantan la vereda, y ahí somos nosotros los responsables de ejecutar ese corte de raíces y el arreglo de la Después tenemos la prestación de excepciones. Según una ley, tenemos como cuatro motivos para extraer un árbol. Es cuando está enfermo, corre peligro y refiere en un una obra pública, etcétera. Entonces, por ese motivo también hacemos excepciones de adverts. Las extracciones de árboles llevan los cortes de raíz llevan también el arreglo de la vereda. Porque muchas veces cuando se extrae un árbol se rompe un poco más de la madera, entonces también se el armado nuevamente de la plantera o el cierre de la plantera y se con vereda. Después tenemos la prestación de plantaciones, que es cuando tenemos plantas los vecinos piden plantar árboles, se plantan árboles. Después tenemos la prestación de poda. Nosotros le llamamos poda lineal, que vendría a ser las podas planificadas. Las podas que son por corredores, Es decir, vamos a podar desde Santa Fe al dos mil quinientos hasta Santa Fe al tres mil, listo. Todos esos ejemplares se pueden. Y después tenemos una prestación más, que son las emergencias. Que son casos públicos que suceden a cualquier hora del día y que se tratan como una emergencia. No tanta planificación de eso, sino que sucede va a la mesa y luego nosotros verificamos realizado. Ahí, a grandes rasgos, te conté lo que hace la presión de arbolada. Para comunicarnos con la empresa, nosotros utilizamos el sistema SAP cargarle las órdenes también para certificar los trabajos realizados. A la vez utilizamos un drive compartido que tiene diferentes solapas en la parte del drive, donde trabajamos en cada solapa una prestación distinta. Ahora te voy a compartir pantalla y te voy a cómo es el drive, y después Guido te pasará a explicar cómo es el sistema SaaS. En esta reunión solo nos vamos a enfocar en los puntuales. En esa sola que dice puntuales.

**Me:** Okay.

**Them:** Y esto Bueno. Entramos al tray de arbolado, que vos ya lo tenés compartido, ¿o no?

**Me:** Creo que no.

**Them:** Ahí sí. Que te escucha mal, amor,

**Me:** Esperá que me voy al comedor, porque no sé va bien el WiFi acá.

**Them:** No parece. Pues, le digo, perfil de

**Me:** Ya está bien.

**Them:** Chatás?

**Me:** Sí.

**Them:** Ahora le vamos a explicar cómo encarar las órdenes qué se hacen y, después, pues, nosotros Bueno, ahí te ahí te compartí el también. Se llama, en el que trabajamos con la empresa Roblox, se llama seguimiento argulado veinte veintiséis. Vas a ver que tiene diferentes solapas en la parte inferior, Ahora vamos a trabajar puntualmente en la solapa que se llama puntuales. Ahí lo que ha seguido, o Ale, todos los días es del sistema SAP todos los reclamos que se ingresaron de vecinos. Entonces, coloca la dirección, el número de reclamo, el estado que está en Init, como ingresa, la fecha en que el vecino hizo el aviso, Acá se nos cargan los días que tenemos para ejecutar la tarea, son cuatro días hábiles, Acá tenemos los datos del vecino, Y luego, a partir de la columna o, en adelante, están los datos del relevamiento hicieron nuestros inspectores de arbolita. Entra un lo inspeccionan los el equipo de ingenieros agrónomos, carga acá las tareas que hay que realizar. Ejemplo aceptado, es un plátano, tiene altura de veintiséis, etcétera. Y hay que cargar el SAP una orden por renglón del drive. Con la información que está desde la columna o hasta la s, Como lo debería hacer diariamente a las ocho y media de la mañana? Debería Claude fijarse en la columna e, del Drive seguimiento arbolados o el APA puntuales, lo que diga init, y lo que diga Init, ese renglón debe generar una orden de SAP. Una vez que crea la orden de SAP, le va a salir el arme, el r y el arme, y tiene que cambiar el modificar el estado en la columna e, y poner que... Oper. Pro. Pro. Si todavía no están los el medio de liquidación, pero Ok, pro. Eso vendría a ser por el dryer. En resumen, tiene que entrar a la solapa de puntuales todos los días o y media, filtrar la columna e, cuando diga Inic, con los datos que tienen ese renglón, que entrar a SAP, generarle una orden de trabajo, y ahí les va a saltar la un número que es el r para completar en la columna c del driver, Después le va salir un arre para completar en la columna d del driver. Y después en la columna d tienen que modificar el init, el estado de init, a ¿Me dijiste recién? Sí, A Ese vendría a ser el trabajo de carga de órdenes. Ahí te explica Guido cómo se hace carga de una orden. Vamos, si querés, al al más antiguo. Vamos ahora para mostrarte a a la fila veinte, y cargar esa ahora. Dale. Ah, también hay que explicarles lo de la columna por cosa? Que si está aceptado, lo puede cargar. Claro. Es como una condición, si no es aceptado. Si dice segunda posición, también lo encargaron, lo que no tiene que cargar es cuando dice No, tenía dos. Otra cosa importante del drive es que Claude debería cargar las órdenes de los renglones, en donde en la letra o aceptado, o segunda posición, o tercera posición. Si en la columna o dice denegado o cancelado, no debería cargar esa orden. Ya que lleva a otro sistema.

**Me:** Okay.

**Them:** Hasta ahí va bien.

**Me:** Sí.

**Them:** Bueno, ahí sigue ido con la parte de SAP.

**Me:** Vale.

**Them:** Te vamos ver cómo es la carga de una un renglón, ejemplo, Bueno, por ejemplo, vamos a hacer este en la fila veinte, Lo que tiene que hacer es copiar el número de aviso ir a ir a este, al I doble v veintidós. Doble clic, copia el número de aviso, enter, y ahí ya entra la orden. Lo primero que tiene que hacer es cambiarle el nombre a la orden y ponerle ppu. Después, lo que tiene que hacer es cambiar el estado pasarlo a plan, y a ver Volvé para atrás. Y acá en orden, crear Bueno, primero va a tener que guardar. Y ahí volver a Y ahí volver a entrar otra vez al número de aviso. Y ahora sí, en la orden crear, va a tener que poner arre en clase de orden, y en el puesto de trabajo responsable va a poner c catorce guion cero cero cero uno. Y ahí le da continuar. Acá enter. Enter otra vez. Y ahí ya entra la orden. Y cuando entra la orden, lo que va a tener que hacer es, en clave at pm, va a tener que poner m t u, perdón, PPU y en la fecha de inicio, la fecha de inicio de mes, y la fecha de fin, la del fin de mes. Después Después en upper, que va a hacer, va a tener que que que cargar las claves que están en el drive, que ahora te digo que cuál no están, Va a tener que cargar las claves que están en la columna u, y en la columna de corta. Y las va a pegar acá en Oper. En clave modelo, va ir. La clave, y en duración, va a ir uno. De ahí lo mismo. Y ahí lo mismo. La clave de retiro de poda, que es la columna b corta. La copia y también en duración va uno. Enter. Y lo último que va a ser, en la primera en la primera clave que copia, que sería la de la columna u va a seleccionar la fila, con el botón de acá, y una vez que está seleccionado, que aparece en naranja, va a ir a ampliación. En ampliación le va a aparecer, esto va a rellenar. En clave de campo, va a poner a r b guion d g. Enter. Y acá va a poner los datos que tiene el árbol. En especie, va a copiar de la columna q, la especie que es, bueno, en este caso es un finos, Entonces, en especie, voy a poner ficus. Y lo último que va a copiar de la columna r, va a ser la altura del árbol. Y lo va a pegar en altura de popa. Y ahí vuelve para atrás, con el botoncito verde. Y una vez que sale, se selecciona la fila y se va a en place. En Emplás, bueno, como es un aviso de vecino, esta viene cargado. Ya el emplazamiento, cero cero veintidós área de empresas c catorce, lo único que hay que agregar en el campo de clasificación es el mes y el año en el que se está ejecutando la la orden. Cero cinco del veinte veintiséis. Y antes de salir de la orden, cambia el estado. De Init, ella viene así, lo pasa a Berry, y de Berry a pro. Vuelve para atrás y guarda la orden. Y acá ya generada la que sería la orden. Acá la copia, hace doble clic acá abajo, la copia, la pega en la columna c. Y ahora, hay que hacer el arm de esta orden. Para hacer el arm, se vuelve para atrás y se va al IW treinta y seis. En clase de orden, va a ir arme En orden superior, el número de orden. Y en orden, también el número de orden. Ahí le da enter, y acá va a ser el título, va a copiar el mismo título, En la clave add, va a poner PPU otra vez, y el grupo plan. Lo va a cambiar, va a ser a r c y el responsable puesto de trabajo, a ser argion, catorce. Y después cambia el estado. De Indy que está el estado, lo pasa al GEC, Vuelve para atrás. Toca liberar la banderita. Y por último, se guarda la orden, se graba. Y abajo ya nos aparece el número de armas generadas. Doble clic, el número se coke,

**Me:** Yep.

**Them:** y se pega en la columna d. Y esto se cambia el estado a En la columna e del drive. En la columna e del drive. Y ahí ya queda, mira... Bueno, ahí terminamos.

**Me:** Bueno, perfecto.

**Them:** Solte. Vos nos mandás el el mismo informe que nos mandaste ayer y lo revisamos, ¿no?, para ver si algo no se entendió.

**Me:** Sí, sí, sí, ahora te lo mando un rato.

**Them:** Ay, la ya la tenés. Sí, está ahí, ya está separada. Bueno, vos alguna duda, no, no, después nos mandas por el grupo.

**Me:** Después te mando. Sí, sí.

**Them:** Dale, gracias. Gracias, Juní. Chau,

---

## Aclaraciones posteriores de Guido (fuera de la videollamada)

- **29/05/2026** — Antes de crear la orden, el estado del aviso debe avanzar **INIC → PLAN → VERI**. Recién con el aviso en VERI, SAP habilita la creación de la orden (con el ícono al lado del campo "Orden", no con el menú).

---

## Videollamada 2 — 01/06/2026 — Flujo de cancelación de avisos denegados

**Tema:** Cómo cancelar en SAP los avisos que vienen como "denegado" o "cancelado" en
la col O del Drive (los que el flujo principal ignora).

### Transcripción resumida

Guido: cuando la empresa pone un aviso como **denegado** (generalmente; raramente **cancelado**)
en el Drive, justifican el motivo en col O en pocas palabras: "denegado no hay árbol",
"denegado no hay invasión", "denegado pide semáforo", etc. Si dice denegado/cancelado,
**se cancela el aviso en SAP**.

**Pasos en SAP:**

1. Copiar el número de aviso de col B del Drive.
2. **IW22** → pegar el aviso → entrar al detalle.
3. Hacer clic en el botón **"Texto"** al lado del título → abre el editor de texto largo.
4. Escribir: **`el ejemplar no requiere intervención`**.
5. Volver al detalle del aviso con la flecha verde (F3).
6. Cambiar el estado del aviso: **INIC → PLAN → CANC** (con el botón de status).
7. Volver atrás y **grabar** (botón de guardar).
8. SAP confirma "aviso grabado" y el aviso queda cancelado.

**En el Drive:** cambiar col E de `INIC` a `CANC`. La fila debería cambiar de color al rojo.

### Aclaraciones / decisiones

- **Filtro técnico de col O para el script**: condición normalizada (sin tildes, lower)
  que **empiece con "denegado"** o **"cancelado"**. Cubre todas las variantes
  ("denegado", "denegado no hay árbol", "Denegado. No se requiere poda", etc.).
- Los avisos con col O = denegado/cancelado **nunca se mezclan** con los aceptados:
  Guido confirmó que un aviso tiene una única condición de relevamiento aplicable a
  todas sus posiciones.
- El cliente quiere este flujo **separado** del de cargar órdenes nuevas (`main.py`).
  Por eso se hizo `_cancelar_denegados.py` como script auxiliar manual, no como parte
  de la corrida diaria del scheduler.

### Implementación

Ver `_cancelar_denegados.py` y `docs/sesiones/archivo/sesion-09_2026-06-01.md`.

Trampa crítica detectada en sesión 9: SAP abre el editor de texto largo en modo **Word**
por defecto, que la SAP Scripting API NO puede manipular. El script alterna al editor
clásico de líneas vía el menú **Pasar a > Cambiar editor** (`mbar/menu[2]/menu[2]`)
cada vez que entra al texto. El cambio no es persistente entre aperturas.

---

## Videollamada 3 — 11/12/2026 — Poda lineal y problemas de intervención de arbolado

Con Guido y Alexis. Fuente: transcripción literal (pegada por Jonathan en la sesión del 11/12) +
resumen de Granola (`https://notes.granola.ai/t/96b3ae5f-777c-4ed6-92c4-935a025e34aa-009c2hma`).
La primera parte (poda lineal) no estaba en la transcripción pegada el 11/12; Jonathan pasó la
completa el 13/12.

### Problemas de intervención de arbolado (prioritario: SLA de 2 días)

Solapa `Problemas de intervención de arbolado`. Alexis la carga con la bajada diaria (todos los
avisos con prestación `6.13 PROBLEMAS CON INTERVENCION DE ARBOLADO`). El SLA mide **2 días**: hay
que cambiarles la prestación rápido, porque si no el reclamo vence. El inspector completa la
**col G `Estado`** (desplegable) al mediodía o al día siguiente. **La col E `estado en sap`** es el
control de ellos: ahí va `DERIVADO` cuando se cambió la prestación y `CANC` cuando se canceló. El
aviso siempre está en la **col B**.

Qué se hace según la col G (en IW22, pestaña Prestaciones, grupo de códigos **siempre 6**):

| Col G | Qué se hace | Se copia a |
|---|---|---|
| Rubro B | prestación `6.10` (plantaciones: es la que más días tiene de SLA, ~180) | solapa `RUBRO B` |
| Plantaciones | `6.10` | solapa `PLANTACIONES` |
| Puntual | `6.06` (poda de ramas integral y despejes) | solapa `PUNTUALES` |
| Extracción | `6.11` (solicitud de extracción) | solapa `EXTRACCIONES` |
| Corte de raíz | `6.09` (corte de raíces que producen rotura) | solapa `CORTE DE RAIZ` |
| Poda lineal | `6.06` + **`AR1` en la primera pestaña del aviso** (grupo planificador): así la subsecretaría ve que es lineal y no puntual | solapa `PODA` |
| Cancelado | estado del aviso → `PLAN` → `CANC`, grabar | — |
| Mantenimiento | se cancela igual (no se le puede generar orden) y **además** texto: `El ejemplar no requiere intervención.` (primero se cancela, después Texto, se escribe, atrás y grabar) | — (muere ahí) |
| Realizado | el inspector ya lo hizo; en SAP no se le puede generar orden ⇒ se cancela. Alexis dijo que va a sacar la opción y poner Cancelado | — |

Copia a la otra solapa (pedido de Alexis, "doble check de que el reclamo no se perdió"): **sólo
número de aviso y dirección**; el resto lo completa Alexis. En todas las solapas es dirección + aviso
en A-B, **salvo Plantaciones, que arranca en la col B** (la A tiene un número). `PODA` está al revés
(A = aviso, B = calle, C = chapa): Jonathan decidió (11/12/2026) partir la dirección en calle y chapa.

Plantaciones vs. Rubro B lo decide Alexis al relevar (si el ejemplar está en mantenimiento, se
deniega; si no, va por Rubro B para pedir los tutores).

### Poda lineal (transcripción completa, pasada por Jonathan el 13/12/2026)

Estacional: fuerte en invierno, desde ~abril; durante el año hay algo de "poda verde". Alexis: es lo
**último en prioridad**, pero se programa **diaria** (Jonathan: "si no se hace, no se hace").

Guido, literal: *"se va a hacer de la misma manera que, por ejemplo, el de corte de raíz cuando no
tiene aviso, y lo único que van a cambiar es el grupo planificador y esas cosas, pero después es igual."*

- **Cuándo**: *"cuando esté con el mes de liquidación, de la columna Z"* se genera la orden. Siempre
  son varias posiciones ("en esta 20 posiciones, es lo normal"), *"se respeta por la altura"*.
- **Aviso**: *"en el 90 % de los casos van todos sin aviso"*; puede venir con aviso cuando un reclamo
  de poda puntual se pasa a lineal — *"ahí el proceso es igual"*.
- **IW31**: clase ARRE, ubicación técnica `B-VP`. Título: *"la dirección de la columna B y la altura
  de la columna C de la primera"* + poda lineal. Grupo planificador **AR1**, puesto responsable
  `C14-0001`, *"acá lo que va es B-26"* (es la Cl.actv.PM: en SAP es **`V26`**, "PODA VERDE 2026").
  Fecha de inicio y fin.
- **Oper**: *"todas las claves que le corresponden a la posición, que son las que están en la columna
  AE"* **y las de retiro de poda** (col AF). Duración 1 en todas.
- **Ampliación**: se seleccionan **sólo las claves de la col AE** → clave de campo `ARB-DG`. Especie
  **no** hace falta. *"En destinatario sí va a ir la altura de las direcciones, de la columna C."*
- **Emplaz.**: emplazamiento `0022`, área de empresa `C14`, campo de clasificación = el mes.
- **IW36**: igual que siempre; grupo planificador AR1 → **AR3**, puesto responsable "AR-14" (en SAP
  `AR-MA-14`). Status INIC → EJEC → TFIN → **ACEP**. Liberar con la banderita y grabar.
- **Drive**: el ARME se pega en la **col F** (el ARRE en la E).
- **Mes** (Alexis): puede no ser el exacto (cierran el 25); se filtra por mes al liquidar. *"Mientras
  tenga el mes y la pongas en aceptar, ningún problema."*

Contrastado con la orden manual `408404550` / ARME `408404554` (IW33, 13/12/2026): título
`RUFINO ELIZALDE y castilla PODA`, ILART `V26`, AR1, VAPLZ `CUADC14`, fechas 01–30/11, Oper = 5 AE
en orden de fila + 5 AF (dur 1), Emplaz `0022`/`C14`/`11/2026`, ARRE en `TFIN`; ARME AR3, `AR-MA-14`,
`ACEP`, LIB. En la solapa, cada orden manual agrupa una **calle + cuadra** (90 de 96).

### Otros acuerdos de la llamada

- Puntuales: Alexis va a crear una columna con **validación de datos** (Aceptado / segunda posición /
  tercera posición / cambiar prestación + aceptado) en lugar de interpretar observaciones libres.
- Cambio de prestación desde puntuales: misma columna, con macheo a la prestación destino en SAP.
- Próxima reunión: viernes 18/12/2026. Jonathan manda antes avisos de prueba de los dos flujos.

---

## Videollamada 4 — 14/12/2026 — Desplegable de puntuales, puntuales aceptados y bajada diaria

Con Guido Villaverde y Alexis Galimberti. Fuente: transcripción literal de Granola (pegada por
Jonathan el 14/12) + 33 capturas de pantalla de la llamada. El resumen automático de Granola
(`https://notes.granola.ai/t/7bf3cdf6-0fe8-494e-a056-d077b75f3f2d-009c2hma`) tiene errores de
transcripción: donde dice "1996" es **2026**, y "AR Teléfono" es **`AR*`** (se ve en la captura).

### 1. Col O "Observaciones" de PUNTUALES con desplegable (lo hace Guido)

Guido, literal: *"va a figurar aceptado, segunda posición, tercera posición. Cancelado y cambiar de
prestación y aceptado cuando es de, no sé, un reclamo de extracción que viene puntual"*. Lo pone él
después de la llamada; el detalle que hoy escriben en la col O lo va a borrar *"cosa de que quede
solo el detalle de lo que pone"*. En la captura, Sheets le ofrece "Convertir en desplegables" sobre
la misma col O: no parece una columna nueva (confirmar).

*"Lo único que vas a tener que modificar, o que va a tener que hacerla ella, es cuando dice cambiar
prestación, que vaya y cambie la prestación a poda. Y después le genere la orden"*. **No queda claro
quién cambia la prestación** (Ale a mano o el robot): pregunta abierta para Guido.

Nota: la fila 136 (`SEgunda posicion`) que se mencionó en la llamada **sí la tomaba el robot**
(`_normalizar` saca mayúsculas). Las que no se toman son las de typo (`tercer posciion`, 2 filas al
14/12): el desplegable lo resuelve.

### 2. Puntuales aceptados: la orden se crea ya aceptada

Guido: *"Habría que agregarle al flujo de los puntuales, una vez que hace la orden y ya lo carga en
SAP, que lo acepte directamente."* — *"una vez que vos generás en el 36 la orden, ahí ya
directamente lo aceptás. No hace falta pasarlo primero a OPER y después entrar al 32 y ahí volverlo
a poner. Eso lo hace todo junto."*

Pasos en el ARME (IW36): *"en ARC cambiarlo a AR3. Y es lo único que modificás. Después de EJEC lo
pasás a TFIN. Y de TFIN acepta. Volvés para atrás. Bueno, no vas a tener la banderita liberada, así
que lo liberás. Y lo guardás."* O sea: grupo planificador `ARC` → `AR3`, status INIC → EJEC → TFIN →
ACEP, liberar, grabar. Es la misma mecánica de puntuales sin aviso.

**Condición**: *"lo vas a aceptar en los que tengan el mes de liquidación de diciembre"* — *"que
tenga el mes de liquidación diciembre. Y que tenga número de aviso. Y ya se quedaría aceptado. Eso
es en el día."* Jonathan (14/12): cuenta el mes en curso **o el anterior** (mismo criterio que sin
aviso); se aceptan sólo las órdenes **nuevas** (las que ya están en PROG con mes no se tocan); y es
un **flujo propio** ("puntuales aceptados"), no un cambio de `main.py`.

En la llamada Guido aceptó a mano el ARME `408406197` (CHARCAS 4599) como ejemplo: antes estaba en
`ARC`, `AR-MA-14`, `LIB. KKMP PREC`, EJEC, esquema `PM-ORD10`; ACEP es el status nº 80 ("Medición
Aceptada"). Hoy la fila 173 está en `REOK`.

### 3. Bajada diaria de reclamos (Alexis)

Hoy la hace Alexis a mano. **IW66** ("Modificar medidas: Selección avisos"):

| Campo | Valor |
|---|---|
| Fecha de aviso | desde **01.01.2026** (trae `15.09.2026` por default); *"a veces usamos el 2025 porque nos derivan reclamos viejos de corte raíz"*. Hasta: hoy (automático) |
| Sólo medidas sin concluir | tildado (default) |
| Grupo planificación | **`AR*`** |
| Área de empresa | `C14` |
| Layout | **`/MEO_AVI_66`** |

Ejecutar (F8). La lista ("Lista avisos") trae `Aviso · ArE · Orden · Cl. · GP · Fecha de aviso ·
CdMed · Texto código medidas · Descripción · Modificado el · Calle`. Se filtra la columna *Texto
código medidas* por prestación y se ordena por *Fecha de aviso* para ver los últimos: *"mañana yo
hago la bajada y me fijo los reclamos que entraron el día de hoy"*.

Por cada aviso nuevo se copia a la solapa de su prestación: **aviso (col B), dirección (la
*Descripción*, col A), fecha de aviso (col F) y comentario del vecino (col L)**; `Estado SAP` queda
en `INIC` (captura: fila 206, COSTA RICA 4186). La fecha límite (col G) se calcula sola. Los datos
del vecino (nombre, teléfono) no están en SAP y quedan vacíos (*"que ponga solo los comentarios"*).

- **Comentario**: en IW22 del aviso, pestaña *Aviso* → *Circunstancias* → caja
  **"Circunst.txt.explic."** (el robot lo lee en IW23, sin modificar).
- **Corte de raíz**: la fecha que importa es **"Modificado el"**, no la de aviso (les derivan
  reclamos viejos).
- **Problemas de intervención**: entran por **3 códigos** (selección múltiple): PROBLEMAS CON
  INTERVENCION DE ARBOLADO (6.13), ARBOL: ENFERMEDADES (6.02) y RAMAS Y TRONCOS: SOLICITUD DE
  RETIRO DE (6.12). Van a su solapa: dirección, aviso, fecha (col C) y comentario (col F); la
  `estado en sap` queda vacía.
- **Sin duplicados**: *"si se puede controlar para que los reclamos no estén repetidos en el Drive,
  bienvenido"* — Jonathan: sí se puede.
- **Horario**: Alexis pidió 8:00 y 12:00 (los inspectores salen a las 8 y al mediodía se les manda
  lo nuevo); Jonathan: no antes de las 9 (la VPN se cae cada 4-5 h). Quedó **09:00 y 12:15** (a las
  12:00 corre corte de raíz).
- **A qué solapa va cada prestación** (WhatsApp de Alexis al grupo "Consultas SAP IA", 14/12
  10:51, pasado por Jonathan):

  | Texto código medidas | Solapa |
  |---|---|
  | ARBOL: PODA DE RAMAS INTEGRAL Y DESPEJES | `PUNTUALES` |
  | ARBOL: SOLICITUD DE EXTRACCION | `EXTRACCIONES` |
  | ARBOL: CORTE DE RAICES QUE PRODUCEN ROTU | `CORTE DE RAIZ` |
  | PROBLEMAS CON INTERVENCION DE ARBOLADO | `Problemas de intervención de ar` |
  | RAMAS Y TRONCOS: SOLICITUD DE RETIRO DE | `Problemas de intervención de ar` |
  | ARBOL: SOLICITUD DE PLANTACIONES | `PLANTACIONES` |
  | ARBOL: ENFERMEDADES | `Problemas de intervención de ar` |

  `Resoluciones Urbanas - Veredas` y `CORDON: ROTO Y/O FALTANTE` no están en la lista: no se bajan.

Los 9 valores de *Texto código medidas* que ofrece el filtro: PODA DE RAMAS INTEGRAL Y DESPEJES,
SOLICITUD DE EXTRACCION, CORTE DE RAICES QUE PRODUCEN ROTU, PROBLEMAS CON INTERVENCION DE ARBOLADO,
RAMAS Y TRONCOS: SOLICITUD DE RETIRO DE, SOLICITUD DE PLANTACIONES, ENFERMEDADES, `Resoluciones
Urbanas - Veredas` y `CORDON: ROTO Y/O FALTANTE`.

Lo que dice la grilla y no se habló: los GP son `ARS` (puntual recién entrado de SUACI,
"Ssgcom-Poda"), `ARP` (ya tiene orden) y `AR1` (corte de raíz, intervención, lineal); las clases son
`SU`, `OF` (avisos `110xxxxx`) y `RE`; la lista trae avisos abiertos **desde 2025**, así que hace
falta una ventana de fechas además del control de duplicados.

### Preguntas abiertas

1. **Guido**: con `cambiar de prestación y aceptado`, ¿la prestación a 6.06 la cambia Ale a mano y
   el robot espera, o la cambia el robot? Mientras tanto no se carga y va al PDF.
2. ~~**Guido**: texto exacto de los valores del desplegable~~ — **respondido** ese mismo día: Guido
   INSERTÓ la col O `ESTADO` (Aceptado / segunda posicion / tercer posicion / Cambiar prestacion y
   aceptado / Denegado); `Observaciones` pasó a la P. Ver `decisiones.md` (14/12/2026).
3. ~~**Alexis**: el mapeo prestación → solapa~~ — **respondido** por WhatsApp (tabla de arriba).
   Sigue abierto: un 6.06 con grupo AR1 (poda lineal), ¿va igual a PUNTUALES?
4. **Alexis**: ¿se bajan los avisos de clase `OF` y `RE`, o sólo `SU`? ¿Qué es el ` C` al final de
   la descripción de algunos avisos?

---

## Videollamada 5 — 15/12/2026 — Emergencias de poda y aceptación de extracciones

Con Alexis Galimberti (y Guido al principio). Fuente: transcripción de Granola pegada por Jonathan
(`not_79vksgd901mski`, `https://notes.granola.ai/t/fbe1d90b-e3d9-49fd-b431-c1068119dd20-009c2hma`)
+ **36 capturas de pantalla**, revisadas una por una. La transcripción de audio es muy mala ("E31" es
**IW31**, "guión bajo BP" es **`B-VP`**, "M poda" es **`EME PODA`**, "AR-14" es **`AR-MA-14`**,
"reojo/reop" es **`REOK`**, "ARRB3782" es **AR-RV37 = 8,2**): **los valores de abajo salen de las
capturas**, no del audio. Specs: `flujo-emergencias-poda.md` y `flujo-aceptar-extracciones.md`.

### 1. Emergencias de poda (solapa `EMERGENCIAS PODA`)

*"Generalmente lo que es para cargar aparece más a fin de mes"* — *"solamente se va a cargar cuando
tenga el mes de liquidación"* (col V). Mes anterior también: Jonathan — *"si estamos en enero y me
aparecen algunos de diciembre, los cargo"*; Alexis — *"sí, correcto"*.

*"Generalmente siempre se le hace la orden del 31 [IW31]. Puede ser que te toque que haya alguno con
aviso. Es raro, pero puede pasar"* — no mostró cómo (pregunta 1). *"El flujo es igual a cualquiera
de los que creás la orden desde el 31"*.

Orden de la reunión, fila 36 (Vuelta de Obligado 1171 LA2): **ARRE `408407324`, ARME `408407325`**.

| Paso | Captura |
|---|---|
| IW31: clase `ARRE`, ubicación técnica `B-VP` (Vía Pública) | 12:04:53 / 12:05:02 |
| Título `Vuelta de Obligado 1171 LA2 - EME PODA` | 12:05:22 |
| Grupo plan `AR1` · Rs.pto.tr. `C14-0001` · Cl.actv.PM **`EME`** ("Emergencias Desc…") | 12:05:32 |
| Fechas `01.12.2026` – `31.12.2026` (el mes de liquidación) | 12:05:42 |
| Oper: 0010 `AR-P110` (col W "clave modelo"), 0020 `AR-RP02` (col X "Clave modelo RP"), Dur. 1 | 12:06:22 / 12:07:02 |
| Ampliación de la 0010: `ARB-DG`, Especie `Fresno` (col J), Altura Copa `16` (col K); DAP (col L) por el audio | 12:06:52 |
| Emplaz.: `0022`, área `C14`, campo clasif. = mes a liquidar | 12:07:12 |
| IW36 (Crear suborden): clase `ARME`, orden superior y modelo = `408407324` | 12:07:53 |
| ARME: grupo plan **`AR3`** ("Certificación"), **`AR-MA-14`**, `EME`, status INIC → … → **`ACEP`**, liberar, grabar | 12:08:02–12:08:32 |
| Drive: ARRE en col E, ARME en col F, `Estado SAP` (G) = `REOK` | fila 36 escrita a mano |

*"¿Siempre van a tener cargada la especie?"* — *"No, la orden siempre carga."*

### 2. Aceptación de extracciones (solapa `EXTRACCIONES`)

*"Lo que vimos es que directamente a ese flujo [la carga] lo que le podés hacer es agregarle ya el
pasado a REOK"* … *"Lo hago en una parte entonces, más seguro"* — *"Y sí, yo diría que sí, por las
dudas"* — *"Este sería el flujo de aceptación de extracciones"* — *"Exacto"*. **Flujo aparte.**

Condición: el **mes de liquidación** (col AB) — *"en el flujo de extracciones te basás en la
planificación cuando dice el mes; acá lo único que va a estar es el mes de liquidación, ahí aparece
[OPER] y hay que pasarlo a REOK"*.

Relevamiento vs. ejecución: *"estos datos son el relevamiento [cuando se inspecciona]. Después está
la ejecución: esto es lo que efectivamente se hizo. Puede ser que lo que pusiste en la orden del
relevamiento sea diferente a la ejecución: acá en RV37 pusieron 4,8 y al final dio 8,2. Eso
deberíamos modificarlo cuando entrás a la orden."* (ZABALA 1900, captura 12:14:17).

Pasos sobre el ARME `408372036` (ZABALA 1900 EXT), capturas 12:13–12:14:
- **IW32** sobre el ARME. *"En ARC lo vas a cambiar a AR3; el resto lo dejás igual."*
- *"Siempre vas a cargar lo que tengas lleno"*: la clave de la col AH (`AR-RV37`) con la cantidad de
  AG (8,2) y la de AL (`AR-RV35`) con la de AI (7). *"En este caso la clave de la [extracción] es la
  correcta, así que no se modifica."*
- Emplaz.: *"chequear que tenga el campo de clasificación, el mes que se va a liquidar. Si tiene otro
  mes, modificárselo: este es el 9, al 12"* (captura: `09/2026`).
- Status → TFIN → **ACEP** ("Medición Aceptada", nº 80; el ARME estaba en `EJEC`, `LIB. KKMP PREC`).
  Grabar.
- Drive: `Estado SAP` = `REOK`.

**Corte de raíz:** *"exactamente igual, lo que cambia son las posiciones de las columnas"* — Alexis
lo quiere revisar en detalle en otra reunión. **No está hecho.**

### 3. Lo que quedó por definir — RESPONDIDO por Guido el mismo día (WhatsApp, grupo "Consultas SAP IA", 12:52)

| # | Pregunta | Respuesta de Guido | Qué hace el robot |
|---|---|---|---|
| 1 | Emergencias con aviso | *"se hace el aviso desde iw22"* | Frena y va al PDF hasta programar el camino IW22 |
| 2 | Hormigón / cordón sin `Clave modelo` | *"puede tener AR-CC01 o AR-RV36, como el caso de Zabala que tiene AR-CC01"* | AR-RV36 / AR-CC01, la del header |
| 3 | Posición que la ejecución no trae | *"se borra la fila en SAP"* | La borra (menos la de extracción: lleva el ARB-DG) |
| 4 | Ejecución sin vereda | *"si en la ejecución no tiene nada, no tendría que ir nada en la orden"* | Acepta sólo con la extracción y borra la vereda del relevamiento |

Horario (Jonathan, 15/12): emergencias L-V 11:30, aceptación de extracciones L-V 15:45.

Las preguntas tal como se mandaron:

1. **Alexis**: emergencias **con aviso** en la col Chapa (filas 11–12, OCTUBRE; la 11 ya tiene ARRE
   `408313285` sin ARME). ¿Cómo se cargan?
2. **Guido**: en la ejecución, **m² hormigón (AJ) y m cordón (AK) no tienen `Clave modelo` al lado**
   (sólo AG → AH y AI → AL). ¿Llevan `AR-RV36` / `AR-CC01`, como dicen sus headers? (ZABALA 2348
   tiene 2,4 m de cordón.)
3. **Guido**: si la orden tiene una posición que la ejecución **no** trae (ej. el relevamiento cargó
   mosaico y la ejecución no), o la `Clave modelo ext` no es la de la orden: ¿se pone en 0, se borra,
   se reemplaza?
4. **Guido**: "Extracción y vereda" con mes de liquidación pero **sin ninguna cantidad** de vereda en
   la ejecución: ¿se acepta igual?

## Videollamada 6 — 16/12/2026 — Aceptación de corte de raíz y Rubro B arbolado

Con Alexis Galimberti y Guido. Fuente: transcripción de Granola pegada por Jonathan
(`not_ism0tn61b4cpp0`, `https://notes.granola.ai/t/6c94706c-37ab-45fd-889e-daf6f8d523cf`)
+ **35 capturas**, revisadas una por una. Igual que en la 5, el audio está muy mal transcripto: "Rurové",
"Crudo B" y "ruro" son **Rubro B**; "reojo" es **`REOK`**; "ARC por R3" es **`ARC` → `AR3`**; "GEC a TFI"
es **`EJEC` → `TFIN`**; "PLACE" es la solapa **Emplaz.**; "C140001" es **`C14-0001`**; "DR-MA-14" es
**`AR-MA-14`**; "Unique a Plan" es **`INIC` → `PLAN`**; "ARB37/RV35" son **`AR-RV37` / `AR-RV35`**.
**Los valores de abajo salen de las capturas.** Specs: `..\..\corte-raiz\docs\flujo-aceptar.md` y
`flujo-rubro-b.md`. Nombre de cara al cliente del segundo flujo: **"Rubro B arbolado"** (Jonathan,
16/12/2026), para no confundirlo con "Rubro B: Espacios Verdes", que es el proyecto `espacios verdes\`.

### 1. Aceptación de corte de raíz (solapa `CORTE DE RAIZ`)

*"La aceptación de corte de raíz es igual que las extracciones."* Filtro: *"filtrar la columna de mes de
liquidación, el mes en curso"*. En el video hay un solo caso: fila 319, **AV. DEL LIBERTADOR 5296
EXACTA**, ARRE `408388026`, ARME `408388027`, `Estado SAP` (G) `OPER`, `Estado` (AB) `Realizado`,
`Mes de Liquidación` (AC) `diciembre` (capturas 09:38:07 / 09:38:47).

Bloque de ejecución (`EJECUCION COMUNA 14`, captura 09:39:17): `FECHA DE EJECUCIÓN DE CORTE DE RAIZ…` (AE) ·
`Imagen resuelto` (AF) · `Tipo de corte` (AG) `Superficial` · `Clave modelo` (AH, fórmula sobre AG)
`AR-CR05` · `Plantera` (AI) `7,2` · `Clave modelo` (AJ) `AR-RV37` · `m² Mosaico (AR-RV35)` (AK) `9` ·
`m² HA (AR-RV36)` (AL) vacío · `M cordon (AR-CC01)` (AM) vacío · `Clave modelo` (AN) vacío. Después viene
`MANTELECTRIC` (AO). En el relevamiento (S–W) había `m² Mosaico (AR-RV35)` = 2 y `m cordon (AR-CC01)` = 2.
*"De la H a la M en el Excel son las claves"*: es el bloque AH–AM.

Pasos sobre el **ARME** `408388027` (no sobre la ARRE), capturas 09:38:27–09:39:57:
- **IW32**. Cabecera: grupo plan `AR3` ("Certificación"), `AR-MA-14`, `MT1`, `EJEC`, `LIB. KKMP PREC`.
  *"Vas a modificar el ARC por AR3"*: en este caso ya lo tenía.
- Oper antes: 0010 `AR-RV35` 2 · 0020 `AR-CC01` 2 · 0030 `AR-CR05` 1 (la del corte) — captura 09:38:57.
- *"Revisar lo que verdaderamente se hizo en la ejecución"*:
  - **`AR-RV37` 7,2**: *"la clave de AR-RV37 no está"* → **se agrega** (0040, captura 09:39:27);
  - **`AR-RV35` 2 → 9** (captura 09:39:47);
  - **`AR-CC01`: se borra**. *"Lo que hay que sacarle es la clave de cordón, porque cuando lo fueron a
    hacer no había cordón. Eso hay que borrarlo. **Si queda con el espacio en el medio, no pasa nada.**"*
    **Cómo la borra: vacía el campo `Clv.mod` de la 0020.** No usa ningún botón de borrar. En la captura
    09:39:57 la 0020 queda sin clave, sin texto y sin duración. **Es la primera evidencia de cómo se borra
    una operación**: en aceptar extracciones el borrado sigue sin calibrar (`BTN_BORRAR_OPERACION = None`).
  - `AR-CR05` (la del corte) no se toca.
- Emplaz.: *"chequeamos que tenga en el campo de clasificación el mes que se va a liquidar"*.
- Status `EJEC` → `TFIN` → **`ACEP`**. Grabar.
- *"Siempre puede tener alguna de estas claves. La RV35 en este caso no la tiene, pero puede llegar a
  tenerla"* — *"hay que cargarla y agregarle la cantidad que tenga en la columna"*.
- **No se dijo** qué se escribe en el Drive. Extracciones pone `Estado SAP` = `REOK` (pregunta 4).

### 2. Rubro B arbolado (solapa `RUBRO B`)

*"Rubro B es igual a emergencia de poda. Lo único diferente es que acá sí tenés número de aviso. Podés
tener número de aviso y órdenes: crearla directamente desde el 31 o salir con un número de aviso, como
acá en la hoja."* — *"En caso de que no tenga número de aviso, se crea la orden desde el 31. Y los pasos
son iguales."*

Headers en **fila 1** (capturas 09:41:17, 09:44:47): A **sin título** (dirección) · `Aviso` (B) ·
`Comentario` (C) · `ARRE` (D) · `ARME` (E) · `Estado SAP` (F) · `Inspector` (G) · `FECHA` (H) · `Especie` (I) ·
`DAP` (J) · `ALTURA` (K) · `INTERVENCION` (L) · `CANT` (M) · `CLAVE MODELO` (N) · O sin título · `m lineal` (P) ·
`Observaciones` (Q) · `IMAGEN ANTES` (R) · `liquidacion` (S, filtrada por `Diciembre`) · `IMAGEN DSP` (T) ·
`Resolucion` (U) · `Informe` (V) · `FOTO REALIZADO MANT` (W) · `FECHA` (X) · `ESTADO` (Y).

Caso del video: fila 96, **CERVIÑO AV. 4747**, aviso `S01338295/26`, `Retiro sin remoción de cepa`,
`CANT` 1, `CLAVE MODELO` `AR-RS02`, liquidación `Diciembre`. La fila 97 (**ELIZALDE, RUFINO DE 2820**,
`S01338278/26`, ídem `AR-RS02` × 1) **quedó sin cargar**.

| Paso | Captura |
|---|---|
| **IW22** sobre el aviso de la col B (clase `SU`, "Incidente vía SUACI", `MEAB` + `INIC`, grupo `AR1`) | 09:41:47 |
| Título: *"al título le vas a agregar Rubro B"* → `CERVIÑO AV. 4747 - RUBRO B` | 09:41:57 |
| Status aviso `INIC` → `PLAN` → `VERI` (esquema `PM-AVI04`) | 09:41:57 |
| Al grabar: `El campo Riesgo de la solapa Criticidad es obligatorio` | 09:42:17 |
| Prestación: `6.11` `ARBOL: SOLICITUD DE EXTR…` (`MDAB`) | 09:42:37 |
| Criticidad → Riesgo = **`Riesgo Bajo`**. Grabar → `Aviso S01338295/26 grabado` | 09:43:27–09:43:57 |
| Crear orden: popup `Abrir orden`, clase `ARRE`, centro `GCBA`, puesto `C14-0001` | 09:44:07 |
| ARRE: grupo `AR1` (Inspección), `C14-0001`, Cl.actv.PM **`MT1`**, fechas `01.12.2026`–`31.12.2026` | 09:44:17 / 09:44:27 |
| Oper: **una sola**, 0010 `AR-RS02` (col N), dur. `1` (col M). Popup "Tomar texto estándar" → la operación queda con el texto estándar `Árbol > 5 cm y hasta 10 cm de DAP` (se reemplazó) | 09:45:07 / 09:45:17 |
| Status ARRE `INIC` → `VERI` → `PROG` (esquema `PM-ORD05`) | 09:45:27 |
| Emplaz.: `0022` Palermo, área `C14`, campo clasif. `12/2026` | 09:45:37 |
| Grabar → ARRE **`408407815`** | — |
| **IW36**: clase `ARME`, orden superior `408407815` | 09:45:57 |
| ARME: título copiado, `AR3` (Certificación), `AR-MA-14`, `MT1`, fechas del mes, status `INIC` → `EJEC` → `TFIN` → **`ACEP`**, liberar, grabar → **`408407816`** | 09:46:07–09:46:37 |
| Drive: ARRE en D, ARME en E, `Estado SAP` (F) = **`REOK`** | 09:47:07 / 09:47:17 |

Criticidad: *"Si en la prestación tiene solicitud de extracción, lo que hay que hacer es ir a la solapa
de criticidad y en riesgo poner riesgo bajo. **Es la única prestación con la que vas a tener que poner
la criticidad.** Con el resto, que viene arrastrado del aviso, no te va a pedir nada."* — *"Como es un
retiro de cepa, siempre por defecto que sea la más baja, porque no es de riesgo."* Primero dudaron de
cambiar la prestación a plantaciones ("es la que más días tiene"), pero la dejaron en extracción: *"está
bien que sea extracción porque es un retiro de cepa"*. **La prestación no se cambia** (la captura
09:42:37 la muestra en 6.11 después de esa charla). El aviso puede entrar *"con cualquiera"* (puntuales,
problema de intervención…).

*"Siempre va a quedar una clave sola nada más, que es la de la columna N"*: la `m lineal` (P) no se usa.
**No se cargó Ampliación** (especie, DAP y altura): ver pregunta 1.

### 3. Otros temas de la llamada

- **Puntuales que no pasaban a REOK** (Guido): los cargó a mano *"para que no se pase el SLA"*. Algunos
  entran con grupo `ARS` (*"creo que eran 15, había 5 que tenían ARS"*). Él preguntó si para pasarlo a
  REOK alcanza con el mes de liquidación o si tiene que tener orden. Guido va a pasar casos concretos de
  la carga de hoy. Respuesta (del código, sin cambios): **no hace falta orden**. Si todas las filas del
  reclamo tienen el mismo mes en la col T (en curso o anterior), `main_puntuales_aceptados.py` crea ARRE
  + ARME aceptado. Si una fila hermana sin orden no está lista, espera y va al PDF. `ARS` no influye: el
  grupo se fuerza a `ARP`.
- **Plantaciones**: Guido no recordaba el criterio para generar la orden (*"si estaba en INIC o
  planificado"*). En la solapa hay casos en `Planificado` que no cambiaron de estado (captura 09:48:17,
  VUELTA DE OBLIGADO 1152). Propone diferenciar reposición / plantación / nueva plantación. Criterio
  actual de agrandar plantera: **`Fecha de liberación de orden` (L) = hoy** y col F ∈ {INIC, PROG, vacío}
  (`flujo-plantaciones.md`). *"Hay que revisarlo entero"*: va con el flujo de **R1**, que tiene video
  aparte.

### 4. Preguntas abiertas (para Guido / Alexis)

1. **Rubro B:** ¿lleva Ampliación `ARB-DG` con especie, DAP y altura, como extracciones? En el video no se
   hizo.
2. **Rubro B:** ¿se carga cualquier mes de liquidación (como emergencias) o sólo el en curso?
3. **Rubro B sin aviso** (IW31): ¿qué título lleva? La col A no tiene header: ¿le pueden poner
   `Dirección`? Sin header el robot no la puede leer.
4. **Rubro B:** en la solapa hay reclamos con varias filas y **una sola orden** (OLLEROS 2270, filas
   44–47; DORREGO 3723, filas 26–27). Si llegan dos filas con el mismo reclamo, ¿van como varias
   posiciones de una orden o como órdenes separadas? Hasta saberlo, ninguna se carga y van al PDF.
5. **Corte de raíz:** si el tipo de corte ejecutado no es la clave de la orden (ej. `AR-CR05`
   superficial vs. otra), ¿se cambia o va al PDF? Hoy va al PDF.

Respondido por los datos (lectura del Sheet, 16/12/2026): al aceptar corte de raíz, `Estado SAP` =
**`REOK`** (así dejó Alexis la fila 319). La `Clave modelo` de AN acompaña al **mosaico**: la única AN
cargada dice `AR-RV35`, igual que en extracciones.

## Videollamada 7 — 22/12/2026 — Plantaciones unificadas y carga de órdenes de poda lineal

Con Alexis Galimberti. Fuente: Granola `not_7xuq46wya25lva`
(`https://notes.granola.ai/t/f28f4c19-aa23-4823-abba-a475fed8929f-009c2hma`) + **68 capturas**. Nota
de Jonathan en Granola: *"este flujo se llama carga de órdenes de poda lineal, y el flujo que ya
estaba hecho antes se llama aceptación de órdenes de poda lineal"*. Specs:
`flujo-carga-poda-lineal.md` y `flujo-poda-lineal.md`.

Glosario de lo mal transcripto: "Bering 16" / "B16" / "B26" = **`V26`**; "B27" = **`V27`**; "P27" =
`P27`; "Rehob" / "ROK" = **`REOK`**; "open" / "pro" / "operar" (col G) = **`OPER`**; "ARN" = ARRE;
"TRM" / "arma" = ARME; "GEC" = `EJEC`; "Tefin" = `TFIN`; "CEPT" = `ACEP`; "RC por R3" = `ARC` →
`AR3`; "ER guión medio más y un medio catorce" = `AR-MA-14`; "Emplaz" / "en plus" = pestaña Emplaz.;
"12 al 26" / "12 del 2016" = `12/2026`; "B guión bajo guión medio, pero PP" = `B-VP`; "E36" = IW36.

### 1. Plantaciones: un solo flujo (NO se programa todavía)

Alexis: hay 80 y pico de reclamos de plantación desde ~10/10 sin tocar, y la col O (denegado /
planificado / realizado) quedó desprolija — *"si yo tengo reposición lo pongo en otra columna,
escrito"*. Propone **una sola columna** con: **nueva plantación**, **nueva reposición** (sólo la
orden con la especie, como hoy), **reparación plantera** (*"tanto cerrar como agrandar plantera o
acondicionar plantera son metros cuadrados de vereda"*) y **cancelado**. Jonathan: *"hoy son dos
flujos diferentes; si queremos unificarlo todo en uno, no hay problema"*. Acordado: **Alexis
organiza el Drive** y después recorremos el "flujo maestro" paso a paso; reemplaza a Agrandar
plantera, Plantaciones y Reposiciones ejecutadas.

### 2. Carga de órdenes de poda lineal (flujo NUEVO)

*"Tenemos primero el relevamiento, que es previo a que la empresa vaya a hacer las podas; ellos
tienen que ir con un número de orden … Lo que nos falta es que genere la orden sin que lo pase a
REOK"*. *"Que le genere la orden y me lo deje en OPER, cosa de que la empresa ya tenga las órdenes"*.
Agrupado: *"yo les dejo un espacio entre cuadra y cuadra … al 2100 ya pasa a otro renglón, queda un
renglón blanco"* — *"la agrupación eso se lo organizás vos"* — *"sí, correcto"*.

Orden de la reunión (grabada de verdad): **Bullrich 20, ARRE `408411226`, ARME `408411228`**, filas
882–888.

| Paso | Captura |
|---|---|
| IW31: `ARRE`, `B-VP` | 10:43:35 / 11:01:01 |
| Título = primera dirección + ` - PODA LINEAL` (`bullrich 20 - PODA LINEAL`) | 11:01:31 |
| Grupo plan `AR1`; responsable el de cada uno (Alexis usa `CUADC14`; *"es el mismo"*) | 10:44:25 / 11:01:31 |
| Cl.actv.PM **`V26`** (desplegable: MT1, PPU, V26, EME, P26) | 10:44:25 / 10:44:35 |
| Fechas: primer y último día del mes (`01.12.2026`–`31.12.2026`) | 10:45:45 |
| Oper: todas las AE y después las AF, duración 1; destinatario = altura (col C) | 11:02:16 / 11:02:37 |
| Emplaz.: `0022` / `C14` / `12/2026` | 11:02:57 |
| Status VERI → **PROG**, grabar → `408411226` | 10:47:25 / 11:03:07 |
| IW36: `ARME`, orden superior = la ARRE | 11:03:27 |
| ARME: **`ARC`** ("Contratistas DGARB"), **`AR-MA-14`**, `V26`, INIC → **`EJEC`** sólo, liberar, grabar → `408411228` | 11:03:37–11:04:27 |
| Drive: E = ARRE (en la 1ª fila), F = ARME en **todas**, G = **`OPER`** | 11:04:37–11:05:07 |

Disparador: *"¿cuál es la condición que le podemos poner? … pongamos por el estado S…"* — **quedó
ilegible**. Pregunta 1.

Cl.actv.PM: *"V26 porque es verde. En enero, febrero, marzo, abril va a ser V27, va a cambiar. Y si
hacemos en invierno … P27"* — Jonathan: *"después habría que ver en qué momento cambia"*. Pregunta 2.

### 3. Aceptación de órdenes de poda lineal sobre una orden que ya existe

*"Este flujo que te expliqué es cuando tiene mes de liquidación y cuando hay que aceptar la poda"*.
Sin orden: la del 11/12 (crear y aceptar directo). **Con orden** (de la carga, en `OPER`) — *"todos
estos hay que aceptarlos, nada más que en este caso ya la orden la tiene generada"*:

| Paso | Captura |
|---|---|
| **IW32** sobre el ARME; grupo plan `ARC` → **`AR3`** | 10:48:05 / 10:48:25 / 10:49:55 |
| Oper: *"tiene las claves cargadas, pero no están bien … cargarlas de nuevo. Una cosa es el relevamiento y otra la ejecución"*: claves de la AE + las de la AF; **lo que sobra se borra** | 10:52:22–10:52:52 (ZABALA 2300, ARME `408388048`) |
| Destinatario = alturas de la col C, *"eso siempre"* | 10:53:13 |
| Emplaz.: campo clasif. = **el mes que se liquida** | 10:47:15 |
| Status EJEC → TFIN → **ACEP**; *"liberás si no está liberada"*; grabar | 10:49:45 / 10:53:43 |
| Drive: G = **`REOK`** | 10:50:35 / 10:52:02 |

### 4. Preguntas abiertas

1. **Disparador de la carga**: ¿qué marca pone Alexis para que se cree la orden de una cuadra? (¿`INIC`
   en la col G?) Hasta la respuesta la carga no tiene horario.
2. ¿Desde qué mes de 2027 pasa de `V27` a `P27`, y cuándo vuelve a `V`?
3. Aceptando una orden que ya existe: ¿la ampliación `ARB-DG` de las podas se vuelve a cargar?
4. Fila de la cuadra sin chapa (el ejemplo Bullrich: sólo la 882 tiene `20`): ¿destinatario = la de
   la primera fila, o se completa?

### 5. Respuestas de Alexis (WhatsApp, 23/12/2026)

1. Disparador: ¿`INIC`? — *"INIC SI"*.
2. V27 → P27: *"AVISAMOS PORQUE DEPENDE DE LA EPOCA NO TENGO FECHAS EXACTAS"*.
3. ¿Volver a cargar la ampliación `ARB-DG`? — *"TE REFERIS A ESPECIE? Y DATOS DEL ARBOL? NO ESO NO HAY QUE
   CARGARLO EN PODA LINEAL"*.
4. Bullrich 20, filas sin chapa — *"EN LA ORDEN VA SIEMPRE LA MISMA ALTURA EN EL DRIVE LO COMPLETO YO"*.
5. Zabala 2300, `408388048` — *"SI HAY QUE PASARLA A REOK Y VERIFICAR QUE COINCIDAN TODAS LAS CLAVES MODELOS
   VOLCADAS CON EL MES"*.
6. Cnel. Díaz 2690, `408386249` — *"SON TODAS DE ESA CUADRA, PODA LINEAL ES POR CUADRA POR LO QUE TODAS LAS
   POSICIONES QUE TENGAN POR EJ EN CNEL DIAZ 2600 VAN CON LA MISMA ORDEN SEA 2602 O 2698 TENGA O NO TENGA LA
   ORDEN EN EL RENGLON"*.
