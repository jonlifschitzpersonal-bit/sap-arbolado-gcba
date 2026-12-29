# GCBA Arbolado Público

Carga automática de órdenes en SAP para el área de arbolado de la Comuna 14 (GCBA). Quince flujos,
cada uno con su solapa del Drive `seguimiento arbolado 2026` y su propio main.

Las reglas comunes a los tres proyectos SAP (sesión SAP única, columnas por header, alertas,
scheduler, `py` no `python`) están en el `CLAUDE.md` de la carpeta padre `Desktop\claude\`, que se
carga junto con éste.

## Flujos — NO mezclarlos

Cada flujo tiene su main, su cliente de Drive, su motor SAP y su skip. **Antes de tocar uno, leer su
spec.** Nunca reusar código de un flujo en otro sin confirmarlo con Guido.

| Flujo (nombre de cara al cliente) | Main | Módulos | Spec | Skip | Horario | Estado final |
|---|---|---|---|---|---|---|
| **Puntuales** (poda por reclamo) | `main.py` | `drive_client` · `sap_client` | `Flujo_Completo_Arbolado_Puntuales.md` | `skip_avisos.txt` | 13:00 / 15:15 | col E = `PROG` |
| **Puntuales aceptados** (con aviso + mes de liquidación; también la orden ya creada en PROG) | `main_puntuales_aceptados.py` | `drive_client` · `sap_puntuales_aceptados` · `puntuales_existentes` | docstrings de los módulos + `docs/transcripcion-videollamada-guido.md` (videollamada 4) | `skip_puntuales_aceptados.txt` | 14:45 (`ArboladoGCBA_PuntualesAceptados_Diaria`, `run_puntuales_aceptados.bat`) | C = ARRE, D = ARME aceptado, E = `REOK` |
| **Puntuales sin aviso** (fenómeno del Niño) | `main_puntuales_sin_aviso.py` | `puntuales_sin_aviso_client` · `sap_puntuales_sin_aviso` | docstrings de los módulos | `skip_puntuales_sin_aviso.txt` | 14:30 (`ArboladoGCBA_PuntualesSinAviso_Diaria`, `run_puntuales_sin_aviso.bat`) | C = ARRE, D = ARME aceptado, E = `REOK` |
| **Extracciones** | `main_extracciones.py` | `extracciones_drive` · `sap_extracciones` | `docs/flujo-extracciones.md` | `skip_extracciones.txt` | 10:15 | col E = `OPER` |
| **Agrandar plantera** | `main_plantaciones.py` | `plantaciones_client` · `sap_plantaciones` | `docs/flujo-plantaciones.md` | `skip_plantaciones.txt` | 12:45 | col F = `OPER` |
| **Plantaciones** (aceptación) | `main_aceptar_plantaciones.py` | `aceptar_plantaciones_client` · `sap_aceptar_plantaciones` | `docs/flujo-aceptar-plantaciones.md` | `skip_aceptar_plantaciones.txt` | 17:00 | col F = `REOK` |
| **Reposiciones ejecutadas** | `main_reposiciones.py` | `reposiciones_client` · `sap_reposiciones` | `docs/flujo-reposiciones.md` | `skip_reposiciones.txt` | 16:45 L-V | col D = nº **ARME**, col F = `REOK` |
| **Arbolado en espacios verdes** | `main_eevv.py` | `eevv_drive` + motor SAP de `..\espacios verdes\` | `docs/flujo-eevv.md` | `skip_eevv.txt` | 14:00 | nº IW36 en col T |
| **Completar posiciones faltantes** | `_completar_ordenes.py` | `drive_client` · `sap_client` | `docs/decisiones.md` | — | paso 4 de `run_main.bat` | posición agregada a la orden |
| **Cancelar denegados** (puntuales) | `_cancelar_denegados.py` | — | `docs/flujo-cancelaciones.md` | — | paso 5 de `run_main.bat` | col E = `CANC` |
| **Cancelar denegados** (extracciones) | `_cancelar_denegados_extracciones.py` | — | `docs/flujo-cancelaciones.md` | — | paso 4 de `run_extracciones.bat` | col E = `CANC` |
| **Aceptación · Poda lineal** (poda por corredor, desde ~abril; crea y acepta, o acepta en IW32 la orden de la carga) | `main_poda_lineal.py` | `poda_lineal_client` · `sap_poda_lineal` · `sap_poda_lineal_aceptar` | `docs/flujo-poda-lineal.md` | `skip_poda_lineal.txt` | 16:30 (`ArboladoGCBA_PodaLineal_Diaria`) | ARRE + ARME aceptado, `Estado SAP` = `REOK` |
| **Carga de órdenes · Poda lineal** (el relevamiento: la orden antes de podar) | `main_carga_poda_lineal.py` | `carga_poda_lineal_client` · `sap_poda_lineal` | `docs/flujo-carga-poda-lineal.md` | `skip_carga_poda_lineal.txt` | 11:00 (`ArboladoGCBA_CargaPodaLineal_Diaria`; marca `INIC`, no carga hasta `CARGA_HABILITADA`) | ARRE + ARME en EJEC liberado, `Estado SAP` = `OPER` |
| **Problemas de intervención** (deriva o cancela reclamos 6.13/6.02/6.12; no crea órdenes) | `main_intervencion.py` | `intervencion_drive` · `sap_intervencion` | `docs/flujo-intervencion.md` | `skip_intervencion.txt` | 13:15 / 15:00 (`ArboladoGCBA_Intervencion_Diaria`) | `estado en sap` = `DERIVADO` / `CANC` |
| **Emergencias de poda** (una orden por fila con mes de liquidación) | `main_emergencias_poda.py` | `emergencias_poda_client` · `sap_emergencias_poda` | `docs/flujo-emergencias-poda.md` | `skip_emergencias_poda.txt` | 11:30 (`ArboladoGCBA_EmergenciasPoda_Diaria`, `run_emergencias_poda.bat`) | E = ARRE, F = ARME aceptado, G = `REOK` |
| **Aceptación de extracciones** (ARME de la carga + lo ejecutado; no crea órdenes) | `main_aceptar_extracciones.py` | `aceptar_extracciones_client` · `sap_aceptar_extracciones` | `docs/flujo-aceptar-extracciones.md` | `skip_aceptar_extracciones.txt` | 15:45 (`ArboladoGCBA_AceptarExtracciones_Diaria`, `run_aceptar_extracciones.bat`) | col E = `REOK` |
| **Rubro B arbolado** (solapa `RUBRO B`; orden desde el aviso, una por fila con liquidación; no es "Rubro B: Espacios Verdes") | `main_rubro_b.py` | `rubro_b_client` · `sap_rubro_b` | `docs/flujo-rubro-b.md` | `skip_rubro_b.txt` | 10:45 (`ArboladoGCBA_RubroB_Diaria`, `run_rubro_b.bat`) | D = ARRE, E = ARME aceptado, F = `REOK` |
| **Bajada de reclamos** (de SAP al Drive; sólo lee SAP, no crea órdenes) | `main_bajada_reclamos.py` | `bajada_reclamos_drive` · `sap_bajada_reclamos` | `docs/flujo-bajada-reclamos.md` | — (`--aviso`) | 09:00 / 12:00 / 19:00 (`ArboladoGCBA_BajadaReclamos_Diaria`) | fila nueva al final de la solapa de su prestación |

Ojo con los nombres: **"Agrandar plantera" = `main_plantaciones.py`** y **"Plantaciones" =
`main_aceptar_plantaciones.py`**. Junto con **Reposiciones** son **tres** flujos sobre la misma
solapa `PLANTACIONES` del Drive, con filtros, constantes y estado final distintos.

**Reposiciones nació como corrida única** (177/177 el 10/08/2026), fue semanal (lunes 09:00) desde el
01/09/2026 y desde el **14/12/2026 corre L-V** (16:45 en el cronograma del cliente) (`ArboladoGCBA_Reposiciones_Semanal`: el
nombre es un ID interno). Ver `docs/flujo-reposiciones.md`.

Cada flujo tiene su `run_*.bat` (wrapper del Task Scheduler) y su `report_*_pdf.py`.

## Reglas del proyecto

- **0 pendientes ⇒ verificar la estructura antes de decir "todo al día".** Cada flujo revalida los
  headers por nombre (`_estructura.py` + `verificar_estructura()` de su cliente de Drive). Si no
  coinciden: ERROR, `ALERTA_ESTRUCTURA_<flujo>_<fecha>.txt` en el Escritorio y exit ≠ 0 — **no**
  decir "todo OK". Un "0 pendientes" falso es el modo de falla más caro que tuvo este proyecto.
  Headers en fila 1 para EEVV, fila 2 para el resto.
- **Extracciones filtra por mes en curso** (ídem corte de raíz): si Ale no cargó la planificación del
  mes da 0 pendientes **legítimamente**, y la verificación de estructura no lo detecta. Ante un 0
  sospechoso a principio de mes, mirar el Drive antes de dar el OK.
- **EEVV: nunca cargar un PDF que ya tiene orden.** Tres barreras y hacen falta las tres —
  `leer_pendientes` (compara `file_id` contra col T), **`eevv_ordenes_por_pdf.json`** (memoria propia:
  el Sheet es hoja de respuestas de un Form y pierde filas) y **`fusionar_clusters_por_pdf`** (dos
  filas del mismo PDF en la misma corrida). La guarda **frena, no avisa y sigue**: una orden de más
  se liquida y se paga. Recarga legítima: `py _seed_eevv_ordenes.py --olvidar <file_id>` — `skip_eevv.txt`
  **no** sirve de override, saltea la fila. Ver `docs/flujo-eevv.md` y `docs/decisiones.md`.
- **EEVV: ESTADO sin título se reconoce por contenido** (única columna ≥ 90 % estados conocidos;
  ninguna o dos ⇒ frena). **No avisa por ningún canal** (`LISTA_BLANCA`, 03/11/2026): la carga sale
  bien igual. Sólo ESTADO. Ver `docs/decisiones.md`.
- **Los dos mensajes de la guarda de EEVV van a canales distintos — no unificarlos.** Fila trabada
  que destraba Ale → **PDF de Guido**; falla nuestra → **Telegram** con prefijo `DUPLICADO: el PDF`.
  Fijado en `..\_alertas\test_canal_duplicado.py`. Detalle: `docs/decisiones.md`.
- **Popup "¿Está seguro asignar archivo?": el botón es `btnBUTTON_1`, no `btnSPOP-OPTION1`.** Vale
  para los dos motores de anexo (`cargar_caso_eevv.vbs` y `..\espacios verdes\cargar_caso.vbs`):
  **al tocar uno, revisar si el otro necesita lo mismo — son gemelos y ya divergieron una vez.** En
  los VBS, loguear el **texto** del popup, no sólo el índice del `wnd`.
- **IW36: si el número de la orden hija es igual al de la madre, NO es OK.** Falso positivo clásico
  de cuando IW36 no llegó a abrir. Verificar releyendo antes de escribir al Drive.
- **Puntuales: nunca cargar un aviso que ya tiene orden.** Dos barreras y hacen falta las dos —
  `filtrar_ya_cargados()` (col C del Sheet: si cualquier fila del aviso trae orden, se omite el aviso
  **entero**) y la lectura de `ID_AVISO_ORDEN` al abrir IW22, antes de tocar nada del aviso. Si SAP
  **no** abre el popup de clase de orden, el flujo aborta: es señal de que ya existe una. Los dos
  mensajes de guarda van al **PDF de Guido**; el del popup ausente, a **Telegram**
  (`..\_alertas\test_canal_guarda_orden.py`). Ver `docs/decisiones.md`.
- **Puntuales: aviso cerrado en SAP (status de usuario fuera de `INIC`/`PLAN`/`VERI`, ej. `CANC`) ⇒ se
  frena antes de tocarlo** y va al PDF de Guido (`AvisoCerradoEnSap`). **`MEAB` NO es cerrado**: es
  "Mensaje abierto", lo tiene cualquier aviso sano — contarlo frenó todo puntuales del 14 al 16/10/2026. Y si al crear la orden SAP abre **otro** popup, se corta con su texto
  (`SapRechazaOrden`), igual que extracciones. Lo fija `test_guarda_aviso_cerrado.py` (14/10/2026).
- **Puntuales: el Grabar del aviso se verifica por la barra** (19/10/2026, portado de extracciones):
  barra E/A ⇒ corta con el texto de SAP; sin popup y con barra E al crear la orden ⇒ corta con esa
  barra y la del Grabar, en vez de adivinar "ya existe una orden". `test_guarda_grabado_puntuales.py`.
- **Puntuales y aceptados: sin clase de actividad (`PPU`) y fechas del mes no se graba la orden** (29/12/2026).
  `_completar_campos_orden` espera la pantalla, relee y, si no puede, corta. `test_cabecera_orden_incompleta.py`.
- **Extracciones: al crear la orden hay TRES caminos, no dos.** Popup esperado (`Abrir orden`) →
  sigue. **Otro** popup → cortar con lo que ese popup dice: `_texto_popup` baja al **contenido**,
  `_detalle_popup` aprieta *Info detallada* —donde SAP nombra el status que prohíbe la operación— y
  `_cerrar_popup` cierra con **Cancelar (F12), nunca con 'Sí'** (el `'Sí'` ciego de `_manejar_popups`
  sobre un aviso a medio cargar graba). **Ningún** popup → SAP rechazó y dejó el motivo en la
  **barra**: cortar con eso. Faltando el tercer camino el flujo escribía a ciegas en
  `RIWO00-AUART`/`GEWRK` y la fila moría con un `control could not be found by id` que no nombra la
  causa — aunque SAP la hubiera dicho en castellano (fila 98: 04/09/2026 el 2º camino, 08/09/2026 el
  3º). Es el mismo arreglo que corte de raíz tuvo el 01/09/2026. Lo fijan
  `test_guarda_popup_extracciones.py` y `test_guarda_sin_popup_extracciones.py`.
- **"Antes de crear la orden debe guardar el Aviso" es la CONSECUENCIA de un Grabar rechazado**, no
  una falla del robot: SAP no acepta grabar el aviso (campo obligatorio vacío), el aviso no persiste
  y recién por eso el ícono *Crear orden* pide guardarlo. Se corta en el **Grabar**, mirando
  `_tipo_barra` en `("E","A")` y logueando la barra **siempre** — portado de corte de raíz, que lo
  resolvió el 05/08/2026 y cuyo `[diag]` es lo único que dejó ver la secuencia. **Estos casos van al
  PDF de Guido, no a Telegram** (Jonathan, 08/09/2026): un dato que SAP exige en el aviso no lo
  puede completar el robot sin inventarlo. Lo desconocido —barra que no reconocemos, o sin barra—
  sigue yendo a Telegram: **causa conocida ⇒ es de Guido; causa desconocida ⇒ es nuestra hasta
  demostrar lo contrario.**
- **Extracciones: el motivo real de SAP viaja hasta el reporte** (`ultimo_error()`, igual que corte
  de raíz). `main_extracciones.py` ponía `"Creación ARRE falló"` fijo: un texto que se clasifica como
  falla técnica y nunca llega al PDF de Guido, aunque la causa sea un dato. Al redactarlo: los dos
  puntos van **pegados** al nº de aviso (usar `_quien()`) o la incidencia queda `sin identificar`, que
  no sólo no le dice a Guido de qué caso habla — **`sin identificar` no agrupa, así que cada línea
  anónima cuenta como un caso más** (dos casos informados como "5 casos técnicos", 08/09/2026). Y
  **nunca volcar el `repr` del error COM en el motivo**: además de ilegible, `sapfront` y `control
  could not be found` están en `PATRONES_TECNICOS` y le ganan a lo que haya dicho SAP. Va a
  `logger.debug`.
- **Puntuales: la fila de 2ª/3ª posición viene con la col E VACÍA — no es un error.** Ale marca
  `INIC` sólo en la fila principal del reclamo. `agrupar_pendientes()` las suma en una 2ª pasada,
  pero **sólo si otra fila del mismo aviso está en INIC**: una 2ª/3ª posición con col E vacía nunca abre
  un aviso por su cuenta. **La 1ª posición (`aceptado`) con la E vacía sí lo abre** si está en blanco y el
  reclamo no tiene ARRE ni ARME (Alexis, 21/12/2026: el reclamo siempre está en INIC en SAP). Al tocar ese filtro, tocar **junto** `localizar_filas_para_escribir()`, que
  reubica con el mismo criterio — si pide `INIC` literal, aborta la escritura de una orden ya creada.
  Pidiendo `INIC` a secas se perdieron 11 posiciones. Fijado en `test_posiciones_hermanas.py`.
- **Puntuales: la fila de 2ª/3ª posición SIN nº de reclamo en la col B no se carga: se avisa al PDF**
  (`detectar_posiciones_sin_reclamo`). No se adivina el reclamo ni se frena el de arriba (Jonathan, 17/12/2026).
- **El fondo BLANCO del Sheet es lo que dice si una fila de 2ª/3ª posición falta cargar.**
  Regla de Guido (25/08/2026). Blanco = nadie la tocó; verde/naranja/azul = ya se resolvió, aunque
  en el Sheet no tenga nº de orden. Mirando sólo las columnas C/D daba **6 falsos positivos**.
  `leer_filas_blancas()` lo lee; si el color **no** se pudo leer, la 2ª pasada no suma nada y
  `_completar_ordenes.py` no repara: ante la duda, mejor una orden incompleta con alerta que una
  posición de más, que se liquida y se paga.
- **`_completar_ordenes.py` es el paso 4 de `run_main.bat` y es lo ÚNICO del flujo que modifica una
  orden que ya existe.** Va aparte de `main.py` para que su falla no arrastre la carga de órdenes
  nuevas. Tres guardas: fondo blanco, status de usuario de la orden en `EJEC`
  (`ESTADOS_ORDEN_REPARABLES` — una en `TFIN` se informa y la decide Guido) y **relectura de la
  pestaña Oper antes de escribir al Drive**. No pisa con `PROG` una col E más avanzada, y lleva
  **historial propio** (`completar_historial_*.json`): sus posiciones agregadas no son órdenes
  nuevas y contarlas en el de puntuales inflaría la métrica del cliente.
- **La condición de la col O que el flujo no entiende se avisa, no se descarta callada.**
  `msg_condicion_no_reconocida` (WARNING → PDF de Guido), salvo col O vacía o `denegado`/`cancelado`
  — sin ese recorte son ~143 alertas por corrida. Ídem `detectar_posiciones_huerfanas`, para la
  posición que le falta a una orden ya creada: no la ve nadie más, porque el aviso ya no está
  pendiente. **Agregar redacciones a `ESTADOS_VALIDOS` es el último recurso, no el primero**
  (`tercer posicion`, `2da posicion` y `3ra posicion` están por evidencia): la lista blanca por
  texto no escala.
- **Col O que ARRANCA con `aceptado` se carga, diga lo que diga después** (`ACEPTADO.`,
  `ACEPTADO. EI Y BC`): `condicion_canonica()`, sólo la primera palabra — `DENEGADO. YA ESTA
  ACEPTADO…` sigue siendo denegado. La nota no se interpreta. Jonathan, 13/10/2026. **Desde el
  13/11/2026 también mal escrita (1 typo) o pegada a lo que sigue** (`ACEPTADO.MISMO…`): primer
  tramo de letras, no primera palabra por espacios. `no aceptado` no carga.
- **`denegado`/`cancelado` se comparan con `es_condicion_no_se_carga`, que tolera un typo** en la
  primera palabra —y `denegado` en **cualquier** palabra (03/11/2026), que además le gana a
  `aceptado`—, y **la usan `drive_client` y `_cancelar_denegados` los dos**. Si cada uno vuelve
  a tener criterio propio, la fila que uno descarta y el otro no reconoce queda en un limbo: no se
  carga, no se cancela y reaparece en el PDF para siempre (`denegaod`, 31/08/2026).
- **Puntuales: la condición es la col O `ESTADO` (desplegable, insertado por Guido el 14/12/2026);
  `Observaciones` pasó a la P y es texto libre.** Todo lo de la O en adelante se corrió: los `COL_*` de
  `drive_client` tienen nombres HISTÓRICOS y TODAS las columnas leídas están en `HEADERS_ESPERADOS`,
  así `verificar_sheet.py` frena la corrida si se mueve una. ESTADO vacío + Observaciones con texto ⇒ PDF.
- **Puntuales: ESTADO `Cambiar prestacion y aceptado` ⇒ primero el reclamo a poda (6.06 / ARP), después la
  orden** (Guido, 14/12/2026). `sap_prestacion_puntual.cambiar_a_poda`, en `main.py` y en aceptados; si no
  se puede pasar, no hay orden. `test_prestacion_puntual.py`.
- **Puntuales vs. puntuales aceptados: el reparto es UNA función** (`drive_client.aviso_se_acepta`).
  Todas las filas del reclamo con el mismo mes en la col T, en curso, anterior o siguiente (Alexis, 29/12/2026) ⇒ aceptados (ARME en
  ACEP/AR3, `REOK`); si no, `main.py` (`PROG`). Col T mixta ⇒ `main.py` + PDF de Guido. `test_puntuales_aceptados.py`.
  Y aceptados **no crea** el caso si otra fila del reclamo sin orden todavía no está lista
  (`hermanas_sin_listo`): una orden ACEP no admite posiciones después. Espera y va al PDF.
- **Puntuales: el grupo planificador se fuerza a `ARP`** (SUACI a veces manda `ARS`). Confirmado con Guido.
- **Puntuales: al empezar la corrida se copian de la fila de arriba el nº de reclamo de la 2ª/3ª y la fórmula de
  la Clave RP vacía** (Jonathan, 29/12/2026; `completar_planilla.py`). Sin altura o con otra dirección, no.
- **Puntuales: la Clave Modelo vacía NO se completa nunca, tampoco la de la 1ª posición** (Alexis,
  18/12/2026; hasta ese día era `AR-PP01`): el caso entero espera y va al PDF de Guido
  (`drive_client.completar_claves`, también en `_completar_ordenes.py`). Sólo sin aviso (Niño) sigue
  completando la U de la 1ª, con `completar_primera=True`, hasta que lo definan. `..\_alertas\test_canal_claves_faltantes.py`.
- **Aceptar una orden ya creada corrige SOLO las claves que autocompletó la IA** (`claves_autocompletadas.json`,
  lista cerrada); cualquier otra diferencia con la planilla frena. `docs/decisiones.md`, 23/12/2026.
- **Títulos: los campos topan en 40 y el sufijo (` PPU`, ` PLAN`) NO se recorta — cede la base.**
  Pasarse hace fallar el `.Text` con `invalid argument` (613) y aborta el aviso. Usar
  `sap_client._escribir_titulo_con_sufijo` (puntuales, IW22 + IW36); truncar el texto entero deja el
  título **sin la marca**, y el `endswith("PPU")` lo reprocesa en cada corrida. Ojo:
  `sap_aceptar_plantaciones._set_ktext` sí trunca entero — ahí es correcto, el título no es marca.
  Fijado en `test_titulo_ppu.py`; el caso completo en `..\docs\decisiones.md`.
- **Ampliación: los campos se recortan al `MaxLength` ANTES de escribirlos.** `USR00` (especie)
  admite 20: mandarle el nombre científico (`Platanus x acerifolia (Platano)`, 31) hace fallar el
  `.Text` con `invalid argument` (613) y, como `USR05` (altura) va después en el mismo `try`, la
  orden queda sin **los dos** — creada igual y contada como OK. Usar
  `sap_client._escribir_campo_ampliacion`, con la misma redacción que los gemelos
  (`sap_aceptar_plantaciones`, `sap_reposiciones`): ya está en `LISTA_BLANCA`, el truncado no es
  incidencia. **Los tres motores tienen que recortar igual — ya divergieron tres veces.**
  **Guido confirmó el 27/08/2026: se recorta lo que entre y no se avisa nada** — es lo acordado, no
  un problema a resolver, así que no hay que "arreglarlo" ni mapear a nombre común. 9 órdenes ese
  día; evidencia en `docs/decisiones.md`.
- **Ampliación con varias posiciones: UNA sola fila marcada, y releer todas.** La marca no se va al
  volver; con dos marcadas SAP abre la primera y cada árbol pisa al anterior. Usar
  `sap_client.cargar_ampliaciones` (puntuales, aceptados, sin aviso, completar): desmarca, compara el nº de
  operación abierta y relee. Fijado en `test_ampliacion_posiciones.py`; evidencia en `docs/decisiones.md` (18/12/2026).
- **Puntuales: altura de copa (col R) no numérica ⇒ se saltea el aviso entero antes de SAP y va al
  PDF de Guido** (`drive_client.altura_valida` / `msg_altura_invalida`, también en
  `_completar_ordenes.py`). Con texto en `USR05` SAP no deja salir de la Ampliación y la orden no
  se graba; se leía como falla técnica. Vacía sí carga. `..\_alertas\test_canal_altura_invalida.py`.
- **Emergencias de poda y aceptación de extracciones: headers repetidos se ANCLAN, no se adivinan.**
  `clave modelo` (W) = la de la izquierda de `Clave modelo RP`; el bloque de ejecución de extracciones,
  a `Clave modelo ext`. Emergencias con reclamo (van por IW22, sin hacer) frenan y van al PDF.
- **Aceptación de extracciones: la orden queda IGUAL a la ejecución** (Guido, 15/12/2026): hormigón y cordón
  con AR-RV36/AR-CC01, lo que la ejecución no trae SE BORRA. Nunca la clave de extracción: lleva el ARB-DG.
- **Poda lineal: una orden = calle + cuadra; la tabla Oper se escribe y relee con scroll** (pasa de 22
  filas) y una operación que no se escribe corta la orden. Destinatario = chapa (col C), sólo en las de
  poda. Para salir sin grabar, `sap_poda_lineal.salir_sin_grabar`, nunca el 'Sí' ciego del reset.
- **Poda lineal, orden que ya existe: se agrupa por ARME con las filas de ÁRBOLES y decide SAP, no el
  Estado SAP del Drive.** La cabecera de cuadra de la carga no cuenta. `ACEP` con otras claves que el Drive ⇒ PDF.
- **Poda lineal: una sola orden por cuadra, tenga o no el nº en el renglón** (Alexis, 23/12/2026): el árbol sin
  nº entra en la de su cuadra (`ordenes_de_su_cuadra`), nunca se le crea otra. Sin ampliación `ARB-DG`.
- **Reset a menú principal entre avisos** (`_reset_a_menu_principal`): aísla cada aviso del estado
  residual del anterior.
- **Escritura al Drive por contenido** (`_localizar_fila_para_escribir`): verifica la col B antes de
  escribir por número de fila.
- **Fila con datos rotos → al skip + avisar a Guido/Ale.** No adivinar ni completar por nuestra
  cuenta. Cuando la arreglan, sacarla del skip. Los `skip_*.txt` aceptan comentarios con `#`.

## Scripts auxiliares

Prefijo `_`. No corren en la carga diaria salvo donde se indique.

| Script | Qué hace |
|---|---|
| `_backup_sheet.py` | Backup del Sheet: xlsx local completo + CSV sin PII a git. **Paso 0 de `run_main.bat`** |
| `_preflight.py` · `_reset_sap.py` · `_sap_keepalive.py` | SAP abierto y logueado, en menú principal, y sin caerse por inactividad |
| `_alertar.py` | Cierre de corrida: alerta al Escritorio + Telegram (ver `..\_alertas\README.md`) |
| `_cambiar_prestacion.py` | Cambia el código 6.xx de un aviso mal clasificado. Ver `docs/cambiar-prestacion.md` |
| `_campana_a_poda.py` | Mueve filas de campaña a la solapa de poda |
| `_audit_cancelados_sap.py` | Read-only: audita las filas `CANC` del Drive contra SAP |
| `_actualizar_cronograma_sheet.py` | Publica el cronograma en el Sheet `demo`, solapa `SAP` |
| `_seed_eevv_ordenes.py` | Siembra/mantiene `eevv_ordenes_por_pdf.json` (memoria anti-duplicado de EEVV) y `eevv_duplicados.json` (los que tienen más de una orden, que van al PDF de Guido). `--olvidar <file_id>` permite recargar uno; `--resuelto <file_id>` lo saca del PDF. **Correrlo sin `--sin-sheet`**: con ese flag el registro queda incompleto |
| `_completar_ordenes.py` | Agrega a una orden ya creada las posiciones que le faltan. **Corre en la carga diaria** (paso 4). `--dry-run`, `--orden N`, `--cualquier-estado` |
| `_audit_incompletas.py` | Read-only: lista las posiciones que le faltan a una orden ya creada (mismo criterio que el flujo) |
| `_reparar_*.py` · `_recancelar_falsos_positivos.py` | Reparaciones puntuales ya ejecutadas. Histórico |

Diagnóstico read-only: `_inspect_reposiciones.py` (lote de reposiciones + headers repetidos de la
solapa), `_inspect_avisos.py`, `_inspect_ordenes.py`, `_inspect_oper_iw32.py`,
`_inspect_orden_plantaciones.py`, `_dump_prestaciones.py`, `sap_inspector.py`, `sap_calibrar.py`.

## Reportes

| Reporte | Script | Cuándo |
|---|---|---|
| Diario consolidado (los 8 flujos + Rubro B) | `generar_reporte_diario.py` | 19:30, todos los días |
| Mensual (mes anterior) | `generar_reporte_mensual.py` | día 1, 08:00 |
| Semanal para Guido (lo que no se pudo cargar) | `..\_alertas\reporte_semanal.py` | todos los días 09:15 |
| Acumulado histórico | `generar_reporte_historico.py` | a pedido |

Salen a `..\reportes\`. Ninguno toca SAP ni Drive: sólo leen historiales y logs. Cada flujo además
deja su propio PDF diario + `*_historial_YYYY-MM-DD.json` en `reportes\`. Detalle de fuentes y de
cómo se cuenta cada flujo: `docs/reportes.md`.

## Dónde buscar

| Necesito… | Voy a… |
|---|---|
| Cómo funciona un flujo | la spec de su fila en la tabla de arriba |
| IDs y controles de SAP ya calibrados | `docs/ids-sap-calibrados.md` |
| Qué corre bien y qué está trabado hoy | `docs/estado.md` |
| Por qué una regla de acá es así | `docs/decisiones.md` (transversales: `..\docs\decisiones.md`) |
| Cuándo se decidió algo | `docs/sesiones/README.md` → la sesión puntual (buscar, **no** leer todas) |
| Una regla de negocio | `docs/transcripcion-videollamada-guido.md` — fuente de verdad |
| Cambiar la prestación de un aviso mal clasificado | `docs/cambiar-prestacion.md` |
| Cómo se reporta y cómo se alerta | `docs/reportes.md` · `..\_alertas\README.md` |

`docs/progreso.md`, `docs/proximos-pasos.md`, `docs/roadmap.md`, `docs/contexto.md` y
`docs/sesiones/archivo/` son **histórico**: se consultan sólo si la pregunta es sobre el pasado.

## Al cerrar la sesión

1. `docs/sesiones/sesion-NN_AAAA-MM-DD.md` — qué se hizo, qué falló, dónde quedó SAP.
2. Un renglón en `docs/sesiones/README.md`.
3. `docs/estado.md`, si cambió el estado.
4. Este archivo **sólo** si cambió una regla o apareció un flujo o archivo nuevo. Nunca para narrar
   la sesión: así fue como llegó a 36 KB. Regla nueva ⇒ dos líneas acá, la evidencia a
   `docs/decisiones.md`.
