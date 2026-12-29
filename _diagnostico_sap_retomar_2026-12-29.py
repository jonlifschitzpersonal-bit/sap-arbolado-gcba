r"""
Sólo lectura (29/12/2026), después de cortar puntuales a mano con SAP muy lento:
  - ¿la orden 408413896 quedó sin clase de actividad ni fechas? (la 408413894 es la de referencia)
  - ¿el aviso que estaba en curso al cortar, S01382860/26, quedó sin orden?

    py _diagnostico_sap_retomar_2026-12-29.py

IW33 e IW23 son de visualizar: no graba nada.
"""
import time

import sap_client as s
from sap_aceptar_plantaciones import _buscar_control, _leer_status_usuario

ses = s._get_session()


def txt(nombre):
    c = _buscar_control(ses, nombre)
    return c.Text.strip() if c is not None else "(no está)"


try:
    for orden in ("408413894", "408413896", "408413895", "408413897"):
        t = time.time()
        s._reset_a_menu_principal(ses)
        s._ir_a_transaccion(ses, "IW33")
        ses.findById("wnd[0]/usr/ctxtCAUFVD-AUFNR").Text = orden
        s._enter(ses, 1)
        s._pausa(s.PAUSA_L)
        s._seleccionar_tab(ses, "tabpIHKZ")
        s._pausa(s.PAUSA)
        print(f"{orden} | leída {txt('txtCAUFVD-AUFNR')} | {txt('ctxtCAUFVD-AUART')} | {txt('txtCAUFVD-KTEXT')} | "
              f"{_leer_status_usuario(ses)} | cl.actv '{txt('ctxtCAUFVD-ILART')}' | "
              f"inicio '{txt('ctxtCAUFVD-GSTRP')}' | fin '{txt('ctxtCAUFVD-GLTRP')}' | {time.time() - t:.0f} s", flush=True)
    s._reset_a_menu_principal(ses)
    s._ir_a_transaccion(ses, "IW23")
    s._escribir_campo(ses, s.ID_AVISO_QMNUM_ACCESO, "S01382860/26")
    s._enter(ses, 1)
    s._pausa(s.PAUSA_L)
    print(f"aviso S01382860/26 | título '{s._leer_campo(ses, s.ID_AVISO_TITULO)}' | "
          f"estado '{s._leer_campo(ses, s.ID_AVISO_ESTADO)}' | orden '{s._leer_campo(ses, s.ID_AVISO_ORDEN)}' | "
          f"barra '{s._barra_estado(ses)}'")
finally:
    s._reset_a_menu_principal(ses)
