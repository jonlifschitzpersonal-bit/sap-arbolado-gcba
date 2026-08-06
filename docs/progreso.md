# Progreso del Proyecto — GCBA Arbolado Público

> **Histórico. No refleja el estado actual del proyecto.** El estado vivo está en
> [`estado.md`](estado.md); la tabla "Estado actual" del final de este archivo quedó congelada en la
> sesión 8 (dice, por ejemplo, que el scheduler está pendiente, cuando hay 10 tareas programadas
> desde junio). Este documento sirve para reconstruir **qué pasó y cuándo**, no para saber cómo
> están las cosas hoy.

## Historial de sesiones

### Sesión 40 — 03/08/2026
**Recuperación de las corridas perdidas (compu apagada toda la mañana) + incidente con `--help`**
- La máquina se prendió ~14:30: del cronograma del día **sólo corrió EEVV (14:30)** (0 pendientes, estructura OK). Todo lo anterior (corte de raíz 09:30+12:00, extracciones 10:00, Rubro B 11:00, agrandar plantera 11:30, puntuales 13:00) se perdió; Task Scheduler no reintenta.
- **⚠️ Incidente propio:** `py procesar_pendientes_todos.py --help` (Rubro B) **arrancó el pipeline real** — ese script no usa argparse, chequea flags con `"--x" in sys.argv` (`procesar_pendientes_todos.py:56-57`). Cargó 2 presupuestos antes de morir: fila 293/ppto 11114 → IW36 **4709313**, fila 294/ppto 11115 → IW36 **4709315**. Verificado leyendo el Sheet: ambas filas quedaron con su nº en col AB → **sin desincronización ni duplicados**. Regla: en `espacios verdes`, `procesar_pendientes_todos.py` y `procesar_caso.py` **no tienen `--help` seguro**; leer el archivo, no invocarlo (el flag seguro es `--dry-run`).
- **Puntuales (automática 15:00): 3/3 OK** — filas 279→408357763/764, 280→408357765/766, 281→408357769/770 — + **2/2 cancelados** verificados CANC.
- **Corte de raíz: 1/1 cancelado** (fila 331, `S00847660/26`). Carga: 0 elegibles.
- **Rubro B: 14/14 OK, 0 FAIL** en ~19 min (filas 295–394, IW36 4709317…4709483). `listar_pendientes.py` post-corrida: **0**. Total del día en Rubro B: **16 órdenes**. Ojo: el pipeline vecino **no resetea SAP al terminar** (quedó en IW36).
- **Plantaciones (aceptar): 1/1 OK — Caso D**, adelantado a las 15:33: fila 441, ARME **408288845** verificado en `ACEP`, col F = REOK.
- **Hallazgo:** `EXTRACCIONES` (862 filas) y `CORTE DE RAÍZ` (788) dan **0 elegibles para agosto** — la planificación del mes no está cargada. Van a reportar "0 pendientes, estructura OK" en silencio todo el mes: la verificación de headers no lo detecta porque faltan datos, no columnas.
- Cierre 15:35: dry-run de los 9 flujos **todos en 0** con estructura OK; SAP en `S000`.
- **Alertas por Telegram (nuevo, cubre los 3 proyectos):** avisa cada vez que una orden no se puede cargar, con flujo + identificador + motivo. Vive en `claude\_alertas\` (fuera de git: ahí está el token). Se enganchó en los `_alertar.py` que ya corrían al final de cada `.bat`, con **import defensivo** — **no se tocó ningún script que maneje SAP o Drive**. Resumen diario a las 17:30 que además detecta **qué flujos no corrieron** (lo de hoy). Dos bugs encontrados al probarlo contra logs históricos: los `scheduler*.log` pierden los acentos (los escribe el `.bat` en la codepage de la consola) → patrones vía `_tolerante()`; y los patrones amplios capturaban líneas de ÉXITO en INFO → restringidos a WARNING/ERROR. **Pendiente del usuario:** crear el bot con @BotFather y correr `py setup.py --token <TOKEN>`.
- Ver `docs/sesiones/sesion-40_2026-08-03.md`.

### Sesión 39 — 30/07/2026
**Revisión completa de los 3 proyectos + guarda anti-duplicado en EEVV + guarda Q29 en extracciones + carga de Rubro B**
- Revisión de las corridas automáticas del día: puntuales **4/4 OK** (13:00), Rubro B **8 OK**, EEVV **2 OK** (4707449, 4707451); agrandar plantera / aceptar plantaciones / puntuales 15:00 y 17:00 en 0 pendientes con estructura verificada.
- **EEVV — orden duplicada evitada:** la fila 4 tiene el **mismo `file_id` de PDF** que las filas 83/85, ya cargadas como IW36 `4707449`. No agrupaba porque su col K dice `PRESUPUESTANDO` (no un nº), y además **el clustering no alcanzaba**: las filas ya cargadas se descartan *antes* de agrupar. Fix doble en `eevv_drive.py`: (1) `cluster_key()` usa la col K sólo si tiene algún dígito; (2) **guarda anti-duplicado** — `leer_pendientes` arma un mapa `file_id → orden` con las filas ya cargadas y omite toda pendiente cuyo PDF ya esté cargado, logueando la orden y las filas de origen. EEVV quedó en 0 pendientes.
- **Extracciones — guarda Q29 portada de corte de raíz:** las filas 37/38 (avisos `S00719483/26` y `S00719475/26`) están **CANC en SAP** pero `INIC` en el Drive, y venían fallando 2/2 todas las mañanas desde el 28/07 (`No se encontró el combo de criticidad` + ALERTA en el Escritorio). `_entrar_orden_via_aviso` pasó de `bool` a `"ok"/"skip"/"error"`; `crear_orden_arre` devuelve `"(saltada)"`; el resumen distingue OK/SALTADA/FALLO y el exit code es `0 if not errores`. Validado en vivo: `OK: 0/2 | salteadas: 2 | errores: 0`, exit=0.
- **Rubro B (vecino): 6/6 OK** con los 4 presupuestos que llegaron después de las 11:00 + los 2 que a la mañana se habían salteado por decimales (Ale subió preciarios corregidos durante la tarde: `RB-0026` 0,25→0,3, file_id nuevo). Filas 52→4707481/482, 191→…483/484, 223→…485/486, 242→…487/488, 325→…489/490, 326→…491/492. `listar_pendientes.py` post-corrida: **0 pendientes**. Total del día en Rubro B: **14 órdenes**.
- Ver `docs/sesiones/sesion-39_2026-07-30.md`.

### Sesión 38 — 27/07/2026
**Aceptar plantaciones: Caso D (aceptar ARMEs ya creados) + fix del campo clasif. obligatorio + recuperación de corte de raíz**
- **Corte de raíz** se había caído a las 12:00 con la sesión SAP muerta (`RPC no disponible`): 0/2 carga, 0/3 cancelados. Relanzado tras el relogueo → **3/3 cancelados OK** (314/315/319). La **fila 310** falla por dato roto: col B (Aviso) = `"sharon"` → para Guido/Ale.
- **Pedido**: sumar `OPER` al filtro de aceptar plantaciones. Agregar el estado no alcanzaba: las filas `OPER` **ya tienen ARRE y ARME** (las dejó "agrandar plantera") y caían en `INDEFINIDO`. Verificado en IW33: ARME en `EJEC`, ya liberado (`LIB`), `INGPR=ARC`, ampliación vacía.
- **Guido (27/07)**: "se acepta todo lo que tenga mes de liquidación en curso"; y para aceptar: primero la especie desde IW32, después `INGPR` a `AR3`, y recién ahí `EJEC → TFIN → ACEP`.
- **Implementado**: filtro de col F pasa de lista blanca a **lista negra** (`ESTADOS_TERMINALES` + `_es_procesable`) → entran `OPER` y `OPER S/VISUALIZACION`; **Caso D** (`aceptar_arme_existente`, IW32) con verificación del `ACEP` releyendo en IW33 y sin tocar el Drive si falla; helper `_buscar_control` (por nombre de control, no por path de subpantalla).
- **Bug de raíz del Caso C arreglado**: el ARME hereda el campo clasif. de Emplaz. (`ILOA-EQFNR`) de su ARRE; si la ARRE es de un mes viejo nace vacío y SAP rechaza el Grabar con *"Campo clasificación (solapa emplazamiento) obligatorio."*, dejando la orden sin número — lo que el flujo reportaba como "falso positivo IW36". Fix `_asegurar_emplazamiento` (llena solo si está vacío) + se loguea el mensaje real de SAP. Antes de reintentar se confirmó con IW38 (por fecha de creación; la consulta por orden superior NO sirve) que no había ARME huérfano.
- **Producción: 3/3 OK** — filas 485 (ARME 408333153) y 486 (408333155) por Caso D, y 472 → ARME **408353750**; los 3 verificados en `ACEP`. Dry-run final 0 pendientes con estructura OK. SAP en S000.
- Ver `docs/sesiones/sesion-38_2026-07-27.md`.

### Sesión 32 — 29/06/2026
**Revisión completa + corrida manual de puntuales (2ª del día) — 2 órdenes + 2 cancelados**
- Preflight OK (GVILLAVERDE, SESSION_MANAGER); reset al menú al primer intento.
- **Puntuales: 2/2 OK** (ambos ARME ≠ orden, parche INGRP ARS→ARP): S00746043/26→408341924/925 (fila 374), S00748429/26→408341926/928 (filas 375/376/377, multi-posición = 1 orden + 1 ARME).
- **Cancelar denegados: 2/2 OK** verificados CANC: S00744162/26 (372), S00743703/26 (373); ambos con parche INGRP.
- Reset final → SAP en S000 para el keep-alive. **Total del día (con sesión 31): 2 órdenes + 6 cancelados.**
- Ver `docs/sesiones/archivo/sesion-32_2026-06-29.md`.

### Sesión 31 — 29/06/2026
**Corrida manual de puntuales (la programada de las 13:00 no corrió: compu apagada) + fix cancelar denegados para avisos desincronizados**
- Preflight OK (GVILLAVERDE, ZAVISOSFULL); reset al menú al primer intento.
- **Puntuales: 0 INIC pendientes** (estructura del Excel verificada OK).
- **Cancelar denegados: 4/4 OK** verificados CANC: S00733614/26 (347), S00741925/26 (353, parche INGRP), S00742040/26 (354, parche INGRP), S00741961/26 (352).
- **S00741961/26 falló en la primera vuelta**: estaba en `VERI` en SAP pero `INIC` en el Drive (desincronización). El flujo forzaba PLAN (retroceder VERI→PLAN) → al grabar SAP reabría el popup de status y quedaba pegado en VERI. La verificación post-grabado lo atrapó (Drive intacto). Resuelto yendo directo VERI→CANC + marcando CANC en el popup post-grabado.
- **Fix incorporado a `_cancelar_denegados.py`** para futuras corridas programadas: (1) sólo hace PLAN si el aviso arranca en INIC; si ya está avanzado va directo a CANC; (2) nuevo helper `_seleccionar_status_en_popup` re-marca CANC si SAP reabre el diálogo de status al grabar. `py_compile` OK + dry-run 0 pendientes.
- **Total del día: 0 órdenes + 4 cancelados.** Ver `docs/sesiones/archivo/sesion-31_2026-06-29.md`.

### Sesión 30 — 25/06/2026
**Revisión completa + corrida manual de TODOS los flujos (incl. Espacios Verdes vecino) + reporte mensual automático**
- Preflight OK (GVILLAVERDE, S000). Dry-run de los 7 flujos: pendientes en puntuales (3), cancelar denegados (2) y Rubro B vecino (8); los otros 4 en 0.
- **Puntuales: 3/3 OK** (todos ARME ≠ orden): S00735781/26→408340695/696 (fila 342), S00736608/26→408340697/698 (347), S00651030/26→408340699/700 (349+350).
- **Cancelar denegados: 2/2 OK** verificados CANC: S00736767/26 (343), S00735971/26 (344).
- **Rubro B: Espacios Verdes (vecino): 7 OK** (11015→4702017/018, 10861→…019/020, 10949→…021/022, 10860→…023/024, 10881→…025/026, 10952→…027/028, 4825→…029/030). El ppto **4848** (fila 236) ya tenía orden `4701727` → el orquestador paró por "modo seguro"; se relanzó con `--continue-on-error` y cargó los 6 restantes (4848 se salteó solo). **Total: 12 órdenes + 2 cancelados.**
- **Pendientes Guido:** (1) actualizar estado del 4848 en el Drive (ya tiene orden); (2) la corrida programada de Rubro B 11:00 falló por *quota 429 de Sheets* → meter back-off. El reporte consolidado subcuenta Rubro B (lee `ultima_corrida.json` de las 11:00 fallida en vez del historial real).
- **Reporte mensual automático (nuevo):** `generar_reporte_mensual.py` reporta UN mes (default = mes anterior; `--mes YYYY-MM`), filtrando todo por fecha (historiales JSON + `arbolado.log` para cancelados/EEVV); NO usa el total del Drive. EEVV se cuenta por IW36 únicos del log (2 formatos). `run_reporte_mensual.bat` + tarea `ArboladoGCBA_ReporteMensual` (día 1 de cada mes 08:00, StartWhenAvailable). Próxima: 1/7/2026 → junio. Probado junio + mayo OK. El `generar_reporte_historico.py` (acumulado) queda en disco sin programar.
- Ver `docs/sesiones/archivo/sesion-30_2026-06-25.md`.

### Sesión 26 — 24/06/2026
**Revisión completa del proyecto + corrida manual de TODOS los flujos**
- Preflight OK (user GVILLAVERDE, S000); SAP ya en el menú por el keep-alive.
- Dry-run de los 6 flujos: pendientes solo en **puntuales (4 avisos)** y **cancelar denegados (8)**. Extracciones / plantaciones normal / aceptar plantaciones / EEVV = 0.
- **`main.py`: 4/4 OK.** Filas 311→408340199/200, 325→408340201/202, 327→408340203/204, 336+337→408340006/205. El 4º aviso (S00729732/26) tuvo un error transitorio en el popup "Abrir orden" pero se recuperó y creó la orden igual; ARME ≠ orden en los 4 (sin falso positivo). Reporte `reporte_2026-06-24.pdf`.
- **`_cancelar_denegados.py`: 8/8 OK** verificados en SAP (CANC): S00724461/26 (314), S00732143/26 (324), S00729224/26 (326), S00731048/26 (328), S00730869/26 (331), S00731164/26 (332), S00728864/26 (333), S00731820/26 (338). Ninguno necesitó el parche INGRP.
- Reset final → SAP en el menú principal para el keep-alive. **Total del día: 4 órdenes nuevas + 8 cancelados.**
- Ver `docs/sesiones/archivo/sesion-26_2026-06-24.md`.

### Sesión 24 — 23/06/2026
**Revisión completa del proyecto + corrida manual de puntuales (la automática de las 17:00 no corrió)**
- Primer `_preflight.py` falló (exit 3): SAP abierto pero **sin sesión activa** (no logueado). Guido logueó a mano; segundo preflight OK (user GVILLAVERDE, tx `ZAVISOSFULL`). `_reset_sap.py` lo sacó al menú al primer intento.
- **`main.py`**: **2 avisos INIC pendientes** (primera carga real de puntuales desde sesión 13). Corrida real **2/2 OK**, ambos con ARME ≠ orden:
  - Fila 306 → S00718783/26 (tilo, 15) → ARRE **408339458** + ARME **408339459**.
  - Fila 319 → S00726119/26 (fresno, 18) → ARRE **408339462** + ARME **408339463**.
  - Ambas con U vacía → auto-rellenada `AR-PP01`; V=`AR-RP02`. Reporte `reporte_2026-06-23.pdf` generado.
- **`_cancelar_denegados.py`**: 1 denegado → **1/1 cancelado y verificado CANC**: S00722327/26 (fila 309, "denegado, no hay invasion"). INGRP ya en ARP (sin parche).
- Reset final → SAP en el menú principal para el keep-alive.
- Ver `docs/sesiones/archivo/sesion-24_2026-06-23.md`.

### Sesión 23 — 19/06/2026
**Revisión completa del proyecto + corrida manual de puntuales (la programada no corrió: compu apagada)**
- La tarea `ArboladoGCBA_Diaria` no se ejecutó hoy (último registro en `scheduler.log` = 18/06 13:14; sin `reporte_2026-06-19.pdf`). La máquina estuvo apagada.
- SAP arrancó en `ZAVISOSFULL` (preflight OK, user GVILLAVERDE); `_reset_sap.py` lo sacó al menú al primer intento.
- **`main.py`**: 0 avisos INIC pendientes (nada que cargar).
- **`_cancelar_denegados.py`**: 2/2 cancelados y verificados en SAP (CANC): S00710949/26 (fila 294), S00710257/26 (fila 295). Ambos con INGRP ya en ARP (sin parche). Drive marcado CANC.
- Reset final → SAP en menú principal para el keep-alive.
- **Observación**: hay 2 procesos `_sap_keepalive.py` corriendo en paralelo (PID 21352 `py.exe` + PID 4472 `Python311`). Redundante pero inofensivo; conviene dejar uno solo.
- Ver `docs/sesiones/archivo/sesion-23_2026-06-19.md`.

### Sesión 22 — 16/06/2026
**Verificación de la corrida automática 13:00 + corrida manual puntuales + reset SAP robusto**
- La tarea `ArboladoGCBA_Diaria` **sí corrió** hoy 13:00 (`LastTaskResult=0`). Puntuales: 0 INIC pendientes (sin reporte PDF). **Cancelados: 3/3 fallaron** con `control could not be found by id` — SAP quedó atascado en `ZAVISOSFULL` y el `_reset_sap.py` del paso 4 (un solo `/n`, sin verificar) no logró sacarlo. El `.bat` reportó exit 0 igual → **fallo silencioso**.
- **Corrida manual de recuperación**: reset (esta vez salió de ZAVISOSFULL OK), `main.py` 0 pendientes, `_cancelar_denegados.py` **3/3 OK verificados CANC** (S00702130/279, S00699539/285, S00700623/288; los 3 con parche INGRP ARS→ARP).
- **5 denegados más** (no 3): Guido vio nuevos denegados cargados en la tarde. Inspección read-only → 5 filas INIC con col O="denegado". Cancelados **5/5 verificados CANC**: S00701931/280, S00703711/282, S00700596/283, S00700880/286, S00698780/287. **Total del día: 8 cancelados.**
- **Fix `_reset_sap.py`**: ahora reintenta 3×, fallback duro `StartTransaction("S000")` cuando `/n` no saca de la transacción (cubre ZAVISOSFULL), descarta popups apilados, **verifica** que quedó en menú y **sale con exit 1** si no (antes siempre 0). Prints en ASCII. Validado `py_compile` + corrida en vivo.
- Pendiente menor: `_cancelar_denegados.py` no propaga exit code != 0 ante errores, así que `_alertar.py` no detecta el fallo de cancelados. Mejora futura: propagar exit code y/o que `run_main.bat` chequee el reset del paso 4.
- Ver `docs/sesiones/archivo/sesion-22_2026-06-16.md`.

### Sesión 21 — 11/06/2026
**EEVV: agrupación por nº de presupuesto — varias filas del mismo presupuesto = UNA sola orden**
- Reportado por Guido: filas 25/26/27 (presupuesto `20.013`, mismo PDF/espacio) quedaron con 3 órdenes distintas (4699269/4699651/4699653) en la corrida de sesión 15. Debe ser una sola.
- Causa: `main_eevv.py` procesaba cada fila independiente (sin clustering, a diferencia de puntuales/plantaciones). La solapa EEVV trae el presupuesto dividido en varias filas (un ítem por fila).
- Fix: col **K** ("PRESUPUESTO MANTELECTRIC") + `FilaEEVV.cluster_key()` (agrupa por presupuesto; fallback file_id del PDF; último recurso la propia fila). `main_eevv.py` procesa una fila representante por cluster y escribe el mismo nº de orden en todas las filas del grupo. `--limit` ahora cuenta presupuestos. Validado con `py_compile` + test de `cluster_key`; dry-run en vivo 0 pendientes → cambio forward-looking.
- **Pendiente Guido**: consolidar el único duplicado ya creado — presupuesto `20.013`, filas 25/26/27 → 4699269/4699651/4699653 (quedarse con una, cancelar 2 en SAP). El resto de sesión 15 no comparte presupuesto.
- Ver `docs/sesiones/archivo/sesion-21_2026-06-11.md`.

### Sesión 20 — 11/06/2026
**Falso positivo en cancelación de denegados (puntuales): Drive=CANC pero SAP sin cancelar — fix de raíz + 7 reparados**
- Reportado por Guido (ej. S00673094/26, S00673617/26 — esos 2 estaban OK en SAP). `_cancelar_denegados.cancelar_aviso_sap` **nunca verificaba** que SAP quedara en CANC: `_fijar_status` no señala fallo y la barra post-grabado no se validaba → si la transición o el grabar fallaban, el Drive se marcaba CANC igual. Mismo patrón que el falso positivo de IW36 (sesión 12); el "33/33 OK" de sesión 9 usó el mismo criterio no verificado.
- **`_audit_cancelados_sap.py`** (nuevo, read-only): abre cada fila Drive=CANC en IW22 y relee el estado real. Sobre 16 filas CANC: **9 OK + 7 FALSOS POSITIVOS** (INIC en SAP): S00673519, S00688175, S00686633, S00686558, S00691847, S00691444, S00693722.
- **Fix de raíz en `_cancelar_denegados.py`**: (1) verificación post-grabado (`_verificar_cancelado_en_sap` reabre y relee ASTXT; si no es CANC lanza → no se marca el Drive); (2) manejo de popups tras Grabar + dump; (3) **parche INGRP→ARP** (`_forzar_grupo_planif_puntual`) — el grabar de los más tercos abría *"Las Prestaciones no corresponden al Grp. Planif seleccionado"* (anomalía SUACI `INGRP=ARS`, sesión 13) y no commiteaba el CANC.
- **`_recancelar_falsos_positivos.py`** (nuevo, puntual hardcodeado): re-canceló los 7 reusando el flujo verificado. **7/7 confirmados en SAP** (266 necesitó el parche INGRP; 268/271 OK al reintentar).
- Verificación final: **16/16 CANC en SAP, 0 falsos positivos.** Drive↔SAP consistentes.
- Ver `docs/sesiones/archivo/sesion-20_2026-06-11.md`.

### Sesión 19 — 11/06/2026
**Corrida masiva EXTRACCIONES junio (8/10 OK) + fix defensivo de escritura al Drive + auditoría completa de junio**
- **Fix de robustez**: se portó la defensa anti-desfase de filas de la sesión 18 (`localizar_filas_para_escribir`) al flujo de extracciones, que se había quedado sin ella (se creó en sesión 17, la misma mañana del incidente). Nuevos `_primer_aviso` + `_localizar_fila_para_escribir` en `extracciones_drive.py`; `escribir_resultado` reubica por (col B == aviso AND col E ∈ {INIC,PROG}) antes de escribir y lanza `RuntimeError` si no puede ubicar con seguridad. Adaptado a "una fila = una orden" (sin clustering por aviso).
- **Corrida masiva** (`py main_extracciones.py`, ~18 min): **8/10 OK**.
  - Cargadas: filas 73→408335138/139, 75→408335140/141, 79→408335142/143, 81→408335146/147, 82→408335148/149, 83→408335152/153, 84→408335154/155, 86→408335157/159.
  - **2 abortadas limpio** (SAP no se tocó, siguen INIC): **fila 34** (S00582680/26, aviso ya OPER en SAP) y **fila 40** (S00581948/26, criticidad SAP=`Alto` vs Drive=`Extremo`, combo read-only; es emergencia SOS). Ambas = desincronización Drive↔SAP, necesitan a Guido.
- **Auditoría completa de junio** (19 filas): 15 OPER (hechas), 4 INIC (34/40 bloqueadas; **85 y 91 incompletas** — Ale no cargó especie/DAP/altura/criticidad, y la 91 tiene col B="sos" sin aviso válido). No quedó ninguna fila cargable sin procesar.
- Pendiente técnico no bloqueante: wirear `skip_extracciones.txt` en el main + commitear el flujo (sigue sin versionar en git).
- Ver `docs/sesiones/archivo/sesion-19_2026-06-11.md`.

### Sesión 17 — 10–11/06/2026
**Flujo EXTRACCIONES codeado + calibrado + primera carga real OK (ARRE 408334934 + ARME 408334935)**

### Día 11/06/2026 — calibración y primera carga real
- Guido avisó que la fila 78 (aviso S00647762/26, criticidad `Bajo`) era el primer caso real probable.
- **Calibración de la solapa Criticidad en IW22** con `_abrir_aviso_para_calibrar.py` + `_dump_criticidad_v2.py`: tab path `tabsTAB_GROUP_10/tabp10\TAB09`, combo `cmbQMEL-ZZRIESGO`, keys literales `'Riesgo Bajo'`/`'Riesgo Medio'`/`'Riesgo Alto'`/`'Riesgo Extremo'` (NO numéricos como había asumido). IDs documentados en `docs/ids-sap-calibrados.md`.
- **Bug nuevo + fix**: una vez que el aviso pasa a VERI con criticidad cargada, SAP marca el combo en **read-only**. Si se intenta reescribir el mismo valor tira `'The property is readonly'`. Fix: `_setear_criticidad` lee el valor actual ANTES de escribir y, si coincide con el esperado (comparación case-insensitive porque SAP devuelve el display en MAYÚSCULAS para campos read-only), considera el paso idempotente y sigue.
- **Bug cosmético**: logs con flecha `→` rompían la consola Windows cp1252 (`UnicodeEncodeError`). Reemplazado por `->`.
- **Primera carga real OK** (fila 78): ARRE **408334934** (título `CABRERA, JOSE A. 4741`) + ARME **408334935** (título `CABRERA, JOSE A. 4741 EXT`) creados en SAP y volcados al Drive (C/D/E=OPER). Duración ~2:50 min.
- Quedan 10 filas elegibles más (34, 40, 73, 75, 79, 81, 82, 83, 84, 86) esperando OK de Guido para corrida masiva.

### Día 10/06/2026 — codeo del flujo
- Videollamada con Guido confirmando que el flujo de la solapa `EXTRACCIONES` se carga **igual que corte de raíz**, con estos deltas:
  - Filtro Drive: col **Z** = mes en curso (string "mes planificada <mes>"), col **E** ∈ {INIC, PROG}, col **L** ≠ `denegado`/`cancelado` (se aceptan vacío y `SOS`).
  - **IW22 con aviso** es el camino normal (todas las filas suelen tener aviso); IW31 sin aviso queda implementado pero raro.
  - **Paso NUEVO de Criticidad** en el aviso ANTES de grabar: la solapa Criticidad de IW22 tiene un campo Riesgo **obligatorio**. Valor = col **Q** normalizada (quitar prefijo `muy ` case-insensitive, lowercase → `bajo`/`medio`/`alto`/`extremo`). Si no se setea, SAP rechaza el Grabar con *"El campo de riesgo de la solapa criticidad es obligatorio"*.
  - **Oper una sola fila** con la clave que viene en col **AF** del Drive, duración 1 (no hay AR-RV35/37 ni tipo de corte como corte-raíz).
  - **Ampliación `ARB-DG`** con cols **invertidas** vs corte-raíz: Especie=N, **DAP=O**, **Altura=P** (en corte-raíz era O=Altura, P=DAP).
  - **ARME** con sufijo ` EXT` en el título (el equivalente del ` PPU` de puntuales). Resto idéntico: MT1/ARC/AR-MA-14, EJEC + liberar.
  - **Estado final col E = `OPER`** (igual que corte-raíz y plantaciones).
- **Archivos nuevos** (todos en `C:\Users\GCBA\Desktop\claude\arbolado\`):
  - `docs/flujo-extracciones.md` — spec completa.
  - `extracciones_drive.py`, `sap_extracciones.py`, `main_extracciones.py`, `report_extracciones_pdf.py`.
  - `run_extracciones.bat`, `skip_extracciones.txt`.
  - `_dump_criticidad.py` — auxiliar read-only para calibrar IDs de la solapa Criticidad.
  - CLAUDE.md actualizado con punto 17.
- Sintaxis verificada (`py -m py_compile` OK en los 5 .py nuevos).
- **NO se corrió en producción** — Guido pidió esperar a que Ale cargue la col Z para junio. No hay tarea programada en Task Scheduler todavía.
- **Pendientes bloqueantes** (ver `proximos-pasos.md` sección 11):
  - **Calibración de IDs de la solapa Criticidad de IW22** contra el primer aviso real (los placeholders en `ID_CRITICIDAD_TAB_CANDIDATOS` / `ID_CRITICIDAD_CAMPOS_CANDIDATOS` / `CRITICIDAD_CODIGO_SAP` son tentativos). Mientras no se calibren, `_setear_criticidad` aborta la fila antes del Grabar (no deja avisos a medias).
  - **Probar el flujo end-to-end** con el primer aviso real cuando aparezca: dry-run primero, después `--no-guardar-sap` para ver el armado, después un `--fila N` real con `--limit 1`, y recién ahí corrida completa.
  - ~~Cuando aparezcan denegados en EXTRACCIONES, clonar `_cancelar_denegados.py` → `_cancelar_denegados_extracciones.py` y wirearlo al `.bat`.~~ **HECHO (sesión 35, 17/07/2026):** `_cancelar_denegados_extracciones.py` creado + wireado como paso 4 de `run_extracciones.bat`; corrida masiva 18/18 avisos cancelados. NO fuerza grupo planif a ARP (extracciones no lo necesita).
  - Crear tarea `ArboladoGCBA_Extracciones_Diaria` en Task Scheduler (slot horario por elegir en cronograma `demo`/`SAP`) **solo después** de que Guido autorice arrancar producción.
- Ver `docs/sesiones/archivo/sesion-17_2026-06-10.md`.

### Sesión 16 — 09/06/2026
**Infra (scheduler 16:00 + keep-alive + cronograma Sheet) + flujo "cambiar prestación a extracciones" calibrado parcialmente**
- 3/3 cancelados de denegados con `_cancelar_denegados.py` (~1:37 min): S00675558, S00679103, S00679309.
- **Scheduler de plantaciones**: tarea `ArboladoGCBA_Plantaciones_Diaria` Lun-Vie 16:00 ART registrada con `Register-ScheduledTask`. Wrapper nuevo `run_plantaciones.bat` (preflight + reset SAP + main_plantaciones.py + alerta).
- **Keep-alive SAP** (`_sap_keepalive.py`): loop infinito que cada 7 min hace `sendVKey 0` (Enter inofensivo) si SAP está en menú principal o en transacción whitelisteada (`ZAVISOSFULL`). Si está en cualquier otra pantalla NO toca nada — defensa para no pisar corridas. Resuelve el problema de `WSAECONNRESET` por inactividad. Arranque automático via shortcut en carpeta Startup de Windows (`Register-ScheduledTask -AtLogon` falló por permisos elevados; el shortcut hace lo mismo sin requerir admin). Poll rápido de 60s mientras SAP no está abierto.
- **Cronograma en Google Sheet** (`demo`, solapa `SAP`, ID `1uJpFrkMZOtKkhruo-HidNpOfEoDOYxiN4xQcyt1eXwk`): slots cada 15 min con código de colores (rojo=ocupado, amarillo=buffer, verde=libre). Script `_actualizar_cronograma_sheet.py` con lista editable de corridas. Es la fuente de verdad compartida del scheduler.
- **Flujo "cambiar prestación a extracciones" — calibración parcial**: el usuario pidió un script que reemplaza el código de prestación `6.06 → 6.11` en la pestaña Prestaciones del aviso (distinto al flujo de campaña, que solo cambia el INGRP de la cabecera). `_dump_prestaciones.py` (nuevo) hizo dump read-only del tab Prestaciones del aviso S00662271/26 (fila 239). IDs calibrados: tab `TAB11 = ' Prestaciones'`, tabla `tblSAPLIQS0MASSNAHMEN_VIEWER`, columnas Grupo/Código/Texto. Se postergó el codeo porque la condición de col O del aviso 239 cambió a "Aceptado" mientras armábamos — el caso se procesa como puntual normal. Cuando aparezca el primer caso real con col O = "cambiar prestacion a extracciones", codear `_cambiar_prestacion_a_extracciones.py` clonando `_campana_a_poda.py`.
- Ver `docs/sesiones/archivo/sesion-16_2026-06-09.md`.

### Sesión 15 — 08/06/2026
**Flujo EEVV end-to-end + 8 órdenes cargadas + tarea programada 14:30**
- Construcción completa del **flujo EEVV** (solapa `EEVV` del Drive, presupuestos Mantelectric sobre arbolado dentro de espacios verdes). Archivos dedicados: `eevv_drive.py`, `main_eevv.py`, `cargar_caso_eevv.vbs`, `_iw36_solo_eevv.py`, `run_eevv.bat`, `skip_eevv.txt`, `docs/flujo-eevv.md`.
- Guido dijo "todo idéntico a espacios verdes" pero **NO** lo era: en EEVV SAP rechaza el Save de IW31 hasta que el PDF esté anexo. Popup informativo "Es obligatorio adjuntar archivo" embebe el adjunto dentro de IW31, NO usa IW32 separado. Por eso terminó siendo un VBS dedicado (no se pudo reusar `cargar_caso.vbs` del proyecto vecino).
- 8 bugs descubiertos y arreglados en producción (ver sesión 15 doc):
  - Popup informativo bloqueante post-Save.
  - Loop infinito por match sin tildes ("información" vs "informacion") cerrando el diálogo equivocado.
  - `wnd[1].Text` devolvía título del padre, no del popup — fix con `WndConCampo()`.
  - Popup nativo Windows "Permitir" colgaba 10 min — fix: bajar PDF a `espacios verdes\` que ya tiene regla SAP.
  - Popup "¿Está seguro asignar archivo?" no responde a `.press` cuando SAP no tiene foco SO — fix: 6 estrategias con SENDKEYS primero + `AppActivate` con reintentos.
  - Post-Save deja SAP en pantalla rara sin `okcd` — fix: `session.StartTransaction` en `Ir(tcode)`.
  - `extraer_claves` no parsea claves de algunos PDFs (datos en una sola celda) — fix: fallback con regex sobre texto plano.
  - PDFs sin permiso para service account → nueva excepción `PDFNoAccesible` que saltea sin abortar.
- **Resultado**: 8/8 filas cargadas (24, 25, 26, 27, 28, 29, 30, 45). 0 errores reales. Órdenes IW36: 4699269, 4699651, 4699653, 4699655, 4699657, 4699659, 4699721, 4699723.
- **Scheduler**: tarea `ArboladoGCBA_EEVV_Diaria` registrada Lun-Vie 14:30 ART. Wrapper `run_eevv.bat` con preflight + reset + main_eevv + alertar (mismo patrón que plantaciones).
- Ver `docs/sesiones/archivo/sesion-15_2026-06-08.md`.

### Sesión 14 — 05/06/2026
**Flujo PLANTACIONES end-to-end: 3 sub-casos + corrida masiva 30 órdenes + clustering**
- Construcción completa del **flujo de plantaciones** (apertura/cierre de plantera) en archivos separados de puntuales: `plantaciones_client.py`, `sap_plantaciones.py`, `main_plantaciones.py`, `report_plantaciones_pdf.py`, `skip_plantaciones.txt`, `docs/flujo-plantaciones.md`, `_inspect_orden_plantaciones.py`.
- Constantes calibradas (Cl.actv.PM=MT1, Grupo plan ARRE=AR1, ARME=ARC, Ubic. téc.=B-VP, sin Ampliación, estado final=OPER) y validadas contra la orden 408332999 que Guido había cargado a mano.
- 3 sub-casos cubiertos: A (IW31 sin aviso), B (IW22 con aviso, sin parche INGRP defensivo — no apareció), C (solo IW36 sobre orden existente).
- **Bug 1**: IDs de IW31 errados → `ctxtAUFPAR-PM_AUFART` para clase orden, `subOBJECT:SAPLCOIH:7100/ctxtCAUFVD-TPLNR` para ubic. técnica.
- **Bug 2**: Drive bloqueado por protección de rango sobre cols D/E/F → Guido habilitó la service account en la regla.
- **Bug 3**: filas que comparten orden (manzana CABRERA filas 461–465) — el script las procesó independientes y SAP rechazó 4 como falso positivo de IW36. **Fix**: agrupación por clusters en `main_plantaciones.py` (Caso A = fila aislada, Caso B = por aviso, Caso C = por orden ARRE).
- **Resultado**: 30/30 filas procesadas (3 pruebas + 27 corrida masiva — las 4 de CABRERA rellenadas a mano post-fix). 0 errores reales.
- Fila 486 (`11 DE SEPTIEMBRE 1888 1399`, aviso `S00465020/26`) queda pendiente porque col L y claves Oper. vienen vacías — Guido decide si carga a mano o completa el Drive.
- Ver `docs/sesiones/archivo/sesion-14_2026-06-05.md`.

### Sesión 13 — 05/06/2026
**Anomalía nueva: SUACI envía avisos con `INGRP=ARS` (no ARP) + parche defensivo + 5 órdenes + 3 cancelados**
- Primera corrida del día (`main.py`): 0/5 OK. Síntoma de sesión 11 (sbar `'Antes de crear la orden debe guardar el aviso'`) pero el `_reset_a_menu_principal` ya estaba activo → no era residuo.
- `_repro_fallo.py` editado (saltea status si ya está en VERI + dumpea `wnd[1]`): el popup real aparece **después del guardado del aviso**, no después del XICON_ORDER. Texto: `'Las Prestaciones no corresponden al Grp. Planif seleccionado'` + tabla con prestación `6.06 = ARBOL: PODA DE RAMAS INTEGRAL Y DESPEJES`.
- `_check_grp_planif.py` (nuevo, read-only sobre IW23): los 5 nuevos vienen con `INGRP=ARS`; 13/14 históricos OK son `ARP`, 1/14 es `AR1` (residuo viejo), 0/14 son `ARS`. Conclusión: anomalía pura del lado de SUACI.
- Verificado con `git diff`: `sap_client.py` no cambió desde el último commit estable → no es mezcla con `_campana_a_poda.py`.
- **Parche** en `sap_client.py`: `_forzar_grupo_planif_puntual(session)` lee `VIQMEL-INGRP` y si != `ARP` lo reescribe; se invoca en `procesar_iw22` antes de avanzar status. Defensivo (solo actúa cuando hay anomalía).
- **Test con un aviso** (S00673518/26): parche disparó (`'ARS' -> 'ARP'`), flujo completo OK → orden **408333000** + ARME **408333001**.
- **Corrida con los 4 restantes**: 4/4 OK. Órdenes nuevas del día: 408333000/001, 408333003/005, 408333009/010, 408333014/016, 408333018/019.
- **Cancelados**: 3/3 OK en <1 min (S00673617, S00673519, S00673094).
- **Pendiente Guido**: confirmar que `ARP` es siempre correcto para puntuales y entender por qué los 5 nuevos vinieron con ARS desde SUACI. Mensaje preparado.
- Ver `docs/sesiones/archivo/sesion-13_2026-06-05.md`.

### Sesión 12 — 04/06/2026
**Corrida diaria + bug nuevo: ARME falso positivo cuando IW36 no abre**
- `main.py`: 3 INIC procesados; 2 OK reales (S00667081→408332213/215, S00668501→408332216/217) y 1 **falso positivo** (S00668849→408332218 + "ARME" 408332218 — IW36 falló entero pero `procesar_iw36` devolvió el nº de la orden y `main.py` lo aceptó).
- Recuperación: Drive fila 244 revertida a mano; `_reparar_avisos.py` editado con el caso (S00668849, 408332218) → ARME real **408332280** creado y Drive escrito OK.
- Cancelados: 1/1 OK (S00666638).
- **Bug pendiente**: reforzar validación en `main.py` o `procesar_iw36` para detectar `numero_arme == numero_orden` (el parche de sesión 10 solo cubre string vacío). Ver `docs/sesiones/archivo/sesion-12_2026-06-04.md`.

### Sesión 11 — 03/06/2026
**Regla U/V por defecto + 3 órdenes nuevas + diagnóstico del bug del XICON_ORDER (era residuo de pruebas)**
- **Regla U/V por defecto** confirmada por Guido por WhatsApp e implementada en `drive_client.py` (constantes `DEFAULT_U` y `DEFAULT_V_POR_CONDICION`):
  - U siempre = `AR-PP01`.
  - V según condición: `aceptado` → `AR-RP01`, `segunda posicion` → `AR-RP02`, `tercera posicion` → `AR-RP03`, `denegado/otras` → `AR-RP01`.
  - Auto-rellenado en memoria al leer cada fila; NO toca el Drive; loguea con `[INFO]` por trazabilidad.
- **Primera corrida del día (15:50)**: 0/2 OK. Mismo síntoma que la sesión 10 (popup AUART no aparece tras `btnXICON_ORDER`). Drive intacto.
- **Diagnóstico**: agregado logging de `sbar` (mensaje SAP) y `wnd[1]` antes/después del click en `btnXICON_ORDER`. Con `_repro_fallo.py` se vio que cuando el aviso no quedó guardado, SAP responde `'Antes de crear la orden debe guardar el aviso'` en la barra de estado y no abre el popup.
- **Segunda corrida (18:11–18:19)**: **3/3 OK** sobre los mismos avisos + uno nuevo que llegó mientras tanto:
  - S00661869/26 → orden **408331581** + ARME **408331582**.
  - S00664996/26 → orden **408331583** + ARME **408331584**.
  - S00663344/26 (nuevo, llegó con U/V vacíos → auto-rellenado disparado OK) → orden **408331585** + ARME **408331586**.
- **Hipótesis del fallo histórico (sesión 10 + primera de hoy)**: los avisos quedaban en estado residual por pruebas/intentos previos del mismo día (status u otra cosa no commiteada), y eso bloqueaba la siguiente creación de orden. Al reintentar más tarde, con el estado limpio, anduvo.
- Bug encoding cp1252 en logger (`→`) → reemplazado por `->` en `drive_client.py`.
- 0 cancelados pendientes.
- Scripts auxiliares nuevos del día: `_diff_aviso.py` (dumpea estructura del aviso en IW23 a archivo, sirve para diffear), `_repro_fallo.py` (reproduce flujo IW22 y dumpea estado tras cada paso).
- **Defensa preventiva en `sap_client.py`**: nuevo helper `_reset_a_menu_principal()` que se invoca al inicio de `procesar_iw22`. Manda `/n` + descarta popup `'Datos no grabados'`. Cada aviso arranca con SAP limpio sin importar el estado residual del aviso anterior. Elimina la clase de bugs "aviso N falla por culpa del N-1" que ya pasó en sesión 10 y en la primera corrida de hoy.
- **Corrida de cancelados al cierre del día**: 7/7 OK en 3 min (S00663280, S00663818, S00663155, S00664087, S00663236, S00663931, S00664003). Llegaron durante el día — a la mañana eran 0 pendientes.
- **Total del día**: 3 órdenes nuevas (408331581/582, 408331583/584, 408331585/586) + 7 avisos cancelados.

### Sesión 10 — 02/06/2026
**Tarea programada Lun-Vie 13:00 + incidente Drive + parche defensivo + 3 avisos pendientes**
- Creada tarea programada `ArboladoGCBA_Diaria` (Lun-Vie 13:00 ART) con `Register-ScheduledTask` (`StartWhenAvailable`, batería permitida, etc.).
- **Incidente**: a las 13:06 la tarea corrió, SAP no estaba en estado limpio (3 avisos fallaron en "crear orden ARRE"). El script tenía un **bug**: interpretaba string vacío como OK y **escribió `C='' D='' E=PROG`** al Drive en 3 filas. Revertido a mano.
- **Parche** en `main.py`: ahora si `numero_orden` o `numero_arme` vienen vacíos, **aborta sin tocar Drive** y lo loguea como error. Verificado: segundo reintento falló igual en SAP pero el Drive quedó intacto.
- **Lecciones aprendidas — NO ASUMIR**:
  - "SUACI" no diferencia nada: TODOS los avisos puntuales vienen vía SUACI (confirmado por Guido).
  - Status sistema `MEAB MEAB` es normal en todos los avisos — no es un bloqueo.
  - Antes de proponer un diagnóstico: comparar contra un aviso que cargó OK antes.
- **3 avisos pendientes de investigar** (en skip, causa real desconocida): S00658277/26, S00661104/26, S00658224/26. Falla puntual: popup `wnd[1]` con `ctxtRIWO00-AUART` no aparece al clickear `btnXICON_ORDER`.
- Tarea programada **deshabilitada** al cierre del día hasta destrabar.
- Ver `docs/sesiones/archivo/sesion-10_2026-06-02.md`.

### Sesión 9 — 01/06/2026
**Nuevo script `_cancelar_denegados.py` — flujo de avisos denegados completo y corrido en producción**
- Videollamada con Guido: explicó el flujo para avisos denegados. Es diferente al flujo principal: no se crea orden ARRE ni ARME. En cambio, se cancela el aviso en IW22 (texto largo + estados PLAN→CANC) y se marca col E = CANC en el Drive.
- Creado `_cancelar_denegados.py`: script auxiliar con `--dry-run`, `--limit`, `--aviso`. Filtra col E=INIC y col O que empiece con "denegado" o "cancelado". Reutiliza helpers de `sap_client.py` y `drive_client.py`.
- **Calibraciones nuevas**:
  - Botón "Texto largo" en IW22: `btnQMICON-LTMELD` (al lado del campo título).
  - Editor clásico de líneas: `tblSAPLSTXXEDITAREA`, columna texto = `txtRSTXT-TXLINE[2,N]`.
  - Menú "Pasar a > Cambiar editor": `mbar/menu[2]/menu[2]`.
- **Trampa crítica**: SAP abre el editor de texto largo en modo **Word** por defecto, que la SAP Scripting API NO puede manipular. El script **alterna automáticamente** al editor de líneas vía menú cada vez que entra (el cambio no es persistente entre aperturas).
- **Resultado**: **33/33 avisos denegados cancelados OK** (1 prueba + 32 en corrida masiva de 16 min, ~32s/aviso). 0 errores.
- Actualizados: `docs/proximos-pasos.md` (6h), `docs/ids-sap-calibrados.md`, `docs/transcripcion-videollamada-guido.md`, `docs/sesiones/archivo/sesion-09_2026-06-01.md`, `CLAUDE.md`.

### Sesión 8 — 30/05/2026
**Corrida masiva 118 avisos + bug filtro tildes + reparación de 35 órdenes incompletas**
- **Corrida masiva**: 116/118 OK (4h 02min, ~3:30 min/aviso). Los 2 fallidos = mismo caso de "aviso ya tiene orden ARRE creada" (al skip).
- **Bug crítico descubierto**: `ESTADOS_VALIDOS` tenía `"segunda posición"`/`"tercera posición"` con tilde pero el Drive las tiene sin tilde. Las filas multi-posición se descartaban silenciosamente. Fix con `_normalizar()` (quita tildes + lower + colapsa espacios).
- **Daño colateral**: 35 órdenes ARRE quedaron con menos posiciones de las que el aviso tenía (porque el "aceptado" sí se cargaba pero la "segunda/tercera posicion" se descartaba). Auditadas con `_audit_incompletas.py`.
- **Script `_completar_ordenes.py`** (separado del flujo principal): abre cada orden en IW32, agrega las filas U/V faltantes + Ampliación, guarda. Bug del contador (timing en IW32) detectado y arreglado tras dañar 408327409 en la primera prueba. Esa orden se reparó después con `_reparar_408327409.py`. Las 33 restantes completadas OK en 13 min.
- **Reparación de avisos con orden previa**: 3 avisos del skip tenían orden ARRE pero sin ARME. `_reparar_avisos.py` los proceso. Solo 1 de 3 (S00467539→408312817+408327362) anduvo; los otros 2 SAP no permite guardar el ARME por algún campo obligatorio.
- **Total del día**: 117 órdenes ARRE+ARME cargadas en producción, 35 órdenes multi-posición completadas, 4 avisos al skip para Guido.
- Popup "Un script está intentando acceder a SAP GUI" desactivado en SAP > Opciones > Accesibilidad e Scripting > Scripting.

### Sesión 7 — 29/05/2026
**Primeras corridas masivas (2 × 10) + reporte PDF diario + skip list**
- **Limpieza**: removidos `_dump_arbol` de Ampliación/Emplazamiento y función muerta `_fijar_status_arme` en `sap_client.py`.
- **Nuevo flag `--limit N`** en `main.py` para lotes acotados.
- **Reporte PDF por día** (`report_pdf.py` con `fpdf2`): genera/actualiza `reportes/reporte_YYYY-MM-DD.pdf`. Cada corrida del mismo día se agrega como sección al mismo PDF. Persistencia en `reportes/historial_YYYY-MM-DD.json` para poder regenerar.
- **Skip list** (`skip_avisos.txt`): archivo persistente con avisos a saltear (uno por línea, soporta `#` para comentarios). `main.py` lo lee al inicio.
- **Corrida #1 (lote 10)** — 22:05–22:36: 7 OK / 3 error. Órdenes: 408327520/527/535/546/556/573/580 con sus ARMEs.
- **Corrida #2 (lote 10)** — 23:13–23:37: 7 OK / 3 error (los mismos 3 — confirmó el problema). Órdenes: 408327459/641/643/645/647/649/651 con sus ARMEs.
- Los 3 fallidos (S00449390, S00467539, S00471024) van a `skip_avisos.txt` hasta que Guido los repare en SAP.
- **Pregunta abierta para Guido**: la transcripción dice que los avisos siempre vienen INIC, pero estos 3 están en otro estado en SAP. ¿Es desincronización Drive↔SAP? ¿Querés que el script los maneje (skip / forzar)?
- Estado actual del Drive: **121 avisos INIC restantes** (128 menos 7 cargados en corrida #2 y descontando los 3 del skip; corrida #1 ya estaba descontada).

### Sesión 6 — 29/05/2026
**Flujo end-to-end 100% completo + liberación del ARME calibrada**
- Aplicadas respuestas de Guido: Duración va en `DAUNO[13]` (no Trabajo `ARBEI[10]`); popup "Tomar texto estándar" = **Sí** (`btnSPOP-OPTION1`); valores del ARME (PPU/ARC/AR-MA-14) confirmados; emplazamiento `ILOA-EQFNR`+`MM/AAAA` OK; **sin entorno QA** (todo en producción).
- **Liberación del ARME calibrada:** F8 daba "virtual key not enabled". Encontrado el menú `mbar/menu[0]/menu[9]/menu[1]` (Orden > Liberar). `procesar_iw36` ahora usa el menú.
- 3 corridas end-to-end exitosas: 408327421/408327422 (S00613650), 408327423/408327424 (S00615569), **408327425/408327426 (S00617678) → ARME con `LIB` confirmado por Guido**.
- Estado: **listo para scheduler**. Ver `docs/sesiones/archivo/sesion-06_2026-05-29.md`.

### Sesión 5 — 29/05/2026
**IW22 completo de punta a punta + IW36 calibrado**
- **Hito:** IW22 corrió COMPLETO sin cortarse (orden `408327222`): aviso→estados→orden→fechas→Oper(claves U/V)→Ampliación→Emplazamiento→VERI/PROG→guardar.
- Causa raíz del bloqueo de Oper.: "Fecha en el pasado" es warning de barra de estado (consume 1 Enter; reconfirmar con otro). Fix `_confirmar_advertencias` + reintento del Select de Oper.
- Popup "Tomar texto estándar": botones `btnSPOP-OPTION1/2/CAN`; se elige "No" (confirmar con Guido).
- Ampliación: hay que MARCAR la fila (`getAbsoluteRow(idx).Selected=True`), no solo foco; luego `btnBTN_VGD5`.
- Emplazamiento: campo MM/AAAA = `ILOA-EQFNR` ("Campo clasif.").
- Estados de la orden: `btnBUTTON_STATUS` abre pantalla completa "Modificar status" con radios `radJ_STMAINT-ANWS[0,fila]` (NO popup). Reescrito `_fijar_status_orden`.
- Navegación de pestañas agnóstica al nivel (`_seleccionar_tab` prueba 1100/1107).
- IW36 calibrado: acceso (`ctxtAUFPAR-PM_AUFART`, `ctxtCAUFVD-MAUFNR`, `ctxtRC62C-REFNR`) + detalle (misma estructura SAPLCOIH que la orden; reusa KTEXT/ILART/INGPR/VAPLZ y `_fijar_status_orden`).
- **Pendiente:** aviso INIC fresco para validación limpia (el de prueba quedó usado/flaky); probar IW36 con guardado real (crea ARME en producción); confirmar con Guido los defaults. Ver `docs/sesiones/archivo/sesion-05_2026-05-29.md`.

### Sesión 4 — 29/05/2026
**Calibración Ampliación/Emplazamiento/estados orden + primer test end-to-end IW22**
- Extraídos IDs reales de los dumps (`_amp_dump.txt`, `_oper_dump.txt`, `_orden_dump.txt`) y aplicados a `sap_client.py`:
  - Botón Status de la ORDEN = `btnBUTTON_STATUS` (NO `btnANWENDERSTATUS`, que es el del aviso). Niveles 1100 (`subSUB_KOPF:SAPLCOIH:1102`) y 1107 (`...:1108`).
  - Botón Ampliación de la pestaña Oper. = `btnBTN_VGD5`.
  - Emplazamiento NO es por operación: es la pestaña `tabpILOA` de la orden, se hace UNA vez por orden.
  - Nº de orden = campo `txtCAUFVD-AUFNR` (leer ANTES de guardar; temporal `%00000000001`).
- Cambios de código: `_fijar_status_orden`, `_seleccionar_fila_oper`, `_abrir_ampliacion`, `_abrir_emplazamiento`, `_procesar_ampliacion_emplazamiento`, lectura del nº de orden, Enter+descarte de popup en `_completar_campos_orden`, `_descartar_popup_cambios` en `_ir_a_transaccion`.
- `sap_inspector.py` ahora **escribe el dump a archivo** (la consola se cerraba sin poder copiar). Uso: `py sap_inspector.py _salida.txt`.
- **Primer test `py main.py --aviso S00449390/26`**: Datos cab. quedó OK (título PPU, Cl.actv PM, fechas 01–31.05.2026, aviso vinculado). **Falló al escribir en tabla Oper.** (`control could not be found by id`): la pestaña Oper. no estaba activa porque faltaba validar Datos cab. con Enter → corregido (sin reprobar). Cayeron en cascada Ampliación/Emplaz/estados/lectura nº orden.
- **IW36 sin calibrar**: `StartTransaction("IW36")` abre "Crear Suborden: Acceso" con campos distintos a los del código (`ctxtCOIAB-*` no existen). Pendiente correr `py sap_inspector.py _iw36_dump.txt` en esa pantalla y reescribir `procesar_iw36`.

### Sesión 1 — 28/05/2026
**Relevamiento completo del proceso + documentación**
- Videollamada de relevamiento con el cliente (Guido), transcripción completa analizada
- Mapeadas todas las columnas del Drive y su función
- Documentado el flujo completo IW22 + IW36 con todos los valores de campos SAP
- Resueltas 7 preguntas al cliente sobre estados SAP, formatos, múltiples posiciones
- Generado PDF para aprobación del cliente (`Plan_Automatizacion_Arbolado_Puntuales.pdf`)
- Generado documento técnico exportable (`Flujo_Completo_Arbolado_Puntuales.pdf` y `.md`)
- Creada estructura de docs del proyecto

### Sesión 3 — 29/05/2026
**Fix bug main.py + primer testing en vivo contra SAP de producción**
- Corregido bug: `procesar_iw22` retorna tupla `(numero_orden, titulo_con_ppu)` pero `main.py` la asignaba a una sola variable
- Fix: `numero_orden, titulo_con_ppu = procesar_iw22(aviso)` + eliminada línea que pisaba el título con valor hardcodeado
- Creados helpers `sap_inspector.py` (vuelca IDs de la pantalla actual) y `sap_calibrar.py` (navega a un checkpoint y vuelca IDs)
- Mapeados IDs reales del menú IW22: guardar = `mbar/menu[0]/menu[7]`; menú Orden>Crear>Directo = `mbar/menu[0]/menu[10]/menu[0]/menu[0]`
- **Hallazgo clave**: crear la orden con el MENÚ Orden>Crear>Directo dispara la lógica "Asignar orden" y falla con "Defecto en insp.status". La forma correcta es el ÍCONO al lado del campo Orden: `wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/btnXICON_ORDER`. Código ya corregido para usar el ícono.
- **Hallazgo**: un solo Enter alcanza para entrar al detalle del aviso (el script hacía 2). Corregido.
- **DESTRABADO (respuesta de Guido)**: el aviso debe avanzar de estado **INIC → PLAN → VERI** antes de crear la orden. Guido además ajustó algo en SAP para que no pida el campo Riesgo (solapa Criticidad). Código actualizado para avanzar estados.
- Creada referencia técnica `docs/ids-sap-calibrados.md` con todos los IDs reales.
- Creado `docs/transcripcion-videollamada-guido.md` (transcripción + aclaraciones posteriores). Agregado a CLAUDE.md como fuente de verdad del proceso.
- **Orden de prueba CREADA en producción** sobre S00449390/26 (con OK del cliente). Calibrados en vivo: popup clase de orden (ARRE/C14-0001), pantalla de orden (Cl.actv PM, fechas), pestaña Oper + tabla de operaciones (KTSCH=clave, ARBEI=duración).
- **Hallazgo**: el nodo `ssubSUB_LEVEL` cambia de número según la pestaña activa (1100 en Datos cab., 1107 en Oper). Para saltar entre pestañas hay que localizar el tabstrip dinámicamente (pendiente en sap_client.py).
- **Ampliación calibrada (campos)**: es una pantalla "Datos de usuario" por operación (botón "Ampliación" inferior, NO la pestaña de cabecera). Especie=`AFVGD-USR00`, Altura Copa/poda=`AFVGD-USR05`, clave campo=`AFVGD-SLWID` (ARB-DG precargado). Código actualizado.
- **Validado en vivo**: la clave U va en la operación 0010 precargada, la V en 0020. Al cargar clave en 0010 aparece popup "Tomar texto estándar" (se eligió "No"; confirmar con Guido la opción correcta).
- **Pendiente de calibrar**: ID del botón "Ampliación" inferior + selección de fila de operación (para abrir Ampliación por script); Emplazamiento (MM/AAAA); estados VERI/PROG de la orden; lectura del nº de orden; IW36 completo.
- La orden de prueba quedó SIN guardar (no se persistió). Para que Guido verifique una orden completa falta terminar emplazamiento + estados + guardar + IW36.

### Sesión 2 — 29/05/2026
**Setup del entorno + código completo + dry-run exitoso + mapeo de IDs SAP**

### Sesión 2 — 29/05/2026
**Setup del entorno + código completo + dry-run exitoso + mapeo de IDs SAP**
- Cliente aprobó el PDF del plan
- Instalado Python 3.11.9 en la compu con SAP (via winget)
- Instaladas todas las dependencias: gspread, google-auth, pyautogui, python-dotenv, pywin32
- Desarrollados los tres módulos: `drive_client.py`, `sap_client.py`, `main.py`
- Creados `requirements.txt` y `.env`
- Configurado Google Drive API: `credentials.json` en carpeta, planilla compartida con service account
- Nombre real de planilla: `Seguimiento Arbolado 2026` / solapa: `PUNTUALES` (ambos con mayúsculas)
- **Dry-run exitoso**: 141 avisos INIC detectados y listados correctamente
- Confirmado SAP GUI Scripting API habilitada con conexión activa
- Reescrito `sap_client.py` completo usando SAP Scripting API (win32com) — sin pyautogui
- Mapeados IDs SAP reales en IW22:
  - Campo aviso (acceso): `wnd[0]/usr/ctxtRIWO00-QMNUM`
  - Título: `wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/subNOTIF_TYPE:SAPLIQS0:1051/txtVIQMEL-QMTXT`
  - Botón status usuario: `wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/btnANWENDERSTATUS`
  - Campo orden generada: `wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/txtVIQMEL-AUFNR`
- ~~Pendiente respuesta de Guido sobre avisos con múltiples números en col B~~ **RESUELTO (29/05/2026)**: Guido vincula los avisos en SAP antes de cargar, así siempre llega un solo número por celda. No hay nada que manejar en el código.
- Pendiente: test con aviso real para calibrar IDs de popups (Crear orden, Oper, Ampliación, Emplazamiento, IW36)

---

## Estado actual

| Área | Estado |
|---|---|
| Relevamiento del proceso | ✅ Completo |
| Documentación del flujo | ✅ Completo |
| PDF para cliente | ✅ Generado |
| Aprobación del cliente | ✅ Aprobado (29/05/2026) |
| Acuerdos económicos | ⏳ Pendiente |
| Python + dependencias instalados | ✅ Listo |
| Google Drive API configurada | ✅ Listo |
| `drive_client.py` | ✅ Escrito y verificado (dry-run OK) |
| `main.py` | ✅ Escrito |
| `sap_client.py` | ✅ Reescrito con SAP Scripting API |
| IDs SAP — pantalla principal IW22 | ✅ Mapeados |
| IDs SAP — orden (Oper, Ampliación, Emplaz, estados, nº orden) | ✅ Calibrados completos (Emplaz=ILOA-EQFNR; estados=pantalla Modificar status con radios) |
| IDs SAP — IW36 | ✅ Calibrados (acceso + detalle + liberación por menú Orden>Liberar) |
| Testing con aviso real | ✅ End-to-end completo: orden 408327425 + ARME 408327426 con `LIB` |
| Primeras corridas masivas (lotes de 10) | ✅ 2 lotes corridos (14 OK reales, 3 problemáticos al skip) |
| Corrida masiva completa (118 avisos) | ✅ 116/118 OK en 4h (sesión 8) |
| Reporte PDF por día (acumula corridas del mismo día) | ✅ `reportes/reporte_YYYY-MM-DD.pdf` |
| Skip list para avisos con problemas conocidos | ✅ `skip_avisos.txt` |
| Fix bug filtro sin tildes en `drive_client.py` | ✅ `_normalizar()` aplicado |
| Reparación de 35 órdenes multi-posición incompletas | ✅ `_completar_ordenes.py` (33/33 OK + 2 reparadas a parte) |
| Clarificar avisos con múltiples números en col B | ✅ Resuelto — Guido los vincula en SAP, siempre llega un número por celda |
| Negrita en cols C y D del Drive (números de orden/ARME) | ✅ Implementado |
| Error handling: saltear aviso con error y continuar, reportar al final | ✅ Implementado |
| Scheduler 8:30 AM | ⏳ Pendiente |
| Validación en producción | ⏳ Pendiente |
| Flujo de cancelación de avisos denegados (`_cancelar_denegados.py`) | ✅ Corrido en producción (33/33 OK, sesión 9) |

---

## Pendientes

| Tarea | Responsable | Estado |
|---|---|---|
| Confirmar acuerdos económicos (setup + mensual) | Jonathan + Cliente | ⏳ Pendiente |
| Avisos con múltiples números en col B | Guido | ✅ Resuelto |
| IW22 completo end-to-end (aviso→orden→Oper→Ampl→Emplaz→estados→guardar→Drive) | Jonathan | ✅ Funciona en avisos frescos |
| Calibrar campo MM/AAAA en pestaña Emplaz. (= `ILOA-EQFNR`) | Jonathan | ✅ Calibrado |
| Calibrar IW36 acceso + detalle | Jonathan | ✅ Calibrado |
| Duración va en `DAUNO[13]` (no Trabajo `ARBEI[10]`) | Jonathan | ✅ Aplicado y verificado por Guido (orden 408327421) |
| Popup "Tomar texto estándar" = Sí | Jonathan | ✅ Aplicado |
| Cl.actv.PM ARME / Gpo.plan / Resp.pto.tr (PPU/ARC/AR-MA-14) | Guido | ✅ Confirmados |
| Liberación ARME (banderita) — F8 no anda, usar menú Orden>Liberar | Jonathan | ✅ Calibrado (ARME 408327426 con `LIB`) |
| Limpiar órdenes/ARMEs de prueba en producción | Guido | ⏳ Pendiente — ver lista en sesiones 5, 6, 7 y 8 |
| Entorno de prueba/QA | Guido | ✅ Respondido: NO hay, todo en producción |
| Revisar avisos en skip — crear ARME a mano (S00449390→408327222, S00471024→408322185, S00527619→408326926) | Guido | ⏳ Sesión 8 |
| Mover S00599038/26 a la solapa CDR del Drive (no es puntual) | Guido | ⏳ Sesión 8 |
| Borrar fila fantasma 0040 de orden 408327580 (V vacía en Drive) | Guido | ⏳ Sesión 8 (cosmético) |
| Configurar scheduler 8:30 AM | Jonathan | ⏳ Pendiente |
| Validación final en producción | Jonathan + Cliente | ⏳ Pendiente |
| **PLANTACIONES: columnas por header** (fix del fallo 24/24 del 17/07 por corrimiento de columnas de Oper) | Jonathan | ✅ Resuelto (sesión 36) — `plantaciones_client.resolver_columnas`; 13/13 filas cargadas |
| PLANTACIONES: corregir filas Drive rotas 502 (doble aviso) y 843–852 (col C="Aperturas Sharon") + sacarlas del skip | Guido/Ale | ⏳ Sesión 36 |
| PLANTACIONES: confirmar si `M2 AR-RV35` (AD) y `m lineal (AR-RV37)` (AE) son operaciones a cargar | Guido | ⏳ Sesión 36 |
