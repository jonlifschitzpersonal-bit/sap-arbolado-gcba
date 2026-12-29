r"""Sólo lectura (29/12/2026): cómo muestra SAP la cabecera de órdenes reales (IW33).

    py _diagnostico_sap_cabeceras_2026-12-29.py ORDEN [ORDEN...]

Para confirmar que `sap_client.completar_cabecera` compara contra el texto que SAP muestra.
"""
import sys

import sap_client as s
from sap_aceptar_plantaciones import _buscar_control

ses = s._get_session()
try:
    for orden in sys.argv[1:]:
        s._reset_a_menu_principal(ses)
        s._ir_a_transaccion(ses, "IW33")
        ses.findById("wnd[0]/usr/ctxtCAUFVD-AUFNR").Text = orden
        s._enter(ses, 1)
        s._pausa(s.PAUSA_L)
        s._seleccionar_tab(ses, "tabpIHKZ")
        v = {}
        for c in ("txtCAUFVD-AUFNR", "ctxtCAUFVD-AUART", "ctxtCAUFVD-ILART", "ctxtCAUFVD-INGPR",
                  "ctxtCAUFVD-VAPLZ", "ctxtCAUFVD-GSTRP", "ctxtCAUFVD-GLTRP"):
            x = _buscar_control(ses, c)
            v[c.split("-")[1]] = x.Text if x is not None else None
        print(orden, v, flush=True)
finally:
    s._reset_a_menu_principal(ses)
