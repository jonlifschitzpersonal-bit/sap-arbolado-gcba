"""Vuelca dos avisos (IW22, recién abiertos, sin tocar status) para comparar campos."""
import logging
from sap_client import (
    _get_session, _ir_a_transaccion, _reset_a_menu_principal, _enter, _pausa,
    _dump_arbol_wnd, PAUSA_L,
)
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

PARES = [("S00630286/26", "_cmp_516.txt"),    # falla (pide Riesgo)
         ("S00630294/26", "_cmp_ok.txt")]     # se guardó bien

def main():
    s = _get_session()
    for av, fn in PARES:
        _reset_a_menu_principal(s)
        _ir_a_transaccion(s, "IW22")
        s.findById("wnd[0]/usr/ctxtRIWO00-QMNUM").Text = av
        _enter(s, 1)
        _pausa(PAUSA_L)
        _dump_arbol_wnd(s, "wnd[0]", fn)
        print(f"{av} -> {fn}")
    _reset_a_menu_principal(s)

if __name__ == "__main__":
    main()
