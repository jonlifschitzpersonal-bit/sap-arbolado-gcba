# Estado — GCBA Arbolado (al 01/09/2026)

Estado vivo del proyecto. Es el único doc, además del `CLAUDE.md`, que conviene leer al empezar.
La historia está en `sesiones/` y en `progreso.md`; acá va sólo lo que sigue abierto.

## Corriendo hoy

Los flujos están en producción y programados L-V con el **cronograma del 14/12/2026** (cargas al
mediodía, aceptaciones a la tarde). Todos verifican la estructura del Sheet cuando dan 0 pendientes,
así que un "0 pendientes, estructura OK" en el log es una corrida sana.

| Flujo | Horario | Cómo se sabe que anduvo |
|---|---|---|
| Bajada de reclamos (SAP → Drive, desde el 15/12/2026) | 09:00 / 12:00 / 19:00 | `bajada_reclamos.log` · `reportes/bajada_reclamos_historial_*.json` |
| Carga · Extracciones + cancelados | 10:15 | `extracciones.log` · `reportes/extracciones_historial_*.json` |
| Carga · Corte de raíz + cancelados | 10:30 | `..\corte-raiz\scheduler.log` |
| Carga · Agrandar plantera | 12:45 | `reportes/plantaciones_historial_*.json` |
| Carga · Puntuales (+ sin aviso, completar, cancelados) | 13:00 / 15:15 | `arbolado.log` · `reportes/historial_*.json` |
| Problemas de intervención (deriva / cancela) | 13:15 / 15:00 | `intervencion.log` · `..\reportes\intervencion_historial_*.json` |
| Aceptación · Puntuales aceptados | 14:45 | `puntuales_aceptados.log` · `reportes/puntuales_aceptados_historial_*.json` |
| Aceptación · Poda lineal | 16:30 | `poda_lineal.log` |
| Carga · Poda lineal (flujo nuevo, 22/12/2026) | 11:00 (desde el 23/12); **sin disparador no carga nada** hasta que Alexis lo defina | `carga_poda_lineal.log` |
| Aceptación · Reposiciones ejecutadas | 16:45 | `reposiciones.log` · `reportes/reposiciones_historial_*.json` |
| Aceptación · Plantaciones | 17:00 | `reportes/aceptar_plantaciones_historial_*.json` |
| Carga · Rubro B: espacios verdes | 13:45 | `..\espacios verdes\scheduler.log` |
| Carga · Arbolado en espacios verdes | 14:00 | `arbolado.log`, header `ARBOLADO EN ESPACIOS VERDES` |
| Reporte consolidado | 19:30 | `..\reportes\reporte_consolidado_*.pdf` |
| Dashboard online (desde 01/12/2026) | **en pausa desde el 15/12/2026**: no se publica (queda la versión del 14/12) | `..\dashboard\scheduler_dashboard.log` · https://cargas-sap-comuna14.vercel.app — ver `..\dashboard\README.md` |

**Reposiciones** (`main_reposiciones.py`) empezó como **corrida única a mano** (177/177 el
10/08/2026) y desde el 01/09/2026 está **programada los lunes 09:00**, para que un lote nuevo se
cargue solo. El **segundo lote —14 filas acumuladas desde el 10/08— se cargó a mano el 01/09/2026**
(14/14, 12:01–12:19), así que el slot del lunes 07/09 arranca en 0. Ver `flujo-reposiciones.md`.

Alertas activas: watcher de Telegram en tiempo real a Jonathan + PDF semanal los lunes 09:00 y
mensual el día 1, los dos por Telegram + **supervisor de entorno** (avisa y recupera caídas de
VPN / SAP, desde `Startup`) y **watchdog de corridas** (avisa si una corrida no ocurrió, cada
5 min; cubre los 8 flujos **y los 3 reportes**). Ver `..\_alertas\README.md`.

> Los reportes semanal y mensual **despiertan la notebook** si está suspendida (`WakeToRun`) y, si
> estaba apagada de verdad, salen al día siguiente por el catch-up (`--si-falta` + trigger diario).
> Sesión 48, 18/08.

> **Falta un paso manual para que la VPN se reconecte sola** (sesión 46, 11/08): abrir FortiClient,
> tildar "Guardar contraseña" y "Always Up"/"Auto Connect" y conectar una vez tipeando la
> contraseña. Los checkboxes ya se ven — estaban ocultos por registro. Hasta entonces
> `py ..\_alertas\supervisor_entorno.py --diagnostico` dice `VPN auto: NO` y una caída de VPN se
> avisa pero no se recupera sola.

## Trabado / en observación

| Qué | Desde | Detalle |
|---|---|---|
| **Extracciones — la fila 57: la criticidad del Drive no coincide con la de SAP** | 08/09 | `BONPLAND 1855`, aviso `S00870152/26`. El Drive pide **`Extremo`**; en SAP el aviso ya está en `VERI` con **`RIESGO MEDIO`** (cargado a mano) y el combo Riesgo quedó **read-only**. Verificado en IW22 el 08/09 10:13, sin tocarlo. **El bot abortó antes del Grabar, así que el aviso quedó intacto** — cuál de las dos vale no lo decide el robot. La fila se salteaba hasta el 07/09 por `faltan datos del árbol`; la completaron entre el 07 y el 08. Aparte: quedó con clave **`AR-RC09`** (prefijo de corte de raíz) en la solapa EXTRACCIONES, donde el resto son `AR-EA**`. Va al PDF de Guido, ahora **identificada por su aviso** (antes llegaba como `sin identificar`, sesión 60). |
| **Extracciones — la fila 98 no se puede cargar (aviso ajeno + status `MEAB`)** | 04/09 | `HUMBOLDT 1420`, aviso `S01312752/13`. SAP no deja crear la ARRE: el aviso **no tiene orden**, pero está en status de sistema **`MEAB`** (*Mensaje abierto* + *Existe(n) med.pendiente(s)*, esquema `PM-AVI01`). Verificado en IW23 el 04/09 12:30, sin tocarlo. Además **el aviso no es de esa dirección**: dice `HUMBOLDT 1439`, ubic. técnica *HUMBOLDT 1401-1499 Acera Impar*, y es del **08.11.2013** (la fila trae fecha límite `19/01/1900`). El bot lo dejó en `VERI` con Riesgo Bajo antes de fallar. La col E del Drive sigue en `INIC`, así que **reintenta todas las mañanas**: falló el 04/09, el 07/09 y el 08/09, cada vez con un mensaje distinto. El 08/09 SAP lo rechazó **sin abrir ningún popup**, con *'Antes de crear la orden debe guardar el Aviso'* en la barra — se le agregó esa guarda (sesión 60) y se verificó en IW22 que el aviso **abre limpio, en `VERI`, sin orden**. **Por decisión de Jonathan (08/09) NO se mandó a `skip_extracciones.txt`**, y desde esa sesión el caso va al **PDF semanal de Guido** con el motivo explicado, en vez de a Telegram: falta un dato del aviso, no es algo que podamos resolver nosotros. |
| ~~**Puntuales — la orden `408369962` quedó sin ARME (fila 274)**~~ | 03/09 | **Reparada el 03/09 18:5x** (sesión 57) con `_reparar_arme_2026-09-03.py`: ARME **`408369977`**, verificado releyendo en IW33 (*Orden de Medición*, título `DEL LIBERTADOR AV. 2677 PPU`) y la fila 274 releída del Sheet (`C=408369962`, `D=408369977`, `E=PROG`). La causa: IW36 nunca abrió la pantalla del ARME y el motor leyó el nº de la **orden madre** de la barra de estado sin limpiar, así que el Sheet quedó con `C=D=408369962` y la corrida cerró **3/3 OK**. Con `E=PROG` el caso no volvía a aparecer como pendiente: no se arreglaba solo. La guarda que lo detecta ya está puesta en `sap_client.py` y fijada en `test_arme_igual_a_orden.py`. |
| ~~**Reposiciones — 14 filas pendientes sin cargar**~~ | 01/09 | **Cargadas el 01/09** (12:01–12:19, sesión 56): **14/14** con `run_reposiciones.bat`, en la ventana libre entre corte de raíz (12:00) y puntuales (13:00). ARRE `408368457`…`408368607` / ARME `408368458`…`408368608`; cada ARME **verificado releyendo en IW33** (`ACEP`, y la ARRE en `TFIN` como corresponde) y las 14 filas del Sheet releídas (col D = nº de ARME, col F = `REOK`). El dry-run de cierre da **0 pendientes + estructura OK**. Los truncados de especie >20 chars son los de la lista blanca. La nota vieja de que los dos avisos de la fila 450 *van vinculados* **no aplicaba**: este flujo crea la orden por **IW31, nunca por IW22**, y el aviso de la col C es informativo — hay **58 reposiciones `REOK` con aviso**, una de ellas (fila 55) con dos avisos en la celda. |
| ~~**Plantaciones (aceptación) — IW31 rechaza título y cabecera**~~ | 21/08 | **Resuelto el 25/08** (sesión 53). No era el flujo: las 10 filas que habían quedado sin cargar se levantaron entre el 24 y el 25, y la corrida del 25/08 cerró **7/7** recuperando los 6 `caso D` con "ARME no quedó en ACEP" (filas 491, 498, 693, 695, 696, 697) y la fila 741 (Malabia 1515 LA2 → orden `408365601` / ARME `408365602`). Cada ARME verificado releyendo el status de usuario en SAP. |
| ~~**Puntuales — 9 órdenes del 27/08 sin especie ni altura de copa**~~ | 27/08 | **Reparadas el 27/08 14:19** (sesión 55): 9/9, cada una verificada releyendo con la orden reabierta. La causa: la especie del Sheet pasó a venir con el nombre científico (`Platanus x acerifolia (Platano)`, 31 chars) y `USR00` admite 20: SAP rechazó el `.Text` con `invalid argument` (613) y, como `USR05` va después en el mismo `try`, quedaron vacíos los dos. Las órdenes se crearon igual y la corrida informó **12/12 OK**. Son `408366735`, `408366738`, `408366780`, `408366782`, `408366786`, `408366789`, `408366793`, `408366795`, `408366797` (filas 241-246, 249-251). El motor **ya recorta** (`_escribir_campo_ampliacion`), así que no se repite. **Guido lo aprobó el 27/08 con la captura a la vista**: se recorta lo que entre y no se avisa nada, así que `Platanus x acerifoli` es lo correcto y no hay que mapear al nombre común. |
| **Corte de raíz sin planificación de agosto** | 03/08 | La solapa da **0 elegibles** para el mes. No es un bug: falta cargar la planificación en el Drive. Va a reportar "0 pendientes, estructura OK" en silencio todo el mes — la verificación de headers no lo detecta porque faltan **datos**, no columnas. **Confirmar con Ale.** Ojo: **extracciones ya NO está en esta situación** — el 25/08 tuvo 1 fila elegible y cargó (ARRE `408365552`), así que su solapa sí tiene datos de agosto. |
| ~~**Puntuales — posiciones que le faltan a una orden ya creada**~~ | 25/08 | **Resuelto el 25/08** (sesión 54). Eran 4, no 11: el criterio bueno es el **fondo blanco** de la fila, no las columnas C/D (las otras 18 estaban en verde/naranja/azul, ya hechas). Cargadas y verificadas releyendo: `408363282` (SINCLAIR 2955 LA1 y LD1), `408363740` (paraguay 5499) y `408365264` (MALABIA 2222 LA1). Desde ahora se completan solas: `_completar_ordenes.py` es el **paso 4 de `run_main.bat`**. Hoy `py _audit_incompletas.py` da 28/28 avisos multi-posición completos. |
| **Puntuales — falta verificar la orden `408363281` en SAP** | 18/08 | El aviso `S00899053/26` (ZABALA 2112/2136) ya tenía esa orden, cargada a mano por Ale, y la corrida de las 15:00 le pasó por encima antes de cortarse. El guardado falló, así que **no debería** haber quedado nada grabado: confirmar por IW33 que no tiene `VERI` fijado ni `EQFNR = 08/2026`, y que el aviso no quedó bloqueado. No se pudo hacer el 18/08 porque la VPN estaba caída. La guarda que evita que vuelva a pasar ya está puesta (sesión 50). |
| **EEVV — presupuesto 20.013 con 3 órdenes** | 11/06 | Las filas 25/26/27 se cargaron antes del clustering y quedaron con una orden cada una. Hay que consolidarlas a mano en SAP. El bug ya está arreglado. |
| **EEVV — orden duplicada `4709802`** | 07/08 | **Confirmado por IW33 el 08/08**: las cuatro órdenes vivas, ninguna anulada, mismo título `EV-14-074 20,041`. La original `4707449` (30/07) está en **ACEP**; el par del 07/08 (`4709801`/`4709802`) está en EJEC y es **el que sobra**. Decidir la anulación con Guido. El bug ya está arreglado (sesión 42): memoria local + fusión de clusters por `file_id`. |
| **Rubro B no resetea SAP al terminar** | 03/08 | El pipeline vecino deja SAP en IW36 en vez del menú principal. Molesta a la corrida siguiente. |
| **Agrandar plantera filtra por día EXACTO: una fila vencida se pierde en silencio** | 25/08 | `plantaciones_client.leer_filas_pendientes` exige `col L (fecha de liberación) == hoy`, y *"sin fecha → no se procesa"*. Si ese día la corrida no ocurre, la fila está en el skip o le falta un dato, **no se vuelve a mirar nunca** y no genera alerta. Ya pasó: las filas 723/724/725 tenían col L = 11-08-2026 y ese día el skip apuntaba a ese rango; hoy 723 y 725 están `OPER` (cargadas por otra vía) y **724 BONPLAND 2376 sigue `INIC` con la fecha vencida**. Evaluar si el filtro debería ser `<= hoy` para los estados procesables, o si hace falta un aviso de "fecha vencida sin cargar". |
| **Aceptar plantaciones: 1032 filas esperan especie + mes de liquidación** | 25/08 | Medido: de 1771 filas con dato, **1095 tienen col V = `#N/A`**; 63 ya tienen orden y **1032 no**. En esas 1032, la especie (col T) **y** el mes de liquidación (col K) están **las dos vacías**, así que hoy no bloquean —la compuerta es la col K— pero cada una va a rebotar en cuanto le asignen mes sin haberle puesto la especie. La única excepción histórica fue **Vidt 2180 Exacta** (especie cargada y col V igual en `#N/A`), corregida y cargada el 25/08 (orden `408365616` / ARME `408365617`). |
| **Dos instancias del keep-alive corriendo en paralelo** | 25/08 | Se encontraron **dos** árboles de `_sap_keepalive.py` vivos a la vez: uno vía `pyw.exe` sin `.bat` padre y otro desde `run_sap_keepalive.bat`. O sea dos `sendVKey` cada 7 min sobre la sesión única. Al restaurar en la sesión 53 quedó **una**, pero la duplicada sale de `Startup`: **revisar los shortcuts** o vuelve en el próximo login. |
| **`CorteRaizGCBA_Diaria` tiene `StartWhenAvailable=False`** | 25/08 | El `CLAUDE.md` dice que *todas* las tareas lo tienen en `True`; las otras 12 sí, esta no. Consecuencia real: si la notebook está apagada a las 09:30 y a las 12:00, corte de raíz **no recupera** la corrida ese día — sólo lo delata el watchdog. Decidir si se alinea con el resto o si se corrige la doc. |
| **El reporte histórico sigue contando errores por intento** | 10/08 | `generar_reporte_historico.py` tiene los cuatro defectos de conteo que se arreglaron en el mensual (sesión 45): `reporte_junio_2026-08-10.pdf` dice **1345 incidencias** con 159 con error. Si ese PDF también se le manda al cliente, aplicarle los mismos cambios. |

## Esperando de Guido / Ale

| Qué | Desde | Quién |
|---|---|---|
| **Poda lineal (22/12, videollamada 7)**: (1) qué marca pone en la col G para que la IA cree la orden de una cuadra; (2) desde qué mes de 2027 va `P27`; (3) si al aceptar una orden existente se carga la ampliación `ARB-DG`; (4) fila de la cuadra sin chapa (Bullrich). Además: Zabala 2300 dice `REOK` en el Drive con el ARME `408388048` en `EJEC`, y a Cnel. Díaz 2690 (filas 992–1003) le falta el ARME en 12 árboles. La aceptación de órdenes existentes **sólo lee** hasta el OK de Jonathan (`ACEPTAR_EXISTENTES_HABILITADO`) y le falta calibrar el botón de borrar operación de IW32 | 22/12 | Alexis / Jonathan |
| **Plantaciones unificadas** (agrandar plantera + plantaciones + reposiciones en un flujo, por estado: nueva plantación / reposición / reparación plantera / cancelado): Alexis reorganiza el Drive y después lo recorremos. Hasta entonces los tres flujos siguen como están. Ver `transcripcion-videollamada-guido.md`, videollamada 7 | 22/12 | Alexis |
| **Poda lineal (flujo nuevo, programado L-V 15:30): primera orden real** — calibrado en IW31 sin grabar con el ejemplo del video (Cnel. Díaz 1800, 40 operaciones, todo coincidió). Se carga sola cuando una fila tenga mes de liquidación; la primera sale avisada por Telegram 🌳 para que Guido la revise. Preguntas abiertas (Destinatario/ARB-DG que las manuales no tienen, código de 2027, filas con aviso) en `flujo-poda-lineal.md` | 13/12 | Guido |
| **EEVV: decidir la anulación del duplicado** — `4709801`/`4709802` (07/08) duplican `4707448`/`4707449` (30/07, en ACEP). Confirmado con IW33 | 08/08 | Guido |
| **Puntuales: 3 filas en `INIC` con una condición que el flujo no carga** — fila 90 (`asociar a S00336339/26…`), 146 (`lineal con hidro`), 219 (`cambiar prestacion, es adentro de un colegio`). Desde el 25/08 se avisan al PDF en vez de descartarse en silencio | 25/08 | Guido/Ale |
| **Puntuales: 5 órdenes en EJEC con la 2ª/3ª posición cargada con la regla vieja (AR-PP01 + V por condición)** — las otras 26 ya estaban aceptadas y corregidas a mano. Cuatro esperan que se carguen U/V en el Sheet (11 DE SEPTIEMBRE DE 1888 1364, 3 DE FEBRERO 1201, GASCON 1716, ARAOZ 2535); AREVALO 2706 (`408391577`) no cierra y va a mano. Con las claves cargadas: `_reparar_claves_posiciones_2026-11-26.py --casos / --relevar / --corregir`. Ver `decisiones.md` (26/11) | 26/11 | Ale / Guido |
| **Puntuales: fila 503 (CABRERA, JOSE A. 5650 LA1 / `S01257274/26`) con altura `?` en col R** — SAP no graba la orden así; desde el 25/11 se saltea y va al PDF. Poner la altura en metros | 25/11 | Ale |
| **EEVV: fila 4 sigue sin orden** — col K dice `PRESUPUESTANDO` y comparte PDF con una fila ya cargada; si corresponde, copiarle el nº a col T | 30/07 | Guido/Ale |
| **Aceptar plantaciones: falta la especie (col T) en 1032 filas** — es lo que deja col V en `#N/A`. Medido el 25/08; reemplaza la estimación vieja de "17 filas" | 24/06 | Ale |
| **Agrandar plantera: CHARCAS 3739 (aviso `S00894153/26`) sin fecha de liberación** — tiene cantidad real (1,4 `AR-CCP2`) y col L vacía, así que el flujo no la toma nunca | 25/08 | Ale |
| **Aceptar plantaciones: definir el Riesgo de la fila 516** (aviso `S00630286/26`, ya reclasificado a 6.10) | 25/06 | Guido |
| **`skip_plantaciones.txt`: ninguna de sus 11 líneas tiene razón de ser** | 21/08 | Verificado **por contenido** el 25/08. Las 10 "Aperturas Sharon" reales están hoy en las filas **669-678** y todas en `OPER`/`REOK`; **GOROSTIAGA 1635** está en la **455**, también `OPER`; y los avisos dobles **ya no necesitan skip** desde el 21/08 porque se vinculan. Peor: 5 de las filas que saltea (**726-730**) tienen aviso válido y están en `INIC` — las tapaba sin motivo. El archivo se puede vaciar. Dueño: Jonathan. |
| **Agrandar plantera: confirmar si `M2 AR-RV35` (col AD) y `m lineal AR-RV37` (col AE) son operaciones a cargar** | 17/07 | Guido |
| **Reposiciones: 10 filas en `INIC` con la observación `REPOSICION` a secas** — filas 773, 774, 775, 777, 778, 780, 781, 783, 784 y 789. El filtro es por **igualdad** con `reposición realizada` a propósito (hay observaciones que hablan de una reposición que **no** hay que cargar), así que quedan fuera del lote y sólo se listan en el log. Si están realizadas, hay que completar la observación en el Drive | 01/09 | Ale |
| **Corte de raíz: fila 310 con col B (Aviso) = `"sharon"`** — texto en vez de número de aviso | 27/07 | Guido/Ale |
| **Limpiar las órdenes y ARMEs de prueba en producción** (listados en las sesiones 5–8) | 30/05 | Guido |
| **Acuerdos económicos** (setup + mensual) | 28/05 | Jonathan + cliente |

## Resueltos que la documentación daba por abiertos (verificado 06/08/2026)

- `skip_extracciones.txt` **sí está wireado** en `main_extracciones.py` (`_cargar_skip` /
  `_es_salteada`), desde la sesión 22 (12/06). El `CLAUDE.md` seguía diciendo que no.
- El flujo de extracciones **está commiteado** en git (`main_extracciones.py`,
  `extracciones_drive.py`, `sap_extracciones.py`, `run_extracciones.bat` y su spec).
- `skip_plantaciones.txt` se re-apuntó el 24/07 a las filas 481 y 722–731, pero al 21/08 **volvió a
  desfasarse**: mover filas en el Sheet lo rompe cada vez, porque saltea por nº de fila. Ver la
  tabla de arriba.
- El scheduler no está "pendiente": hay 10 tareas programadas desde junio. `progreso.md` todavía
  dice "scheduler 8:30 AM ⏳" porque esa tabla quedó congelada en la sesión 8.
