"""Verificación READ-ONLY: abre una orden en IW33 (visualizar) y lista las operaciones."""
import sys
import time
import sap_client as sc

orden = sys.argv[1] if len(sys.argv) > 1 else "408327418"
session = sc._get_session()

session.StartTransaction("IW33")
time.sleep(1.5)
sc._descartar_popup_cambios(session)

# Pantalla de acceso: nº de orden
try:
    session.findById("wnd[0]/usr/ctxtCAUFVD-AUFNR").Text = orden
except Exception:
    sc._dump_arbol(session, "_verif_iw33_acceso.txt")
    print("No encontré el campo de orden; volqué _verif_iw33_acceso.txt")
    sys.exit(1)

session.findById("wnd[0]").sendVKey(0)
time.sleep(1.5)
sc._descartar_popup_cambios(session)

# Ir a la pestaña Oper.
sc._ir_a_pestana_oper(session)
time.sleep(0.5)
sc._dump_arbol(session, "_verif_orden_oper.txt")

print(f"=== Operaciones de la orden {orden} ===")
for fila in range(8):
    try:
        vornr = session.findById(f"{sc.TABLA_OPER}/txtAFVGD-VORNR[0,{fila}]").Text
    except Exception:
        break
    try:
        ktsch = session.findById(f"{sc.TABLA_OPER}/ctxtAFVGD-KTSCH[5,{fila}]").Text
    except Exception:
        ktsch = "(s/celda)"
    try:
        ltxa1 = session.findById(f"{sc.TABLA_OPER}/txtAFVGD-LTXA1[7,{fila}]").Text
    except Exception:
        ltxa1 = ""
    print(f"  op {vornr!r:8} | clave={ktsch!r:10} | texto={ltxa1!r}")
