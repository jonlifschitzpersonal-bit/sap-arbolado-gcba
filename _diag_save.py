"""Diagnóstico del guardado del aviso en caso B (qué pasa al hacer Grabar)."""
import logging
from sap_client import (
    _get_session, _ir_a_transaccion, _reset_a_menu_principal, _enter, _pausa,
    _leer_campo, _barra_estado, _fijar_status, _dump_arbol_wnd, PAUSA_L,
)
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

AVISO = "S00630286/26"

def main():
    s = _get_session()
    _reset_a_menu_principal(s)
    _ir_a_transaccion(s, "IW22")
    s.findById("wnd[0]/usr/ctxtRIWO00-QMNUM").Text = AVISO
    _enter(s, 1)
    _pausa(PAUSA_L)

    # Grupo planificador actual del aviso (cabecera)
    for cand in ("ctxtVIQMEL-INGRP",
                 "wnd[0]/usr/tabsTABSTRIP_10/tabpSAP_TAB_10_1/ssubSUB_GROUP_10:SAPLIQS0:7235/ctxtVIQMEL-INGRP"):
        try:
            path = cand if cand.startswith("wnd") else f"wnd[0]/usr/{cand}"
            logger.info(f"INGRP via {path} = '{_leer_campo(s, path)}'")
        except Exception:
            pass

    estado = _leer_campo(s, "wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/txtRIWO00-ASTXT")
    logger.info(f"estado ASTXT = '{estado}'")

    # Avanzar status como hace el flujo
    if "VERI" not in estado:
        if "PLAN" not in estado:
            _fijar_status(s, "PLAN")
        _fijar_status(s, "VERI")

    # Intentar guardar (menú Aviso PM > Grabar = menu[0]/menu[7])
    logger.info("Click Grabar (menu[0]/menu[7])...")
    s.findById("wnd[0]/mbar/menu[0]/menu[7]").Select()
    _pausa(PAUSA_L)
    logger.info(f"barra tras Grabar: '{_barra_estado(s)}'")

    # ¿Apareció un popup wnd[1]?
    try:
        s.findById("wnd[1]")
        logger.info(f">>> HAY POPUP wnd[1]: titulo='{s.findById('wnd[1]').Text}'")
        _dump_arbol_wnd(s, "wnd[1]", "_diag_save_popup.txt")
    except Exception:
        logger.info(">>> NO hay popup wnd[1] tras Grabar")

    _dump_arbol_wnd(s, "wnd[0]", "_diag_save_wnd0.txt")
    _reset_a_menu_principal(s)

if __name__ == "__main__":
    main()
