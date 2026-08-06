# Cambiar la prestación (código de medida) de un aviso — guía operativa

> **Para qué sirve:** algunos avisos vienen mal clasificados desde SUACI/CRM con
> un **código de prestación equivocado**. Eso hace que el flujo que les
> corresponde no los pueda cargar (o que SAP exija campos que no aplican). La
> solución es corregir el código de prestación en IW22 y volver a procesar la
> fila por su flujo normal. Calibrado y probado en la **sesión 29 (25/06/2026)**
> con la fila 516 (`6.11`→`6.10`).

---

## 1. Cómo se reconoce el caso

Síntomas típicos de un aviso con la prestación equivocada:

- Una **plantación / aceptar-plantación** (o cualquier flujo que NO sea
  extracción) **aborta o falla al grabar pidiendo el campo Riesgo / Criticidad**.
  Ese campo lo exige SAP **solo para extracciones** (prestación `6.11`): si lo pide
  en otro flujo, casi seguro el aviso está clasificado como extracción por error.
- El texto de la prestación (pestaña Prestaciones, columna "Txt.cód.medidas") **no
  coincide con la solapa del Drive** donde está la fila (ej.: fila en
  `PLANTACIONES` pero el aviso dice `ARBOL: SOLICITUD DE EXTRACCION`).
- Guido/Ale avisan explícitamente "esta fila tiene mal la prestación, cambiala a …".

**Antes de tocar nada**, confirmá el código real con un dump read-only:

```sh
py _dump_prestaciones.py --aviso S00XXXXXX/26 --out _presta_check.txt
# y mirá:  ctxtVIQMSM-MNCOD[2,0]  y  ctxtRIWO00-TXTCDSM[3,0]
```

> No inventes el código destino. Si no está claro a qué prestación debe ir,
> **preguntarle a Guido/Ale** (ellos dicen el código exacto, ej. "cambiala a
> plantaciones que es el 6.10").

---

## 2. Catálogo de prestaciones (grupo 6 = Arbolado)

| Código | Texto en SAP | Flujo / solapa que le corresponde |
|---|---|---|
| `6.02` | ARBOL: ENFERMEDADES | (según indique Guido) |
| `6.06` | ARBOL: PODA DE RAMAS INTEGRAL Y DESPEJES | Puntuales / PODA |
| `6.09` | ARBOL: CORTE DE RAICES QUE PRODUCEN ROTURAS | Corte de raíz |
| `6.10` | ARBOL: SOLICITUD DE PLANTACIONES | Plantaciones / Aceptar plantaciones |
| `6.11` | ARBOL: SOLICITUD DE EXTRACCION | Extracciones |
| `6.12` | RAMAS Y TRONCOS: SOLICITUD DE RETIRO DE … | (según indique Guido) |
| `6.13` | PROBLEMAS CON INTERVENCION DE ARBOLADO | (según indique Guido) |

> El campo **Riesgo / Criticidad** (pestaña Criticidad, TAB09) es obligatorio
> únicamente para **`6.11` (extracción)**. Esa es la pista principal cuando un
> flujo no-extracción falla pidiéndolo.

---

## 3. Cómo se cambia (procedimiento ya calibrado)

Usar **`_cambiar_prestacion.py`** (genérico, idempotente, seguro):

```sh
# 1) PRUEBA (no graba): escribe el código, da Enter, dumpea y vuelve sin guardar
py _cambiar_prestacion.py --aviso S00XXXXXX/26 --de 6.11 --a 6.10

# 2) si la prueba se ve OK (TXTCDSM pasó al texto correcto), GRABAR:
py _cambiar_prestacion.py --aviso S00XXXXXX/26 --de 6.11 --a 6.10 --grabar
```

Qué hace por dentro (calibrado sesión 29):

1. IW22 → abre el aviso → pestaña **Prestaciones** (TAB11).
2. Lee `ctxtVIQMSM-MNCOD[2,0]`. Si ya está en el código destino → no hace nada
   (idempotente). Si no coincide con `--de` (el origen esperado) → **aborta sin
   tocar** (defensa contra cambiar el aviso equivocado).
3. Escribe el código nuevo **directo en la celda** + Enter. **No abre popup**: SAP
   resuelve el código solo y `ctxtRIWO00-TXTCDSM[3,0]` se actualiza al texto
   correcto. (El popup "Selección catálogo" de las capturas de Guido aparece solo
   si das Enter con la celda **vacía** / F4; no hace falta.)
4. Solo con `--grabar`: graba por menú Aviso PM > Grabar
   (`wnd[0]/mbar/menu[0]/menu[7]`). Barra esperada: `Aviso … grabado`.

Si por algún motivo SÍ apareciera un popup (`wnd[1]`), el script **no lo cierra a
ciegas**: lo vuelca a `_presta_popup_dump.txt` y aborta sin grabar para calibrarlo.

**Verificar** después de grabar (read-only):

```sh
py _dump_prestaciones.py --aviso S00XXXXXX/26 --out _presta_verif.txt
# confirmar MNCOD[2,0] = código nuevo
```

---

## 4. Después de corregir la prestación

1. Si la fila estaba en el `skip` de su flujo (ej. `skip_aceptar_plantaciones.txt`),
   **sacarla** (dejando un comentario de que se resolvió).
2. Hacer un **dry-run** del flujo correcto para confirmar caso/datos:
   `py main_aceptar_plantaciones.py --fila NNN --dry-run`.
3. Cargar la fila normalmente: `py main_<flujo>.py --fila NNN`.

> Si además la fila está en la **solapa equivocada** del Drive (ej. una extracción
> que quedó en PLANTACIONES), no alcanza con cambiar el código: hay que **mover la
> fila a la solapa correcta** (análogo a `_campana_a_poda.py`). En ese caso
> preguntar a Guido a qué solapa va.

---

## 5. Estado del flujo masivo "cambiar prestación a extracciones"

El paso SAP (cambiar el código) ya está resuelto con `_cambiar_prestacion.py`.
Lo único pendiente (punto 20 del CLAUDE.md) es el **envoltorio automático** para
cuando un aviso de puntuales trae col O = `cambiar prestacion a extracciones`:
correr `_cambiar_prestacion.py --de 6.06 --a 6.11 --grabar` + mover la fila del
Drive a la solapa `EXTRACCIONES`. Hoy ese caso se maneja a mano con esta guía.

---

## Referencias

- IDs SAP: `docs/ids-sap-calibrados.md` → "IW22 — Pestaña Prestaciones del aviso".
- Bitácora: `docs/sesiones/archivo/sesion-29_2026-06-25.md`.
- Script: `_cambiar_prestacion.py`. Auxiliar read-only: `_dump_prestaciones.py`.
