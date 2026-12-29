"""
Reescribe la solapa SAP del Google Sheet 'demo' (1uJpFrkMZOtKkhruo-HidNpOfEoDOYxiN4xQcyt1eXwk)
con slots cada 15 min, preservando las corridas que ya estaban cargadas.

Rango: 09:00 - 19:30 cada 15 min.
"""

import gspread
from datetime import datetime, timedelta

SHEET_ID = "1uJpFrkMZOtKkhruo-HidNpOfEoDOYxiN4xQcyt1eXwk"
SHEET_TAB = "SAP"

HORA_INICIO = "09:00"
HORA_FIN    = "19:30"
SLOT_MIN    = 15

# Cronograma del cliente del 14/12/2026 (planilla que pasó Jonathan): cargas a la
# mañana y al mediodía, aceptaciones a la tarde,
# con la nomenclatura de cara al cliente ("Carga de órdenes · X" / "Aceptación · X").
# Para agregar, editar o sacar, modificar esta lista y re-correr. Hora en HH:MM.
# La fuente de verdad de qué corre es el Task Scheduler.
CORRIDAS = [
    ("09:00", "Bajada de reclamos (de SAP al Drive)",                  "arbolado todas las solapas"),
    # Resoluciones Urbanas (22/12/2026; la bajada, 29/12/2026).
    ("09:15", "Bajada de reclamos · Resoluciones Urbanas",             "resoluciones urbanas cuadrillas"),
    ("09:30", "Carga de órdenes · Fachada",                            "resoluciones urbanas fachadas"),
    ("09:45", "Carga de órdenes · Vereda",                             "resoluciones urbanas veredas"),
    ("10:15", "Carga de órdenes · Extracciones",                       "arbolado extracciones"),
    ("10:30", "Carga de órdenes · Corte de raíz",                      "arbolado corte de raiz"),
    ("10:45", "Aceptación · Rubro B arbolado",                         "arbolado solapa rubro b"),
    ("11:00", "Carga de órdenes · Poda lineal",                        "arbolado solapa poda"),
    ("11:30", "Aceptación · Emergencias de poda",                      "arbolado solapa emergencias poda"),
    ("12:00", "Bajada de reclamos (de SAP al Drive)",                  "arbolado todas las solapas"),
    ("12:45", "Carga de órdenes · Agrandar plantera",                  "arbolado plantaciones"),
    ("13:00", "Carga de órdenes · Puntuales",                          "arbolado puntuales"),
    ("13:15", "Problemas de intervención de arbolado",                 "arbolado problemas de intervención"),
    ("13:45", "Carga de órdenes · Rubro B: Espacios Verdes (presupuestos) — EN PAUSA del 22/12 al 31/12, vuelve el 4/1", "espacios verdes"),
    ("14:00", "Carga de órdenes · Arbolado en espacios verdes (presupuestos) — EN PAUSA del 22/12 al 31/12, vuelve el 4/1", "arbolado solapa eevv"),
    ("14:30", "Carga y aceptación · Puntuales fenómeno del Niño",       "arbolado puntuales"),
    ("14:45", "Aceptación · Puntuales aceptados",                      "arbolado puntuales"),
    ("15:00", "Problemas de intervención de arbolado",                 "arbolado problemas de intervención"),
    ("15:15", "Carga de órdenes · Puntuales",                          "arbolado puntuales"),
    ("15:30", "Aceptación · Corte de raíz",                            "arbolado corte de raiz"),
    ("15:45", "Aceptación · Extracciones",                             "arbolado extracciones"),
    ("16:30", "Aceptación · Poda lineal",                              "arbolado solapa poda"),
    ("16:45", "Aceptación · Reposiciones ejecutadas",                  "arbolado plantaciones"),
    ("17:00", "Aceptación · Plantaciones",                             "arbolado plantaciones"),
    ("19:00", "Bajada de reclamos (de SAP al Drive)",                  "arbolado todas las solapas"),
]

# Buffers post-corrida marcados a mano. Vacío desde el 14/12/2026: los de 11:30 y
# 13:30 eran del cronograma viejo.
BUFFERS_MANUALES: set[str] = set()
# True = agrega buffer (30 min = 2 slots de 15 min) automático después de cada corrida.
# False = solo respeta BUFFERS_MANUALES.
BUFFER_AUTOMATICO = False


# Colores (R, G, B en 0..1)
ROJO     = {"red": 1.0,   "green": 0.894, "blue": 0.882}  # ocupado
AMARILLO = {"red": 1.0,   "green": 0.976, "blue": 0.769}  # buffer
VERDE    = {"red": 0.91,  "green": 0.961, "blue": 0.914}  # libre
HEADER   = {"red": 0.122, "green": 0.306, "blue": 0.471}
TITULO   = {"red": 0.188, "green": 0.329, "blue": 0.553}


def _hora_a_min(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def _min_a_hora(m: int) -> str:
    return f"{m // 60:02d}:{m % 60:02d}"


def _gen_slots() -> list[str]:
    ini = _hora_a_min(HORA_INICIO)
    fin = _hora_a_min(HORA_FIN)
    return [_min_a_hora(m) for m in range(ini, fin, SLOT_MIN)]


def main():
    client = gspread.service_account(filename="credentials.json")
    ss = client.open_by_key(SHEET_ID)
    ws = ss.worksheet(SHEET_TAB)

    por_hora = {h: (t, p) for h, t, p in CORRIDAS}

    # Buffer automático: 2 slots (30 min) después de cada corrida
    buffers = set(BUFFERS_MANUALES)
    if BUFFER_AUTOMATICO:
        for h, _, _ in CORRIDAS:
            m = _hora_a_min(h)
            for delta in (SLOT_MIN, SLOT_MIN * 2):
                slot = _min_a_hora(m + delta)
                if slot not in por_hora:
                    buffers.add(slot)

    slots = _gen_slots()

    # ---- Construir filas ----
    rows = []
    rows.append(["Cronograma de corridas programadas", "", "", ""])  # 1
    rows.append(["", "", "", ""])                                     # 2
    rows.append(["", "", "", ""])                                     # 3
    rows.append(["Hora", "Estado", "Tarea", "Proyecto"])              # 4

    fila_inicio_datos = 5
    fila_a_color: dict[int, dict] = {}  # row_index (1-based) -> color

    for i, slot in enumerate(slots):
        row_idx = fila_inicio_datos + i
        if slot in por_hora:
            tarea, proy = por_hora[slot]
            rows.append([slot, "OCUPADO", tarea, proy])
            fila_a_color[row_idx] = ROJO
        elif slot in buffers:
            rows.append([slot, "buffer post-corrida",
                         "(reservado: corrida anterior puede seguir corriendo)", ""])
            fila_a_color[row_idx] = AMARILLO
        else:
            rows.append([slot, "LIBRE", "", ""])
            fila_a_color[row_idx] = VERDE

    fila_fin_datos = fila_inicio_datos + len(slots) - 1

    # ---- 1) Limpiar rango A1:D200 antes de escribir ----
    ws.batch_clear(["A1:D200"])

    # ---- 2) Escribir contenido ----
    ws.update("A1", rows, value_input_option="USER_ENTERED")

    # ---- 3) Aplicar formato (en batch para minimizar llamadas API) ----
    # Título fila 1, header fila 4
    formats: list[dict] = []
    formats.append({
        "range": "A1:D1",
        "format": {
            "backgroundColor": TITULO,
            "textFormat": {"bold": True, "fontSize": 14,
                           "foregroundColor": {"red": 1, "green": 1, "blue": 1}},
            "horizontalAlignment": "CENTER",
        },
    })
    formats.append({
        "range": "A4:D4",
        "format": {
            "backgroundColor": HEADER,
            "textFormat": {"bold": True,
                           "foregroundColor": {"red": 1, "green": 1, "blue": 1}},
            "horizontalAlignment": "CENTER",
        },
    })

    # Agrupar filas consecutivas con el mismo color para mandar pocas batches
    def _color_key(c):
        return (c["red"], c["green"], c["blue"])

    actual = None
    bloque_inicio = None
    for r in range(fila_inicio_datos, fila_fin_datos + 1):
        c = fila_a_color[r]
        k = _color_key(c)
        if actual is None:
            actual = k
            bloque_inicio = r
        elif k != actual:
            formats.append({
                "range": f"A{bloque_inicio}:D{r - 1}",
                "format": {"backgroundColor": dict(zip(("red","green","blue"), actual))},
            })
            actual = k
            bloque_inicio = r
    # cerrar último bloque
    if actual is not None:
        formats.append({
            "range": f"A{bloque_inicio}:D{fila_fin_datos}",
            "format": {"backgroundColor": dict(zip(("red","green","blue"), actual))},
        })

    # Merge título
    ws.merge_cells("A1:D1")

    ws.batch_format(formats)

    # ---- 4) Anchos de columna (con requests crudo via Spreadsheets API) ----
    requests = []
    sid = ws.id
    for col_idx, width in [(0, 75), (1, 170), (2, 320), (3, 200)]:
        requests.append({
            "updateDimensionProperties": {
                "range": {"sheetId": sid, "dimension": "COLUMNS",
                          "startIndex": col_idx, "endIndex": col_idx + 1},
                "properties": {"pixelSize": width},
                "fields": "pixelSize",
            }
        })
    ss.batch_update({"requests": requests})

    print(f"OK - {len(slots)} slots escritos en solapa {SHEET_TAB!r}")
    print(f"     {len(por_hora)} corridas marcadas como OCUPADO")
    print(f"     {len(buffers)} slots marcados como buffer")
    print(f"     {len(slots) - len(por_hora) - len(buffers)} slots LIBRES")


if __name__ == "__main__":
    main()
