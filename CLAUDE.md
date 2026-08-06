# GCBA Arbolado Público

Carga automática de órdenes en SAP para el área de arbolado de la Comuna 14 (GCBA). Siete flujos,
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
| **Arbolado en espacios verdes** | `main_eevv.py` | `eevv_drive` + motor SAP de `..\espacios verdes\` | `docs/flujo-eevv.md` | `skip_eevv.txt` | 14:30 | nº IW36 en col T |
| **Cancelar denegados** (puntuales) | `_cancelar_denegados.py` | — | `docs/flujo-cancelaciones.md` | — | paso 4 de `run_main.bat` | col E = `CANC` |
| **Cancelar denegados** (extracciones) | `_cancelar_denegados_extracciones.py` | — | `docs/flujo-cancelaciones.md` | — | paso 4 de `run_extracciones.bat` | col E = `CANC` |

Ojo con los nombres: **"Agrandar plantera" = `main_plantaciones.py`** y **"Plantaciones" =
`main_aceptar_plantaciones.py`**. Comparten la solapa `PLANTACIONES` del Drive pero son flujos
distintos, con constantes y estado final distintos.

Cada flujo tiene su `run_*.bat` (wrapper del Task Scheduler) y su `report_*_pdf.py`.

## Reglas del proyecto

- **0 pendientes ⇒ verificar la estructura antes de decir "todo al día".** Cada flujo revalida los
  headers del Sheet por nombre (`_estructura.py` + el `verificar_estructura()` de su cliente de
  Drive). Si no coinciden: ERROR, `ALERTA_ESTRUCTURA_<flujo>_<fecha>.txt` en el Escritorio y exit
  ≠ 0 — **no** decir "todo OK". Un "0 pendientes" falso es el modo de falla más caro que tuvo este
  proyecto. Headers en fila 1 para EEVV, fila 2 para el resto.
- **Extracciones filtra por mes en curso** (ídem corte de raíz). Si Ale no cargó la planificación del
  mes, da 0 pendientes legítimamente y la verificación de estructura no lo detecta. Ante un 0
  sospechoso a principio de mes, mirar el Drive antes de dar el OK.
- **EEVV: nunca cargar un PDF que ya tiene orden.** El clustering por presupuesto (col K) no alcanza
  — `leer_pendientes` compara el `file_id` del PDF contra las filas ya cargadas y omite la
  pendiente. La col K sirve como clave sólo si contiene algún dígito (`PRESUPUESTANDO` no es un
  número). Ver `docs/flujo-eevv.md`.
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
| `_reparar_*.py` · `_completar_ordenes.py` · `_audit_incompletas.py` · `_recancelar_falsos_positivos.py` | Reparaciones puntuales ya ejecutadas. Histórico |

Diagnóstico read-only: `_inspect_avisos.py`, `_inspect_ordenes.py`, `_inspect_oper_iw32.py`,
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
