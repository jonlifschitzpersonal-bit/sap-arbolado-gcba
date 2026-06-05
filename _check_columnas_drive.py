"""Lee las filas del Drive de los 5 avisos nuevos + 1 que cargo OK y muestra
todas las columnas para ver si alguna refleja el grupo planif (ARP/ARS)."""
from drive_client import _get_sheet

sheet = _get_sheet()
all_rows = sheet.get_all_values()
header = all_rows[0]

# avisos a buscar
TARGETS = {
    "S00673518/26", "S00673291/26", "S00671827/26",
    "S00671811/26", "S00675208/26", "S00667081/26",
}

import string
def col_letter(i):  # 0-based -> A,B,..,AA,...
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s

print(f"{'col':4} | {'header':<25} | values...")
print("-" * 100)

# Imprimir solo las columnas donde alguna fila target tenga ARP o ARS, o donde haya algun valor distinto
target_rows = [r for r in all_rows[1:] if len(r) > 1 and r[1].strip() in TARGETS]
print(f"Filas target encontradas: {len(target_rows)}")
for r in target_rows:
    print(f"  {r[1]:<15} {r[0][:50]}")

print("\n--- comparacion col por col ---")
for i, h in enumerate(header):
    vals = []
    for r in target_rows:
        v = r[i].strip() if i < len(r) else ""
        vals.append(v)
    # mostrar solo si hay algo
    if any(vals):
        print(f"{col_letter(i):4} | {h[:25]:<25} | " + " | ".join(f"{v[:20]:<20}" for v in vals))
