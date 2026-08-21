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


### Sesiones 32 y anteriores (28/05/2026 – 29/06/2026)

Movidas a [`archivo/progreso-hasta-2026-06.md`](archivo/progreso-hasta-2026-06.md) el
12/08/2026, para que el histórico no compita en cada búsqueda. Nada se perdió.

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
