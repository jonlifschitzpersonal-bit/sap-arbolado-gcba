r"""
Sólo lectura (18/12/2026): qué datos del árbol tiene CADA posición de una orden.

Alexis, por Uriarte 1816 (orden 408410053): en la segunda posición (AR-PP02) no
figuran los datos del árbol. El log dice que la Ampliación se abrió una vez por
posición y no avisó nada. Esto lee en IW33 especie y altura de cada operación de
poda, y si la fila marcada sigue marcada al volver de la Ampliación.

    py _diagnostico_sap_ampliacion_2026-12-18.py 408410053 408410055 ...

No graba nada: IW33 es visualizar. El nombre `_diagnostico_sap*` es a propósito
(keep-alive, supervisor y turno_sap lo ven como una corrida).
"""
from __future__ import annotations

import os
import sys
import traceback
from datetime import datetime

from sap_client import (
    _get_session, _ir_a_transaccion, _reset_a_menu_principal, _ir_a_pestana_oper,
    _abrir_ampliacion, _volver, _pausa, _enter, _barra_estado,
    AMPLIACION_BASE, TABLA_OPER, PAUSA, PAUSA_L,
)
from sap_aceptar_extracciones import leer_operaciones
from sap_poda_lineal import KOPF_KTSCH_DETALLE


HASTA = os.environ.get("HASTA", "")     # HH:MM: no empieza otra orden desde esa hora


def _txt(s, cid: str) -> str:
    try:
        return s.findById(cid).Text.strip()
    except Exception as e:
        return f"(no se pudo leer: {type(e).__name__})"


def _marcadas(s, n: int) -> list[int]:
    t = s.findById(TABLA_OPER)
    return [i for i in range(n) if t.getAbsoluteRow(i).Selected]


def leer(s, orden: str) -> None:
    _reset_a_menu_principal(s)
    _ir_a_transaccion(s, "IW33")
    s.findById("wnd[0]/usr/ctxtCAUFVD-AUFNR").Text = orden
    _enter(s, 1)
    _pausa(PAUSA_L)
    ops, _ = leer_operaciones(s)
    print(f"\n=== {orden}: {[(f, c) for f, c, _ in ops]}", flush=True)
    n = len(ops)
    for fila, clave, _ in ops:
        if not clave.startswith("AR-PP"):
            continue
        _ir_a_pestana_oper(s)
        s.findById(TABLA_OPER).VerticalScrollbar.Position = 0   # leer_operaciones la deja abajo
        _pausa(PAUSA)
        t = s.findById(TABLA_OPER)
        for i in range(n):                       # una sola marcada: la que se lee
            if bool(t.getAbsoluteRow(i).Selected) != (i == fila):
                t.getAbsoluteRow(i).Selected = (i == fila)
        _pausa(PAUSA)
        antes = _marcadas(s, n)
        _abrir_ampliacion(s)
        print(f"  fila {fila} ({clave}) -> detalle '{_txt(s, KOPF_KTSCH_DETALLE)}' | "
              f"clave campo '{_txt(s, AMPLIACION_BASE + '/ctxtAFVGD-SLWID')}' | "
              f"especie '{_txt(s, AMPLIACION_BASE + '/ctxtAFVGD-USR00')}' | "
              f"altura '{_txt(s, AMPLIACION_BASE + '/ctxtAFVGD-USR05')}'", flush=True)
        _volver(s)
        _pausa(PAUSA)
        _ir_a_pestana_oper(s)
        print(f"      marcadas antes={antes} al volver={_marcadas(s, n)}", flush=True)


def main() -> int:
    s = _get_session()
    try:
        for orden in sys.argv[1:]:
            if HASTA and datetime.now().strftime("%H:%M") >= HASTA:
                print(f"corte a las {HASTA}: quedó sin leer desde {orden}", flush=True)
                break
            try:
                leer(s, orden)
            except Exception as e:
                traceback.print_exc()
                print(f"  {orden}: no se pudo leer — {e} | SAP: {_barra_estado(s)}", flush=True)
    finally:
        _reset_a_menu_principal(s)
    return 0


if __name__ == "__main__":
    sys.exit(main())
