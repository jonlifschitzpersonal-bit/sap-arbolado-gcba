"""
Genera un .xlsx con el cronograma de corridas programadas de
C:\\Users\\GCBA\\Desktop\\claude\\*. NO ejecuta nada — solo arma el archivo.

Output: cronograma_corridas.xlsx
"""

from datetime import time
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

OUT = "cronograma_corridas.xlsx"

# Corridas activas (mantener sincronizado con Task Scheduler / Startup folder).
# (hora_inicio_HHMM, nombre, proyecto, script, descripcion)
CORRIDAS = [
    ("09:30", "CorteRaizGCBA_Diaria",             "corte-raiz",      "run_main.bat",           "Cortes de raiz (1ra corrida del dia)"),
    ("11:00", "EspaciosVerdesGCBA_Diaria",        "espacios verdes", "run_pipeline.bat",       "Pipeline diario espacios verdes"),
    ("11:30", "ArboladoGCBA_Plantaciones_Diaria", "arbolado",        "run_plantaciones.bat",   "Plantaciones (preflight + main_plantaciones.py)"),
    ("12:00", "CorteRaizGCBA_Diaria",             "corte-raiz",      "run_main.bat",           "Cortes de raiz (2da corrida del dia)"),
    ("13:00", "ArboladoGCBA_Diaria",              "arbolado",        "run_main.bat",           "Puntuales (preflight + main.py + cancelar denegados)"),
    ("14:30", "ArboladoGCBA_EEVV_Diaria",         "arbolado",        "run_eevv.bat",           "EEVV (preflight + main_eevv.py --continue-on-error)"),
]

# Slots horarios — cada 30 min de 06:00 a 22:00
HORA_INICIO = 6
HORA_FIN    = 22

# Colores
ROJO     = PatternFill(start_color="FFE4E1", end_color="FFE4E1", fill_type="solid")  # ocupado
VERDE    = PatternFill(start_color="E8F5E9", end_color="E8F5E9", fill_type="solid")  # libre
AMARILLO = PatternFill(start_color="FFF9C4", end_color="FFF9C4", fill_type="solid")  # buffer (30 min post-corrida)
HEADER   = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
TITULO   = PatternFill(start_color="305496", end_color="305496", fill_type="solid")

borde = Border(
    left=Side(style="thin", color="CCCCCC"),
    right=Side(style="thin", color="CCCCCC"),
    top=Side(style="thin", color="CCCCCC"),
    bottom=Side(style="thin", color="CCCCCC"),
)


def _gen_slots():
    for h in range(HORA_INICIO, HORA_FIN):
        for m in (0, 30):
            yield f"{h:02d}:{m:02d}"


def main():
    wb = Workbook()
    ws = wb.active
    ws.title = "Cronograma"

    # -----------------------------------------------------------------
    # Título y notas
    # -----------------------------------------------------------------
    ws.merge_cells("A1:E1")
    ws["A1"] = "Cronograma de corridas programadas - C:\\Users\\GCBA\\Desktop\\claude"
    ws["A1"].font = Font(bold=True, size=14, color="FFFFFF")
    ws["A1"].fill = TITULO
    ws["A1"].alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 26

    ws["A2"] = "Lun a Vie. Keep-alive SAP corre continuo desde el login (no ocupa slot)."
    ws["A2"].font = Font(italic=True, color="555555")
    ws.merge_cells("A2:E2")

    # -----------------------------------------------------------------
    # Tabla principal: Hora | Estado | Tarea | Proyecto | Script
    # -----------------------------------------------------------------
    HEADER_ROW = 4
    headers = ["Hora", "Estado", "Tarea", "Proyecto", "Script"]
    for col, h in enumerate(headers, start=1):
        c = ws.cell(row=HEADER_ROW, column=col, value=h)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = HEADER
        c.alignment = Alignment(horizontal="center", vertical="center")
        c.border = borde
    ws.row_dimensions[HEADER_ROW].height = 22

    # Mapeo hora -> corrida (para resolver O(1))
    por_hora = {h: c for (h, *_), c in zip(CORRIDAS, [(n, p, s, d) for _, n, p, s, d in CORRIDAS])}
    por_hora = {h: (n, p, s, d) for (h, n, p, s, d) in CORRIDAS}
    # Slots de "buffer" (30 min después de cada corrida) — solo informativo
    horas_buffer = set()
    for h in por_hora:
        hh, mm = int(h[:2]), int(h[3:])
        mm += 30
        if mm == 60:
            hh += 1; mm = 0
        horas_buffer.add(f"{hh:02d}:{mm:02d}")

    fila = HEADER_ROW + 1
    for slot in _gen_slots():
        ws.cell(row=fila, column=1, value=slot).alignment = Alignment(horizontal="center")
        if slot in por_hora:
            nombre, proy, script, desc = por_hora[slot]
            ws.cell(row=fila, column=2, value="OCUPADO").alignment = Alignment(horizontal="center")
            ws.cell(row=fila, column=3, value=nombre)
            ws.cell(row=fila, column=4, value=proy)
            ws.cell(row=fila, column=5, value=script)
            fill = ROJO
        elif slot in horas_buffer:
            ws.cell(row=fila, column=2, value="buffer post-corrida").alignment = Alignment(horizontal="center")
            ws.cell(row=fila, column=3, value="(reservado: corrida anterior puede seguir corriendo)")
            ws.cell(row=fila, column=4, value="")
            ws.cell(row=fila, column=5, value="")
            fill = AMARILLO
        else:
            ws.cell(row=fila, column=2, value="LIBRE").alignment = Alignment(horizontal="center")
            ws.cell(row=fila, column=3, value="")
            ws.cell(row=fila, column=4, value="")
            ws.cell(row=fila, column=5, value="")
            fill = VERDE

        for col in range(1, 6):
            c = ws.cell(row=fila, column=col)
            c.fill = fill
            c.border = borde
        fila += 1

    # Anchos
    ws.column_dimensions["A"].width = 10
    ws.column_dimensions["B"].width = 22
    ws.column_dimensions["C"].width = 38
    ws.column_dimensions["D"].width = 22
    ws.column_dimensions["E"].width = 26

    # -----------------------------------------------------------------
    # Solapa 2: lista de tareas (resumen)
    # -----------------------------------------------------------------
    ws2 = wb.create_sheet("Resumen")
    ws2.merge_cells("A1:F1")
    ws2["A1"] = "Resumen de tareas programadas"
    ws2["A1"].font = Font(bold=True, size=13, color="FFFFFF")
    ws2["A1"].fill = TITULO
    ws2["A1"].alignment = Alignment(horizontal="center")
    ws2.row_dimensions[1].height = 22

    headers2 = ["Hora", "Días", "Tarea", "Proyecto", "Script", "Descripción"]
    for col, h in enumerate(headers2, start=1):
        c = ws2.cell(row=3, column=col, value=h)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = HEADER
        c.alignment = Alignment(horizontal="center")
        c.border = borde

    filas2 = [
        ("AtLogon", "Diario al iniciar sesión", "ArboladoGCBA_KeepAlive (shortcut)",
         "arbolado", "run_sap_keepalive.bat",
         "Ping SAP cada 7 min para evitar WSAECONNRESET. No interfiere con corridas."),
    ]
    for h, n, p, s, d in CORRIDAS:
        filas2.append((h, "Lun-Vie", n, p, s, d))

    for i, (hora, dias, nombre, proy, script, desc) in enumerate(filas2, start=4):
        ws2.cell(row=i, column=1, value=hora).alignment = Alignment(horizontal="center")
        ws2.cell(row=i, column=2, value=dias).alignment = Alignment(horizontal="center")
        ws2.cell(row=i, column=3, value=nombre)
        ws2.cell(row=i, column=4, value=proy)
        ws2.cell(row=i, column=5, value=script)
        ws2.cell(row=i, column=6, value=desc)
        for col in range(1, 7):
            ws2.cell(row=i, column=col).border = borde

    ws2.column_dimensions["A"].width = 11
    ws2.column_dimensions["B"].width = 22
    ws2.column_dimensions["C"].width = 34
    ws2.column_dimensions["D"].width = 18
    ws2.column_dimensions["E"].width = 24
    ws2.column_dimensions["F"].width = 60

    wb.save(OUT)
    print(f"Archivo generado: {OUT}")


if __name__ == "__main__":
    main()
