# Estado — GCBA Arbolado (al 10/08/2026)

Estado vivo del proyecto. Es el único doc, además del `CLAUDE.md`, que conviene leer al empezar.
La historia está en `sesiones/` y en `progreso.md`; acá va sólo lo que sigue abierto.

## Corriendo hoy

Los 7 flujos están en producción y programados. Todos verifican la estructura del Sheet cuando dan
0 pendientes, así que un "0 pendientes, estructura OK" en el log es una corrida sana.

| Flujo | Horario | Cómo se sabe que anduvo |
|---|---|---|
| Extracciones + cancelados | 10:00 | `extracciones.log` · `reportes/extracciones_historial_*.json` |
| Puntuales + cancelados | 13:00 / 15:00 / 17:00 | `arbolado.log` · `reportes/historial_*.json` |
| Arbolado en espacios verdes | 14:30 | `arbolado.log`, header `ARBOLADO EN ESPACIOS VERDES` |
| Agrandar plantera | 16:00 | `reportes/plantaciones_historial_*.json` |
| Plantaciones (aceptación) | 16:15 | `reportes/aceptar_plantaciones_historial_*.json` |
| Reporte consolidado | 17:30 | `..\reportes\reporte_consolidado_*.pdf` |

**Reposiciones** (`main_reposiciones.py`) no entra en esa tabla: era una **corrida única a mano**, sin
tarea programada, y **ya se hizo** — 177/177 el 10/08/2026. No tiene trabajo pendiente. Ver
`flujo-reposiciones.md`.

Alertas activas: watcher de Telegram en tiempo real a Jonathan + PDF semanal los lunes 09:00 y
mensual el día 1, los dos por Telegram + **supervisor de entorno** (avisa y recupera caídas de
VPN / SAP, desde `Startup`) y **watchdog de corridas** (avisa si una corrida no ocurrió, cada
5 min; cubre los 7 flujos **y los 3 reportes**). Ver `..\_alertas\README.md`.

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
| **Extracciones y corte de raíz sin planificación de agosto** | 03/08 | Las dos solapas dan **0 elegibles** para el mes. No es un bug: falta cargar la planificación en el Drive. Van a reportar "0 pendientes, estructura OK" en silencio todo el mes — la verificación de headers no lo detecta porque faltan **datos**, no columnas. **Confirmar con Ale.** |
| **Puntuales — falta verificar la orden `408363281` en SAP** | 18/08 | El aviso `S00899053/26` (ZABALA 2112/2136) ya tenía esa orden, cargada a mano por Ale, y la corrida de las 15:00 le pasó por encima antes de cortarse. El guardado falló, así que **no debería** haber quedado nada grabado: confirmar por IW33 que no tiene `VERI` fijado ni `EQFNR = 08/2026`, y que el aviso no quedó bloqueado. No se pudo hacer el 18/08 porque la VPN estaba caída. La guarda que evita que vuelva a pasar ya está puesta (sesión 50). |
| **EEVV — presupuesto 20.013 con 3 órdenes** | 11/06 | Las filas 25/26/27 se cargaron antes del clustering y quedaron con una orden cada una. Hay que consolidarlas a mano en SAP. El bug ya está arreglado. |
| **EEVV — orden duplicada `4709802`** | 07/08 | **Confirmado por IW33 el 08/08**: las cuatro órdenes vivas, ninguna anulada, mismo título `EV-14-074 20,041`. La original `4707449` (30/07) está en **ACEP**; el par del 07/08 (`4709801`/`4709802`) está en EJEC y es **el que sobra**. Decidir la anulación con Guido. El bug ya está arreglado (sesión 42): memoria local + fusión de clusters por `file_id`. |
| **Rubro B no resetea SAP al terminar** | 03/08 | El pipeline vecino deja SAP en IW36 en vez del menú principal. Molesta a la corrida siguiente. |
| **El reporte histórico sigue contando errores por intento** | 10/08 | `generar_reporte_historico.py` tiene los cuatro defectos de conteo que se arreglaron en el mensual (sesión 45): `reporte_junio_2026-08-10.pdf` dice **1345 incidencias** con 159 con error. Si ese PDF también se le manda al cliente, aplicarle los mismos cambios. |

## Esperando de Guido / Ale

| Qué | Desde | Quién |
|---|---|---|
| **EEVV: decidir la anulación del duplicado** — `4709801`/`4709802` (07/08) duplican `4707448`/`4707449` (30/07, en ACEP). Confirmado con IW33 | 08/08 | Guido |
| **EEVV: fila 4 sigue sin orden** — col K dice `PRESUPUESTANDO` y comparte PDF con una fila ya cargada; si corresponde, copiarle el nº a col T | 30/07 | Guido/Ale |
| **Aceptar plantaciones: 17 filas con col V = `#N/A`** — el `#N/A` viene de una fórmula que depende de la especie en col T, que está vacía | 24/06 | Ale |
| **Aceptar plantaciones: definir el Riesgo de la fila 516** (aviso `S00630286/26`, ya reclasificado a 6.10) | 25/06 | Guido |
| **`skip_plantaciones.txt` está desfasado otra vez** — sus 11 líneas por nº de fila apuntan hoy a filas equivocadas: `row:481` (era GOROSTIAGA 1635) hoy es *Sinclair 3151*, `row:728` (era *Vidt 1961*) hoy es **CESPEDES 2280**, INIC con dos avisos. Las "Aperturas Sharon" reales están en 679–688 y ya son todas OPER: esas líneas sobran. El doble aviso ya **no** necesita skip (se vincula desde el 21/08) | 21/08 | Jonathan |
| **Agrandar plantera: confirmar si `M2 AR-RV35` (col AD) y `m lineal AR-RV37` (col AE) son operaciones a cargar** | 17/07 | Guido |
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
