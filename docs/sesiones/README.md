# Bitácora de sesiones

Un archivo por sesión de trabajo, en orden cronológico. Cada uno documenta **qué se hizo, qué se
descubrió y en qué estado quedó SAP y el código**.

Convención: `sesion-NN_AAAA-MM-DD.md`

> **No hace falta leer esto al empezar una sesión.** El estado vivo está en `../estado.md` y las
> reglas en el `CLAUDE.md`. Este índice sirve para **ir a buscar** una sesión puntual cuando hace
> falta saber *por qué* algo se hizo de determinada manera. Buscar por palabra clave antes de abrir
> archivos.

Las sesiones **1 a 33** (mayo–junio 2026) están en [`archivo/`](archivo/). Las de julio en adelante
quedan en esta carpeta.

## Índice

### Diciembre 2026
- [Sesión 72 — 29/12](sesion-72_2026-12-29.md) — **puntuales aceptados toma también el mes de liquidación siguiente** (Alexis); 10 órdenes de enero aceptadas; en diciembre `Enero` es 01/2027
- [Sesión 71 — 28/12](sesion-71_2026-12-28.md) — auditor de planillas, reglas del cliente en `docs\requisitos` y recuperación por duración real
- [Sesión 70 — 23/12](sesion-70_2026-12-23.md) — poda lineal, respuestas de Alexis: disparador `INIC`, una sola orden por cuadra tenga o no el nº en el renglón, comparar claves de las ya aceptadas, sin ampliación. Las dos ramas nuevas esperan el OK para la primera orden real.
- [Sesión 69 — 22/12](sesion-69_2026-12-22.md) — poda lineal en dos flujos: **Carga de órdenes · Poda lineal** (nuevo: ARRE + ARME en EJEC liberado, OPER; sin disparador todavía) y **Aceptación · Poda lineal** (ahora también acepta en IW32 el ARME que ya existe; sólo lee hasta el OK). Cl.actv.PM V27 ene–abr 2027. Plantaciones unificadas: sólo documentado, espera el Drive de Alexis. SAP sin tocar.
- [Sesión 68 — 16/12](sesion-68_2026-12-16.md) — flujo nuevo **Rubro B arbolado** (solapa RUBRO B): orden desde el aviso (título ' - RUBRO B', VERI, Riesgo Bajo si es 6.11) + ARME aceptado, MT1. Primera carga real: ELIZALDE 2820, ARRE 408408020 / ARME 408408021. Sin horario todavía.
- [Sesión 67 — 13/12](sesion-67_2026-12-13.md) — flujo nuevo **poda lineal** (solapa PODA): una orden por calle + cuadra, AE + AF con scroll, Destinatario = chapa, ARB-DG, ARME aceptado. Calibrado en IW31 sin grabar con el ejemplo del video (40/40). Programado L-V 15:30; la primera orden sale avisada por Telegram para que Guido la revise. Mensual: 10 flujos automatizados
- [Sesión 66 — 01/12](sesion-66_2026-12-01.md) — dashboard online de cargas (Vercel, datos cifrados con contraseña, sin técnicos): carpeta `..\dashboard\`, último paso del reporte de las 17:30 con log propio. Cargas = mensual 45/45; casos sin cargar fusionados 438 → 200. Online en cargas-sap-comuna14.vercel.app

### Noviembre 2026
- [Sesión 65 — 26/11](sesion-65_2026-11-26.md) — la 2ª posición de OLLEROS 2325 salió con las claves de la 1ª: no era un pisado, era el autocompletado de junio (PP01 + V por condición) sobre U/V vacías. Guido: sólo se completa la U de la 1ª; lo demás espera y va al PDF. 38 posiciones viejas a corregir si la ARME no está aceptada
- [Sesión 64 — 25/11](sesion-64_2026-11-25.md) — alerta técnica de puntuales (CABRERA, JOSE A. 5650, `S01257274/26`, dos corridas seguidas): la col R traía `?` y SAP no deja salir de la Ampliación. Sin orden creada. Altura no numérica ahora se saltea antes de SAP y va al PDF de Guido

### Septiembre 2026
- [Sesión 63 — 13/10](sesion-63_2026-10-13.md) — alerta 🔴 del backup del Sheet por 429 de Google (87 veces desde junio): los reintentos sumaban 15 s contra una cuota por minuto; ahora suman 65 s
- [Sesión 62 — 22/09](sesion-62_2026-09-22.md) — el lunes no laborable lanzó 5 corridas juntas el martes 08:11 y tiró el SAP GUI; con SAP lento, 6 cancelaciones sí aplicadas se reportaron como fallidas y al PDF de Guido. Control de corridas atrasadas + token técnico nuevo
- [Sesión 61 — 15/09](sesion-61_2026-09-15.md) — alertas: supervisor y watcher muertos desde el 14/09 sin que nadie se enterara; el watchdog ahora los vigila y los relanza
- [Sesión 60 — 08/09](sesion-60_2026-09-08.md) — extracciones: la guarda del popup que NO aparece + los mensajes anónimos que inflaban el conteo
- [Sesión 59 — 04/09 (tarde)](sesion-59_2026-09-04.md) — la alerta técnica de extracciones era el **mismo incidente del 01/09 de corte de raíz**, con el arreglo sin portar: la fila 98 (`HUMBOLDT 1420`, aviso `S01312752/13`) moría con un `control could not be found by id` que tapaba el popup real. Se portó la guarda (`_texto_popup` / `_detalle_popup` / `_cerrar_popup`) **y `ultimo_error()`**, que faltaba entero — `main_extracciones.py` escribía `"Creación ARRE falló"` fijo. En IW23: el aviso **no tiene orden**, está en `MEAB` (*existe(n) med.pendiente(s)*), es de **2013** y su dirección es `HUMBOLDT 1439`, no la de la fila
- [Sesión 58 — 04/09](sesion-58_2026-09-04.md) — la alerta técnica de corte de raíz era el caso del 01/09 repitiendo por cuarto día (fila 295, `S00702747/26`): el detalle del popup ya estaba en el log desde el 02/09, así que **el rechazo por status pasó al PDF de Guido**. El token `no deja crear la orden` se quedó en `PATRONES_TECNICOS` —lo comparte el `except`, que sí es nuestro— y la separación vive en `rechazo_por_status()`. Editar `incidencias.py` no alcanza: hay que **reiniciar `watcher.py`**
- [Sesión 57 — 03/09](sesion-57_2026-09-03.md) — las dos alertas técnicas de puntuales: el **ARME fantasma** (la sbar sin limpiar devolvió el nº de la orden madre y la corrida cerró 3/3 OK con la fila 274 en `C=D`) y una **posición grabada que no se pudo verificar**, que la corrida de las 17:00 habría agregado por segunda vez. La guarda de IW36 ya existía en los otros tres flujos y faltaba en `sap_client.py`
- [Sesión 56 — 01/09](sesion-56_2026-09-01.md) — el **segundo lote de reposiciones** (14 filas) cargado a mano 14/14 en la ventana entre corte de raíz y puntuales; los **dos avisos de una celda NO se vinculan** en este flujo (nace en IW31, no en IW22) y hay 58 reposiciones `REOK` con aviso que lo prueban; el keep-alive ya no hace falta pausarlo

### Agosto 2026
- [Sesión 55 — 27/08](sesion-55_2026-08-27.md) — tres incidentes en uno: la **especie con nombre científico** no entra en `USR00` (20 chars) y 9 órdenes quedaron sin especie ni altura con la corrida informando 12/12 OK; el **keep-alive pingeó en el hueco `S000` entre pasos** del `.bat` y trabó SAP; y una **corrida colgada dejó el semáforo en rojo 25 min** porque sólo se miraba que el proceso existiera
- [Sesión 54 — 25/08](sesion-54_2026-08-25.md) — puntuales: la fila de 2ª/3ª posición viene con la col E vacía y el criterio bueno es el **fondo blanco**; 4 posiciones cargadas, filtro en dos pasadas, el descarte deja de ser mudo y `_completar_ordenes.py` pasa a correr solo (paso 4 del `.bat`)
- [Sesión 53 — 25/08](sesion-53_2026-08-25.md) — pausa de un día de las 9 tareas de SAP + corrida manual de los 7 flujos (13 órdenes/ARMEs, 0 fallos técnicos); aceptar plantaciones recuperó los 7 casos del 24/08 y quedó destrabado; el WARNING del recorte de título llegaba al PDF de Guido — token nuevo en `LISTA_BLANCA`
- [Sesión 52 — 21/08](sesion-52_2026-08-21.md) — corridas de la tarde adelantadas a mano; aceptar plantaciones cargó 20/30 filas y quedó trabado en IW31 (613/619) — sin confirmar si es regresión de la 51
- [Sesión 51 — 21/08](sesion-51_2026-08-21.md) — dos avisos en una celda no son un error: se vinculan en la pestaña Objetos (los 4 flujos que crean orden)
- [Sesión 50 — 18/08](sesion-50_2026-08-18.md) — las dos alertas de puntuales eran un solo caso: guarda anti-duplicado de orden en el Drive y en SAP
- [Sesión 49 — 18/08](sesion-49_2026-08-18.md) — el informe decía que un caso falló sin decir cuál: el ident se toma del encabezado del caso
- [Sesión 48 — 18/08](sesion-48_2026-08-18.md) — el informe semanal no salió el feriado: watchdog ciego a los reportes + WakeToRun y catch-up
- [Sesión 47 — 12/08](sesion-47_2026-08-12.md) — **falso positivo del watchdog estrenado ayer**: avisó que la corrida de corte de raíz de las 9:30 no se había ejecutado, y sí se había ejecutado (ARRE `408361384`). El `%TIME%` de `cmd` paddea las horas menores a 10 con un **espacio**, no con un cero, y el regex pedía `\d{2}`: **28 de las 74 corridas** de corte de raíz eran invisibles, y el bloque de la de las 9:30 quedaba pegado al de la corrida anterior. El test no lo agarraba porque armaba los logs con `strftime`, que **siempre** emite dos dígitos
- [Sesión 46 — 11/08](sesion-46_2026-08-11.md) — **"cuando se cae SAP o la VPN, ¿me llega alerta?"**: sólo si la caída coincidía con una corrida. El keep-alive era el único testigo y escribía en `keepalive.log`, que **el watcher no lee** — el 14/07 SAP estuvo caído **~7 h en silencio**. Además los tres `_preflight.py` daban **OK sobre sesiones muertas** (chequeos todos locales, sin round-trip). Se sumó el **canal C**: `_alertas\supervisor_entorno.py` detecta y **relanza VPN y SAP**, con un semáforo de 3 guardas que le prohíbe tocar SAP si hay una corrida en curso, y `watchdog_corridas.py` avisa por Telegram si una corrida no ocurrió. FortiClient tenía los checkboxes de auto-reconexión **ocultos por registro**
- [Sesión 45 — 10/08](sesion-45_2026-08-10.md) — Guido preguntó **de dónde salían las 536 incidencias** del mensual y **por qué había tantas con error**: el reporte contaba **un error por intento y no por caso** (los 94 de julio eran 13 casos; Gurruchaga 1801 LD1 solo aportaba 18), tenía **dos totales de errores distintos** entre la portada y la página 2, identificaba los casos de Rubro B por `espacio` en vez de por `n_presupuesto`, y no mostraba ninguna cuenta. Julio pasó de 77% a **98%** de tasa de éxito
- [Sesión 44 — 10/08](sesion-44_2026-08-10.md) — **flujo nuevo REPOSICIONES, escrito y corrido el mismo día: 177/177**. `Observaciones` y `Clave Modelo` están **repetidos** en la solapa y se desambiguan por posición relativa, no por número de columna; **se cayó SAP en mitad del lote** y `reposiciones_ordenes.json` evitó que se duplicara la ARRE `408360767`, que había quedado sin ARME; se agregó un cortacircuitos de 3 fallas seguidas
- [Sesión 43 — 10/08](sesion-43_2026-08-10.md) — dos renglones que no tenían que llegarle a Guido (el **503 del backup** y los **"especie truncada"**, que salen cuando la orden se cargó bien) + **el nº de fila no identifica un caso**: dirección/aviso/ppto en los 5 flujos, `clave_caso()` para que la cascada no re-alerte, y un **texto falso** que se le mandaba a Guido ("El campo Aviso dice 'S00782828'…")
- [Sesión 42 — 08/08](sesion-42_2026-08-08.md) — **orden duplicada en EEVV** (`4709802`, confirmada por IW33): memoria propia de qué PDF ya generó qué orden + fusión de clusters por `file_id`; y el **OCR de Rubro B cargaba el precio como cantidad** (11148: 15.679 en vez de 7)
- [Sesión 41 — 06/08](sesion-41_2026-08-06.md) — falso positivo de Telegram: **toda falla de Agrandar plantera se reportaba como Plantaciones** (ancla laxa en `HEADERS`) + flujo propio para el backup del Sheet
- [Sesión 40 — 03/08](sesion-40_2026-08-03.md) — recuperación de las corridas perdidas (máquina apagada) + **alertas por Telegram** para los 3 proyectos + incidente con `--help` en Rubro B

### Julio 2026
- [Sesión 39 — 30/07](sesion-39_2026-07-30.md) — **guarda anti-duplicado en EEVV** (file_id del PDF) + **guarda Q29 en extracciones** (avisos ya cerrados en SAP)
- [Sesión 38 — 27/07](sesion-38_2026-07-27.md) — aceptar plantaciones: **Caso D** (aceptar ARMEs ya creados) + fix del campo clasif. obligatorio
- *Sesión 37 — 24/07* — **multi-aviso en la col C** de aceptar plantaciones (sin archivo propio; documentada en [`../flujo-aceptar-plantaciones.md`](../flujo-aceptar-plantaciones.md))
- [Sesión 36 — 17/07](sesion-36_2026-07-17.md) — plantaciones: **fallo 24/24 por corrimiento de columnas** → resolución por header
- [Sesión 35 — 17/07](sesion-35_2026-07-17.md) — **cancelación de extracciones** (`_cancelar_denegados_extracciones.py`)
- [Sesión 34 — 07/07](sesion-34_2026-07-07.md) — revisión completa + **smart-chip que rompía la col L de EEVV**

### Junio 2026 — [`archivo/`](archivo/)
- [Sesión 33 — 30/06](archivo/sesion-33_2026-06-30.md) — revisión completa + corrida manual de todos los flujos
- [Sesión 32 — 29/06](archivo/sesion-32_2026-06-29.md) — revisión completa + corrida manual de puntuales
- [Sesión 31b — 29/06](archivo/sesion-31_2026-06-29.md) — corrida manual de puntuales (la de las 13:00 no corrió)
- [Sesión 31a — 26/06](archivo/sesion-31_2026-06-26.md) — pedido de Guido por WhatsApp
- [Sesión 30 — 25/06](archivo/sesion-30_2026-06-25.md) — revisión completa + **reporte mensual automático**
- [Sesión 29 — 25/06](archivo/sesion-29_2026-06-25.md) — fila 516: **aviso mal clasificado** → `_cambiar_prestacion.py`
- [Sesión 28 — 25/06](archivo/sesion-28_2026-06-25.md) — el "0 pendientes" de EEVV → filtro ampliado a `realizado`
- [Sesión 27 — 25/06](archivo/sesion-27_2026-06-25.md) — cargar las 17 filas de aceptar plantaciones salteadas en la sesión 25
- [Sesión 26 — 24/06](archivo/sesion-26_2026-06-24.md) — **reporte diario consolidado** + nomenclatura de cara al cliente + verificación de estructura con 0 pendientes
- [Sesión 25 — 24/06](archivo/sesion-25_2026-06-24.md) — **flujo ACEPTAR PLANTACIONES** completo, 3 casos calibrados en vivo
- [Sesión 24 — 23/06](archivo/sesion-24_2026-06-23.md) — revisión completa + corrida manual de puntuales
- [Sesión 23 — 19/06](archivo/sesion-23_2026-06-19.md) — revisión completa + corrida manual de puntuales
- [Sesión 22 — 16/06](archivo/sesion-22_2026-06-16.md) — verificación de la automática + **reset SAP robusto**
- [Sesión 21 — 11/06](archivo/sesion-21_2026-06-11.md) — **EEVV: agrupación por nº de presupuesto**
- [Sesión 20 — 11/06](archivo/sesion-20_2026-06-11.md) — **falso positivo en la cancelación de denegados** → verificación post-grabado
- [Sesión 19 — 11/06](archivo/sesion-19_2026-06-11.md) — corrida masiva de extracciones de junio (8/10)
- [Sesión 18 — 10/06](archivo/sesion-18_2026-06-10.md) — incidente de las 13:00 → **escritura al Drive defensiva** + backup del Sheet
- [Sesión 17 — 10–11/06](archivo/sesion-17_2026-06-10.md) — **flujo EXTRACCIONES** + calibración de Criticidad
- [Sesión 16 — 09/06](archivo/sesion-16_2026-06-09.md) — infra: scheduler, **keep-alive de SAP**, cronograma en el Sheet
- [Sesión 15 — 08/06](archivo/sesion-15_2026-06-08.md) — **flujo EEVV** end-to-end
- [Sesión 14 — 05/06](archivo/sesion-14_2026-06-05.md) — **flujo PLANTACIONES** end-to-end (sub-casos A/B/C)
- [Sesión 13 — 05/06](archivo/sesion-13_2026-06-05.md) — avisos que llegan de SUACI con `Grupo planif. = ARS` → parche a `ARP`
- [Sesión 12 — 04/06](archivo/sesion-12_2026-06-04.md) — bug: `procesar_iw36` devolvía el nº de la madre → **falso positivo de ARME**
- [Sesión 11 — 03/06](archivo/sesion-11_2026-06-03.md) — **regla U/V por defecto** + reset a menú principal entre avisos
- [Sesión 10 — 02/06](archivo/sesion-10_2026-06-02.md) — corrida diaria programada + incidente de las 13:00
- [Sesión 9 — 01/06](archivo/sesion-09_2026-06-01.md) — **flujo de cancelación de avisos denegados** (33/33 en producción)

### Mayo 2026 — [`archivo/`](archivo/)
- [Sesión 8 — 30/05](archivo/sesion-08_2026-05-30.md) — corrida masiva de 118 avisos + fix del filtro sin tildes + reparación de 35 órdenes incompletas
- [Sesión 7 — 29/05](archivo/sesion-07_2026-05-29.md) — primeras corridas masivas (2 lotes de 10) + reporte PDF por día + skip list
- [Sesión 6 — 29/05](archivo/sesion-06_2026-05-29.md) — respuestas de Guido + liberación del ARME → flujo 100% completo
- [Sesión 5 — 29/05](archivo/sesion-05_2026-05-29.md) — IW22 end-to-end + IW36 calibrado
- [Sesión 4 — 29/05](archivo/sesion-04_2026-05-29.md) — Ampliación / Emplazamiento / estados + primer end-to-end de IW22
- [Sesión 3 — 29/05](archivo/sesion-03_2026-05-29.md) — calibración en vivo de IW22 contra producción
- [Sesión 2 — 29/05](archivo/sesion-02_2026-05-29.md) — setup del entorno + código + dry-run
- [Sesión 1 — 28/05](archivo/sesion-01_2026-05-28.md) — relevamiento y documentación
