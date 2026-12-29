# Flujo BAJADA DE RECLAMOS

Copia al Drive los reclamos nuevos de arbolado que entraron a SAP, cada uno en la solapa de su
prestación y sin repetir. Hasta el 14/12/2026 lo hacía Alexis a mano dos veces por día
(`transcripcion-videollamada-guido.md`, videollamada 4). **SAP sólo se lee**: no crea ni modifica nada.
En el Drive sólo **agrega** filas al final de cada solapa.

| | |
|---|---|
| Main | `main_bajada_reclamos.py` |
| Drive | `bajada_reclamos_drive.py` (mapeo, selección, escritura) |
| SAP | `sap_bajada_reclamos.py` (IW67 la lista, IW23 el comentario) |
| Memoria | `bajada_reclamos_cargados.json` (avisos ya copiados, en git) · `bajada_reclamos_estado.json` (última bajada OK) |
| Log | `bajada_reclamos.log` · historial `..\reportes\bajada_reclamos_historial_AAAA-MM-DD.json` |
| Horario | **09:00, 12:00 y 19:00 L-V** (`ArboladoGCBA_BajadaReclamos_Diaria` → `run_bajada_reclamos.bat`, log `scheduler_bajada_reclamos.log`) |
| Tests | `test_bajada_reclamos.py` · `test_iw67_un_resultado.py` · `test_iw67_modificado_rango.py` |
| Calibración (read-only) | `_calibrar_bajada.py seleccion` · `_calibrar_bajada.py aviso NRO` |

Alertas: todo lo que falla va al **canal técnico** (Telegram), nunca al PDF de Guido
(`incidencias.FLUJOS_SIEMPRE_TECNICOS`): no hay dato del Sheet que corregir.

**Sin aviso de fin por Telegram.** El 15/12/2026 mandó un 📥 con lo copiado en cada corrida; era por única vez y Jonathan lo sacó ese mismo día. Lo que no llega al final lo avisan el watchdog y el watcher.

## Qué lee de SAP

IW67 (*Visualizar medidas*), con los parámetros de Alexis: grupo `AR*`, área `C14`, layout
`/MEO_AVI_66`, sólo medidas sin concluir. **Dos consultas cortas** (`leer_recientes`), como Alexis mira
"los que entraron hoy":

1. Fecha de aviso desde el inicio de la ventana: los que entraron.
2. Fecha de aviso desde 01/01/2025 + **"Modificado el"** entre el inicio de la ventana y hoy: los
   reclamos viejos a los que les cambiaron la prestación (en corte de raíz es lo normal). El "hasta" va
   **siempre** cargado: vacío, SAP busca sólo ese día exacto (29/12/2026, `docs/decisiones.md`).

Hasta el 14/12/2026 13:50 era una sola consulta desde 2025 que recorría ~7.700 medidas (97 s de
scroll); las dos cortas traen ~60 en 16 s, con **los mismos** reclamos nuevos (comparado en SAP).

El comentario del vecino sale de IW23, pestaña *Aviso* → *Circunstancias* → "Circunst.txt.explic."
Si el aviso no tiene texto (la caja está y la tabla no, p. ej. extracciones cargadas por inspección)
se copia **vacío**: no es una falla (Alexis, 14/12/2026: "van igual con todo vacío").

## Qué es un reclamo nuevo

Regla de Alexis (29/12/2026): *"En cada pestaña debería figurar el reclamo según la prestación que tiene."*

- Su **fecha de aviso o "Modificado el"** (la más nueva) cae desde la **última bajada OK menos un día**
  (sin bajada previa: el último día hábil). Vale para todas las prestaciones, no sólo corte de raíz.
- **Y** no figura en ninguna solapa **de su prestación** (con sus `HISTORIAL`), ni la IA lo copió ya ahí.
- **Y** no tiene orden.
- Un aviso con varias medidas sale varias veces en IW67: se deduplica por aviso y solapa.

**Si ya figura en otra prestación, se agrega igual** a la que tiene ahora: se la cambiaron. La fila vieja
**no se borra** (la corrige Alexis cuando la ve, 29/12/2026): se le agrega `Cambiado de prestación a <solapa>` al
final de `Observaciones`, sin borrar lo que diga (Jonathan, 29/12/2026, para todas las prestaciones).

- Sólo en las solapas vivas (las cinco más `RUBRO B`, `PODA`, `EMERGENCIAS PODA`), en la primera fila del aviso.
  Los historiales no se tocan. Con varios avisos en la celda, la nota dice cuál.
- Con las dos prestaciones **abiertas a la vez** en SAP no hubo cambio: se agrega en la otra, sin nota.
- En PLANTACIONES, `REPOSICION REALIZADA` no se toca: ese texto exacto es lo que hace cargar la reposición.
- PUNTUALES reconoce la nota (`drive_client.MARCA_CAMBIO_PRESTACION`) y no le pide el ESTADO a Guido.
- Si la nota falla, el reclamo igual queda copiado y sale por Telegram.

Qué solapa es de qué prestación: `bajada_reclamos_drive.destino_que_cubre`, por el nombre (así entran los
historiales de los años que vienen). `RUBRO B` cuenta como plantaciones (6.10) y `PODA` / `EMERGENCIAS PODA`
como puntuales (6.06): lo que está ahí no se duplica. `SLA`, `RU`, `EEVV` y `RECLAMOS` no son de ninguna.

Así correrla de más no duplica nada. Una corrida **parcial** (`--aviso`, `--limit`, `--desde`) no
mueve la "última bajada OK": lo que quedó afuera entra en la siguiente.

## A qué solapa va (mapeo de Alexis, WhatsApp 14/12/2026)

| Texto código medidas | Solapa |
|---|---|
| poda | `PUNTUALES` |
| extracción | `EXTRACCIONES` |
| corte de raíces | `CORTE DE RAIZ` |
| problemas de intervención · ramas y troncos · enfermedades | `Problemas de intervención de ar…` |
| plantaciones | `PLANTACIONES` |

Lo que no está en el mapeo (`CORDON: ROTO Y/O FALTANTE`, `Resoluciones Urbanas - Veredas`) **no se
baja** y queda en el log como "sin solapa". No se adivina.

## Qué escribe

Por header, en la primera fila libre al final (cuentan como usadas sólo dirección y aviso):
dirección (la *Descripción* tal cual), aviso, fecha (`DD/MM/AAAA`, como fecha) y comentario. La fecha es la
de aviso; en corte de raíz, "Modificado el".
`Estado SAP` = `INIC` donde Alexis lo pone; en intervención esa columna queda **vacía**, como la deja él.

**Fecha límite**: es una fórmula. Si en la fila nueva ya está (PUNTUALES, intervención), no se toca.
Si está vacía (CORTE DE RAIZ `=E{n}+35`, EXTRACCIONES `=F{n}+20`: Alexis la copia fila por fila), se
copia la de la fila más cercana de arriba que la tenga (hasta 10 filas), ajustada. Sin fórmula
arriba, queda vacía: nunca se inventa un valor.

Antes de escribir se relee el Sheet (si alguien cargó el aviso mientras tanto, no se duplica) y
después se relee la fila.

## Uso

```
py main_bajada_reclamos.py --dry-run                  # lista lo que copiaría; no escribe
py main_bajada_reclamos.py --dry-run --sin-comentarios
py main_bajada_reclamos.py --aviso S01337177/26       # sólo ese (se puede repetir)
py main_bajada_reclamos.py --desde 11/12/2026         # ventana a mano
```

## Puesta en marcha (14/12/2026)

1. Prueba sin escribir: 18 reclamos nuevos desde el 11/12, comparada con lo ya bajado por Alexis.
2. Tres de prueba, uno por tipo de solapa (PUNTUALES, CORTE DE RAIZ, intervención): Alexis los revisó
   y dio el OK.
3. Los 16 restantes (incluido uno que entró en el medio). Segunda pasada: 0 repetidos.
4. Programada desde el 15/12/2026.

## Pendiente con Alexis


- Un 6.06 con grupo `AR1` (poda lineal), ¿va igual a PUNTUALES?
- ¿Qué significa el sufijo ` C` en algunas descripciones?
