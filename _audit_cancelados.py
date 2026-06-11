"""Audita filas del Drive con col E=CANC y reporta su col O.
Sirve para detectar si quedaron como CANC avisos que NO eran denegado/cancelado."""
from drive_client import _get_sheet, _normalizar, COL_B, COL_E, COL_O

sheet = _get_sheet()
all_rows = sheet.get_all_values()

print(f"{'fila':5} | {'aviso':<16} | {'col E':<6} | col O")
print("-" * 100)

cancelados_ok = 0
cancelados_anomalos = []

for i, row in enumerate(all_rows[1:], start=2):
    def g(idx): return row[idx].strip() if idx < len(row) else ""
    estado = g(COL_E)
    if estado != "CANC":
        continue
    aviso = g(COL_B)
    cond_raw = g(COL_O)
    cond_norm = _normalizar(cond_raw)
    es_anomalo = not (cond_norm.startswith("denegado") or cond_norm.startswith("cancelado"))
    flag = "** ANOMALO **" if es_anomalo else ""
    print(f"{i:5} | {aviso:<16} | {estado:<6} | {cond_raw[:60]!r}  {flag}")
    if es_anomalo:
        cancelados_anomalos.append((i, aviso, cond_raw))
    else:
        cancelados_ok += 1

print()
print(f"Total CANC: {cancelados_ok + len(cancelados_anomalos)}")
print(f"  Esperados (col O empieza con denegado/cancelado): {cancelados_ok}")
print(f"  ANOMALOS (col O distinta): {len(cancelados_anomalos)}")
if cancelados_anomalos:
    print()
    print("ANOMALOS detallados:")
    for f, a, c in cancelados_anomalos:
        print(f"  fila {f} | {a} | col O = {c!r}")
