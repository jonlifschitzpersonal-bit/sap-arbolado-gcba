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
| Tests | `test_bajada_reclamos.py` |
| Calibración (read-only) | `_calibrar_bajada.py seleccion` · `_calibrar_bajada.py aviso NRO` |

Alertas: todo lo que falla va al **canal técnico** (Telegram), nunca al PDF de Guido
(`incidencias.FLUJOS_SIEMPRE_TECNICOS`): no hay dato del Sheet que corregir.

**Aviso de fin (Jonathan, 15/12/2026):** cada corrida que llega al final manda un 📥 por
Telegram con lo que copió (por solapa y reclamo por reclamo: aviso + dirección → solapa) o
"Sin reclamos nuevos" — también con 0, para que el silencio no se lea como "no corrió".
`main_bajada_reclamos.mensaje_fin`; no sale en `--dry-run`. El 📥 no es ícono de problema:
no pasa por el diagnosticador. Lo que no llega al final lo avisan el watchdog y el watcher.

## Qué lee de SAP

IW67 (*Visualizar medidas*), con los parámetros de Alexis: grupo `AR*`, área `C14`, layout
`/MEO_AVI_66`, sólo medidas sin concluir. **Dos consultas cortas** (`leer_recientes`), como Alexis mira
"los que entraron hoy":

1. Fecha de aviso desde el inicio de la ventana: todo menos corte de raíz.
2. Fecha de aviso desde 01/01/2025 + **"Modificado el"** desde el inicio de la ventana: corte de raíz,
   al que le derivan reclamos viejos y donde cuenta la fecha de modificación.

Hasta el 14/12/2026 13:50 era una sola consulta desde 2025 que recorría ~7.700 medidas (97 s de
scroll); las dos cortas traen ~60 en 16 s, con **los mismos** reclamos nuevos (comparado en SAP).

El comentario del vecino sale de IW23, pestaña *Aviso* → *Circunstancias* → "Circunst.txt.explic."
Si el aviso no tiene texto (la caja está y la tabla no, p. ej. extracciones cargadas por inspección)
se copia **vacío**: no es una falla (Alexis, 14/12/2026: "van igual con todo vacío").

## Qué es un reclamo nuevo

- Su fecha (aviso; en corte de raíz, "Modificado el") cae desde la **última bajada OK menos un día**
  (sin bajada previa: el último día hábil).
- **Y** el aviso no aparece en ninguna solapa del Sheet (incluidos los `HISTORIAL`) ni en la memoria.
- **Y** no tiene orden.
- Un aviso con varias medidas sale varias veces en IW67: se deduplica por aviso.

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
dirección (la *Descripción* tal cual), aviso, fecha (`DD/MM/AAAA`, como fecha) y comentario.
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
