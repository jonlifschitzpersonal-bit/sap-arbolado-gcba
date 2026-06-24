"""Diagnóstico read-only de un aviso en IW22 (estado + orden vinculada)."""
import logging
from sap_client import (
    _get_session, _ir_a_transaccion, _reset_a_menu_principal, _enter, _pausa,
    _leer_campo, _barra_estado, _dump_arbol_wnd, PAUSA_L,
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
    estado = _leer_campo(s, "wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/txtRIWO00-ASTXT")
    logger.info(f"Aviso {AVISO}: estado(ASTXT)='{estado}'")
    # Campo de orden vinculada en la cabecera del aviso
    for cand in ("ctxtRIWO00-AUFNR", "txtRIWO00-AUFNR", "ctxtVIQMEL-AUFNR"):
        path = f"wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/{cand}"
        try:
            v = _leer_campo(s, path)
            logger.info(f"  {cand} = '{v}'")
        except Exception:
            pass
    logger.info(f"barra: '{_barra_estado(s)}'")
    _dump_arbol_wnd(s, "wnd[0]", "_diag_aviso_dump.txt")
    _reset_a_menu_principal(s)

if __name__ == "__main__":
    main()
