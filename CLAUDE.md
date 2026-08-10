# GCBA Arbolado Público

Carga automática de órdenes en SAP para el área de arbolado de la Comuna 14 (GCBA). Ocho flujos,
cada uno con su solapa del Drive `seguimiento arbolado 2026` y su propio main.

Las reglas comunes a los tres proyectos SAP (sesión SAP única, columnas por header, alertas,
scheduler, `py` no `python`) están en el `CLAUDE.md` de la carpeta padre `Desktop\claude\`, que se
carga junto con éste.

## Flujos — NO mezclarlos

Cada flujo tiene su main, su cliente de Drive, su motor SAP y su skip. **Antes de tocar uno, leer su
spec.** Nunca reusar código de un flujo en otro sin confirmarlo con Guido.

| Flujo (nombre de cara al cliente) | Main | Módulos | Spec | Skip | Horario | Estado final |
|---|---|---|---|---|---|---|
| **Puntuales** (poda por reclamo) | `main.py` | `drive_client` · `sap_client` | `Flujo_Completo_Arbolado_Puntuales.md` | `skip_avisos.txt` | 13 / 15 / 17 h | col E = `PROG` |
| **Extracciones** | `main_extracciones.py` | `extracciones_drive` · `sap_extracciones` | `docs/flujo-extracciones.md` | `skip_extracciones.txt` | 10:00 | col E = `OPER` |
| **Agrandar plantera** | `main_plantaciones.py` | `plantaciones_client` · `sap_plantaciones` | `docs/flujo-plantaciones.md` | `skip_plantaciones.txt` | 16:00 | col F = `OPER` |
| **Plantaciones** (aceptación) | `main_aceptar_plantaciones.py` | `aceptar_plantaciones_client` · `sap_aceptar_plantaciones` | `docs/flujo-aceptar-plantaciones.md` | `skip_aceptar_plantaciones.txt` | 16:15 | col F = `REOK` |
| **Reposiciones ejecutadas** (corrida única) | `main_reposiciones.py` | `reposiciones_client` · `sap_reposiciones` | `docs/flujo-reposiciones.md` | `skip_reposiciones.txt` | a mano | col D = nº **ARME**, col F = `REOK` |
| **Arbolado en espacios verdes** | `main_eevv.py` | `eevv_drive` + motor SAP de `..\espacios verdes\` | `docs/flujo-eevv.md` | `skip_eevv.txt` | 14:30 | nº IW36 en col T |
| **Cancelar denegados** (puntuales) | `_cancelar_denegados.py` | — | `docs/flujo-cancelaciones.md` | — | paso 4 de `run_main.bat` | col E = `CANC` |
| **Cancelar denegados** (extracciones) | `_cancelar_denegados_extracciones.py` | — | `docs/flujo-cancelaciones.md` | — | paso 4 de `run_extracciones.bat` | col E = `CANC` |

Ojo con los nombres: **"Agrandar plantera" = `main_plantaciones.py`** y **"Plantaciones" =
`main_aceptar_plantaciones.py`**. Junto con **Reposiciones** son **tres** flujos sobre la misma
solapa `PLANTACIONES` del Drive, con filtros, constantes y estado final distintos.

**Reposiciones fue una corrida única y YA SE HIZO** (177/177 el 10/08/2026, Guido: el lote acumulado,
"ya esto no se hace más"). No tiene `.bat`, ni tarea programada, ni ancla en el watcher, ni entra al
reporte diario, y hoy da 0 pendientes. Queda documentado por si aparece otro lote: si se vuelve a
correr, **pausar las tareas que usan SAP y no tocar la sesión mientras corre** — el 10/08 se cayó a
mitad del lote. Ver `docs/flujo-reposiciones.md`.

Cada flujo tiene su `run_*.bat` (wrapper del Task Scheduler) y su `report_*_pdf.py`. El único sin
`.bat` es Reposiciones, por lo de arriba.

## Reglas del proyecto

- **0 pendientes ⇒ verificar la estructura antes de decir "todo al día".** Cada flujo revalida los
  headers del Sheet por nombre (`_estructura.py` + el `verificar_estructura()` de su cliente de
  Drive). Si no coinciden: ERROR, `ALERTA_ESTRUCTURA_<flujo>_<fecha>.txt` en el Escritorio y exit
  ≠ 0 — **no** decir "todo OK". Un "0 pendientes" falso es el modo de falla más caro que tuvo este
  proyecto. Headers en fila 1 para EEVV, fila 2 para el resto.
- **Extracciones filtra por mes en curso** (ídem corte de raíz). Si Ale no cargó la planificación del
  mes, da 0 pendientes legítimamente y la verificación de estructura no lo detecta. Ante un 0
  sospechoso a principio de mes, mirar el Drive antes de dar el OK.
- **EEVV: nunca cargar un PDF que ya tiene orden.** Tres barreras, y hacen falta las tres:
  1. `leer_pendientes` compara el `file_id` contra las filas del Sheet que ya tienen nº en col T.
  2. **`eevv_ordenes_por_pdf.json`** — memoria propia, escrita apenas la carga sale OK y **antes** de
     tocar el Drive. El Sheet es hoja de respuestas de un Form: pierde filas, y cuando desaparece la
     fila que tenía el nº, el Sheet solo no alcanza (duplicado del 07/08/2026, IW36 `4709802`).
  3. **`fusionar_clusters_por_pdf`** — dos filas del mismo PDF caen en claves distintas si a una le
     pusieron texto en la col K, y se cargarían dos veces *en la misma corrida*, cuando todavía no
     hay nada anotado. La col K sirve como clave sólo si tiene algún dígito.

  La guarda **frena, no avisa y sigue**: una orden de más se liquida y se paga. Para permitir una
  recarga legítima (p. ej. la orden se anuló en SAP): `py _seed_eevv_ordenes.py --olvidar <file_id>`.
  Ojo: `skip_eevv.txt` **no** sirve de override — saltea la fila, que es lo contrario.
  Ver `docs/flujo-eevv.md` y la sesión 42.

- **Los dos mensajes de la guarda de EEVV van a canales distintos — no unificarlos.** Si el Sheet
  todavía tiene el nº en otra fila, es una fila trabada que destraba Ale → **PDF de Guido**, con su
  texto original (hay un patrón que lo matchea en `_alertas\incidencias.py`). Si el Sheet ya no lo
  recuerda y sólo lo frenó el registro local, es falla nuestra → **Telegram**, con el prefijo
  `DUPLICADO: el PDF`. Fijado en `..\_alertas\test_canal_duplicado.py`.
- **Popup "¿Está seguro asignar archivo?": el botón es `btnBUTTON_1`, no `btnSPOP-OPTION1`.** Vale
  para los dos motores de anexo (`cargar_caso_eevv.vbs` y `..\espacios verdes\cargar_caso.vbs`).
  Faltaba en el de EEVV y por eso ese popup se comía los 90 s del timeout mientras Rubro B lo cerraba
  en 1 s con el mismo SAP. **Al tocar uno de los dos motores, revisar si el otro necesita lo mismo:
  son gemelos y ya divergieron una vez.** Y en los VBS, loguear el **texto** del popup, no sólo el
  índice del `wnd`: sin eso no se puede comparar un motor contra el otro.

- **IW36: si el número de la orden hija es igual al de la madre, NO es OK.** Es el falso positivo
  clásico de cuando IW36 no llegó a abrir. Verificar releyendo antes de escribir al Drive.
- **Puntuales: el grupo planificador se fuerza a `ARP`** (SUACI a veces manda `ARS`), y las claves
  U/V vacías se autocompletan (`U=AR-PP01`, `V=AR-RP0X` según condición). Confirmado con Guido.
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
| `_reparar_*.py` · `_completar_ordenes.py` · `_audit_incompletas.py` · `_recancelar_falsos_positivos.py` | Reparaciones puntuales ya ejecutadas. Histórico |

Diagnóstico read-only: `_inspect_reposiciones.py` (lote de reposiciones + headers repetidos de la
solapa), `_inspect_avisos.py`, `_inspect_ordenes.py`, `_inspect_oper_iw32.py`,
`_inspect_orden_plantaciones.py`, `_dump_prestaciones.py`, `sap_inspector.py`, `sap_calibrar.py`.

## Reportes

| Reporte | Script | Cuándo |
|---|---|---|
| Diario consolidado (los 7 flujos + Rubro B) | `generar_reporte_diario.py` | 17:30, todos los días |
| Mensual (mes anterior) | `generar_reporte_mensual.py` | día 1, 08:00 |
| Semanal para Guido (lo que no se pudo cargar) | `..\_alertas\reporte_semanal.py` | lunes 09:00 |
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
| Por qué se decidió algo así | `docs/sesiones/README.md` → la sesión puntual (buscar, **no** leer todas) |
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
   la sesión: así fue como llegó a 36 KB.
