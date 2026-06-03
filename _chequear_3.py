"""Lee el estado actual de las 3 filas en el Drive."""
from drive_client import _get_sheet, COL_B, COL_C, COL_D, COL_E, COL_O

OBJ = {"S00658277/26", "S00661104/26", "S00658224/26"}
sheet = _get_sheet()
rows = sheet.get_all_values()

for i, row in enumerate(rows):
    aviso = row[COL_B].strip() if COL_B < len(row) else ""
    if aviso in OBJ:
        c = row[COL_C].strip() if COL_C < len(row) else ""
        d = row[COL_D].strip() if COL_D < len(row) else ""
        e = row[COL_E].strip() if COL_E < len(row) else ""
        o = row[COL_O].strip() if COL_O < len(row) else ""
        print(f"fila {i+1}: aviso={aviso} | C='{c}' | D='{d}' | E='{e}' | O='{o}'")
