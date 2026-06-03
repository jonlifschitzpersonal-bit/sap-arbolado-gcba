"""Cruce condicion -> U y V. Para cada valor de col O, contar U y V."""
from collections import defaultdict, Counter
import gspread
from dotenv import load_dotenv

load_dotenv()
gc = gspread.service_account(filename="credentials.json")
sh = gc.open("Seguimiento Arbolado 2026").worksheet("PUNTUALES")

todas = sh.get_all_values()

cond_u = defaultdict(Counter)
cond_v = defaultdict(Counter)

for i in range(2, len(todas)):
    row = todas[i] + [""] * (22 - len(todas[i]))
    cond = row[14].strip().lower()
    u = row[20].strip()
    v = row[21].strip()
    if u:
        cond_u[cond][u] += 1
    if v:
        cond_v[cond][v] += 1

print("=== U por condicion ===")
for cond, counts in sorted(cond_u.items()):
    print(f"  {cond!r:30}: {dict(counts)}")

print("\n=== V por condicion ===")
for cond, counts in sorted(cond_v.items()):
    print(f"  {cond!r:30}: {dict(counts)}")
