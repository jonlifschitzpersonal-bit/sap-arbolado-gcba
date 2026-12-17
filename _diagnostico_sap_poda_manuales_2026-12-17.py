"""Sólo lectura (IW33): las órdenes de poda lineal hechas a mano que Alexis pidió
completar el 17/12/2026 (Zabala 2300, Cnel Díaz 2500 y 2600). Nombre `_diagnostico_sap*`:
el keep-alive y turno_sap lo ven como corrida. Corta solo si se acerca una ventana."""
import json, sys
from datetime import datetime
import sap_poda_lineal as sap

ORDENES = sys.argv[2:] or ["408384578", "408384579", "408386254", "408386255", "408386252", "408386253"]
TOPE = sys.argv[1] if len(sys.argv) > 1 else "09:59"
res = {}
for n in ORDENES:
    if datetime.now().strftime("%H:%M") >= TOPE:
        print(f"CORTO antes de {n}: son las {datetime.now():%H:%M}"); break
    d = sap.leer_orden(n)
    res[n] = d
    print(n, json.dumps(d, ensure_ascii=False), flush=True)
json.dump(res, open("reportes/poda_manuales_2026-12-17_" + "_".join(ORDENES[:1]) + ".json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
