# Flujo PROBLEMAS DE INTERVENCIÓN DE ARBOLADO

Reclamos con prestación **`6.13` PROBLEMAS CON INTERVENCION DE ARBOLADO**. El SLA mide **2 días**:
hay que derivarlos (cambiarles la prestación) o cancelarlos rápido, porque si no el reclamo vence.
Reglas dictadas por Guido y Alexis el **11/12/2026** (`transcripcion-videollamada-guido.md`,
videollamada 3).

| | |
|---|---|
| Main | `main_intervencion.py` |
| Drive | `intervencion_drive.py`, solapa `Problemas de intervención de arbolado` (título real cortado: `…de ar`) |
| SAP | `sap_intervencion.py` (IW22 para grabar, IW23 para releer) |
| Skip | `skip_intervencion.txt` (por aviso) |
| Log | `intervencion.log` · historial `..\reportes\intervencion_historial_AAAA-MM-DD.json` |
| Horario | **13:15 y 15:00 L-V** (`ArboladoGCBA_Intervencion_Diaria` → `run_intervencion.bat`, log `scheduler_intervencion.log`), desde el 14/12/2026 |
| Tests | `test_intervencion.py` |
| Calibración (read-only) | `_calibrar_intervencion.py` |

## Qué lee

Headers en la **fila 1**, siempre por nombre: `Direccion`, `aviso`, `estado en sap`, `Estado`.

**Pendiente** = `aviso` con valor + `estado en sap` vacía o `INIC` + `Estado` con valor. `Estado`
vacía es lo normal (el inspector todavía no relevó) y no se avisa.

## Qué hace según `Estado` (desplegable)

| `Estado` | SAP | `estado en sap` | Se copia a |
|---|---|---|---|
| `CANCELADO` · `Realizado` | status → `PLAN` → `CANC` | `CANC` | — |
| `Mantenimiento` | ídem + texto largo `El ejemplar no requiere intervención.` | `CANC` | — |
| `Puntual` | `6.13` → `6.06` | `DERIVADO` | `PUNTUALES` |
| `Corte de raiz` | → `6.09` | `DERIVADO` | `CORTE DE RAIZ` |
| `Extraccion` | → `6.11` | `DERIVADO` | `EXTRACCIONES` |
| `Plantaciones` | → `6.10` | `DERIVADO` | `PLANTACIONES` |
| `Rubro B` | → `6.10` | `DERIVADO` | `RUBRO B` |
| `Poda lineal` | → `6.06` + grupo planif. `AR1` | `DERIVADO` | `PODA` |

A la solapa destino van **sólo aviso y dirección** (pedido de Alexis: doble control de que el
reclamo no se perdió; el resto lo completa él), más `INIC` en la `Estado SAP` de `PUNTUALES` (18/12/2026: sin él la fila no se carga). Las columnas se ubican por header en cada destino:

- `PUNTUALES`, `CORTE DE RAIZ`, `EXTRACCIONES`: `Direccion` / `Aviso`, headers en fila 2.
- `PLANTACIONES`: `Direccion` / `Aviso` en **B/C** (la A trae un nº precargado, que no cuenta como fila usada).
- `RUBRO B`: headers en **fila 1**; la dirección es la columna **sin título** pegada a la izquierda de `Aviso`.
- `PODA`: al revés, `aviso` / `Calle` / `Chapa`. La dirección se parte en calle + número; si no
  termina en un número limpio (esquina, `LA1`…), va entera en Calle (Jonathan, 11/12/2026).

## Guardas

- **Orden por caso**: SAP → relectura en IW23 → copia al destino → `estado en sap`. Si se corta en
  el medio, la corrida siguiente lo retoma: `derivar`/`cancelar` son idempotentes (ya está en la
  prestación destino / ya está `CANC` ⇒ no graba) y la copia no duplica (busca el aviso en el destino).
- **Prestación fuera de `PRESTACIONES_ORIGEN`** (6.13, 6.02, 6.12) y distinta de la destino ⇒ no se toca, va al PDF de Guido.
- **`--reprocesar`** (sólo con `--aviso`): toma un aviso aunque `estado en sap` ya tenga valor, si ese
  valor coincide con lo que dejaría el robot. Para cuando el Sheet dice que se hizo y SAP no.
- **Aviso cerrado en SAP** (`sap_client.aviso_cerrado`) o con más de una prestación ⇒ PDF de Guido.
- **Popup no calibrado** ⇒ se cierra con F12 (nunca 'Sí') y el caso corta con lo que decía el popup.
  El único que se atiende es 'Fijar status de usuario' al grabar una cancelación.
- **`estado en sap` se escribe por contenido**: relee la solapa, exige una sola fila con ese aviso
  y que siga pendiente; relee después de escribir.
- **Opción nueva en el desplegable** ⇒ WARNING; las filas que la usen van al PDF sin tocarse.

## Calibración (11/12/2026, `_calibrar_intervencion.py` sobre 28 avisos en IW23)

- **Todos los avisos llegan con grupo planificador `AR1`.** Los que Alexis derivó a mano a 6.09,
  6.10 y 6.11 siguen en `AR1`, y los puntuales quedan en `ARP`. Por eso
  `GRUPO_PLANIF_POR_PRESTACION = {"6.06": "ARP"}`: `AR1` + 6.06 es lo que la subsecretaría lee
  como poda lineal (Guido), así que una puntual tiene que pasar a `ARP`. Poda lineal pide `AR1`
  explícito, que ya es el que traen.
- **No todos los avisos de la solapa están en 6.13**: también hay 6.02 (enfermedades) y 6.12 (ramas y
  troncos: retiro). Cancelar no depende de la prestación (hay 6.12 cancelados a mano). Derivar: los tres
  (`sap_intervencion.PRESTACIONES_ORIGEN`, Guido 14/12/2026).
- Primeras pruebas reales. 11/12/2026: dos cancelados (CABELLO 3075 S01327608/26, en 6.13; VILLANUEVA 901
  S01326124/26, en 6.12). Quedaron `CANC` en SAP, verificados en IW23, y `CANC` en el Sheet. 14/12/2026: **primera derivación**,
  MALABIA 2062 (S01325921/26) de 6.02 a 6.10, grabada sin popup con el grupo `AR1` que traía, y copiada a
  PLANTACIONES fila 751; y REPÚBLICA DE LA INDIA 2995 (S01328397/26) cancelado. Los dos con `--reprocesar`.

## Preguntas abiertas para Guido

1. ~~Avisos 6.02 / 6.12 con `Estado` de derivación~~ — **respondido** (Guido, 14/12/2026): se les
   cambia la prestación igual que a los 6.13. Lo dijo con MALABIA 2062 (S01325921/26, 6.02 →
   plantaciones), que estaba `DERIVADO` en el Sheet sin haberse cambiado en SAP; REPÚBLICA DE LA
   INDIA 2995 era una prueba suya y va a `CANC`. Los dos se corren con `--aviso … --reprocesar`.
2. Si `6.11` (extracción) exige Riesgo/Criticidad al grabar. Se ve en el primer caso real; si la
   pide, va al PDF de Guido: no se inventa.
