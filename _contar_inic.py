"""Cuenta todas las filas INIC del Drive agrupadas por col O."""
from collections import Counter
from drive_client import _get_sheet, _normalizar, COL_B, COL_E, COL_O

sheet = _get_sheet()
rows = sheet.get_all_values()[1:]

total_inic = 0
por_condicion = Counter()
ejemplos = {}

for i, row in enumerate(rows):
    row_num = i + 2
    def get(c): return row[c].strip() if c < len(row) else ""
    if get(COL_E) != "INIC":
        continue
    if not get(COL_B):
        continue
    total_inic += 1
    cond_raw = get(COL_O)
    cond_norm = _normalizar(cond_raw) or "(vacio)"
    por_condicion[cond_norm] += 1
    if cond_norm not in ejemplos:
        ejemplos[cond_norm] = (row_num, get(COL_B), cond_raw)

print(f"Total filas INIC: {total_inic}\n")
print("Desglose por col O (normalizada):")
for cond, n in por_condicion.most_common():
    fila, aviso, raw = ejemplos[cond]
    print(f"  {n:4d}  '{cond}'  (ej fila {fila}, aviso {aviso}, raw='{raw}')")
