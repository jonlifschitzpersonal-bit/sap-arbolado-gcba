"""Revierte las 3 filas que la corrida 13:00 marcó como PROG con C/D vacías."""
from drive_client import _get_sheet, COL_B, COL_E

AVISOS_ROTOS = {"S00658277/26", "S00661104/26", "S00658224/26"}

sheet = _get_sheet()
rows = sheet.get_all_values()[1:]

updates = []
afectadas = []
for i, row in enumerate(rows):
    row_num = i + 2
    aviso = row[COL_B].strip() if COL_B < len(row) else ""
    estado = row[COL_E].strip() if COL_E < len(row) else ""
    if aviso in AVISOS_ROTOS and estado == "PROG":
        updates.append({"range": f"C{row_num}", "values": [[""]]})
        updates.append({"range": f"D{row_num}", "values": [[""]]})
        updates.append({"range": f"E{row_num}", "values": [["INIC"]]})
        afectadas.append((row_num, aviso))

if not updates:
    print("Nada que revertir.")
else:
    sheet.batch_update(updates)
    print(f"Revertidas {len(afectadas)} fila(s):")
    for r, a in afectadas:
        print(f"  fila {r}: {a} -> E=INIC, C='', D=''")
