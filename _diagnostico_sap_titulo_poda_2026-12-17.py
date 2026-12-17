r"""
Corrección puntual (17/12/2026): título de la primera orden de poda lineal.

La ARRE 408408614 y su ARME 408408615 salieron con 'Zabala 2278 - PODA LINEAL'
(chapa del 1er árbol). Alexis: en poda de corredor va la cuadra de 100 en 100 ⇒
'Zabala 2200 - PODA LINEAL'. El código ya arma así el título (`titulo_base`).

El nombre `_diagnostico_sap*` es a propósito: así el keep-alive, el supervisor y
`turno_sap` lo ven como una corrida y no le pegan a la sesión única mientras tanto.

    py _diagnostico_sap_titulo_poda_2026-12-17.py            # sólo lee (IW33)
    py _diagnostico_sap_titulo_poda_2026-12-17.py --corregir # IW32 + relectura

Sólo cambia una orden si hoy dice exactamente el título viejo; si dice otra cosa,
o SAP no deja editar el campo, no toca nada y lo informa. Verifica releyendo.
"""
from __future__ import annotations

import sys
import time

from sap_client import (
    _get_session, _ir_a_transaccion, _reset_a_menu_principal, _guardar,
    _barra_estado, _tipo_barra, _confirmar_advertencias,
    _escribir_titulo_con_sufijo, VKEY_ENTER, PAUSA_L,
)
from sap_aceptar_plantaciones import KOPF_BASE

ORDENES = ("408408614", "408408615")          # ARRE, ARME
VIEJO = "Zabala 2278 - PODA LINEAL"
BASE_NUEVA, SUFIJO = "Zabala 2200", " - PODA LINEAL"
NUEVO = BASE_NUEVA + SUFIJO
ID_TITULO = f"{KOPF_BASE}/txtCAUFVD-KTEXT"


def _abrir(s, tcode: str, orden: str) -> None:
    _ir_a_transaccion(s, tcode)
    s.findById("wnd[0]/usr/ctxtCAUFVD-AUFNR").Text = orden
    s.findById("wnd[0]").sendVKey(VKEY_ENTER)
    time.sleep(PAUSA_L)
    if _tipo_barra(s) in ("E", "A"):
        raise RuntimeError(f"{tcode} {orden}: SAP dice '{_barra_estado(s)}'")
    _confirmar_advertencias(s)


def leer_titulo(s, orden: str) -> str:
    _reset_a_menu_principal(s)
    _abrir(s, "IW33", orden)
    titulo = s.findById(ID_TITULO).Text.strip()
    _reset_a_menu_principal(s)
    return titulo


def corregir(s, orden: str) -> str:
    _reset_a_menu_principal(s)
    _abrir(s, "IW32", orden)
    campo = s.findById(ID_TITULO)
    actual = campo.Text.strip()
    if actual != VIEJO:
        _reset_a_menu_principal(s)
        return f"NO SE TOCA: dice '{actual}', no '{VIEJO}'"
    if not campo.Changeable:
        _reset_a_menu_principal(s)
        return "NO SE TOCA: SAP no deja editar el título en IW32"
    _escribir_titulo_con_sufijo(s, ID_TITULO, BASE_NUEVA, SUFIJO)
    s.findById("wnd[0]").sendVKey(VKEY_ENTER)
    time.sleep(PAUSA_L)
    _confirmar_advertencias(s)
    if _tipo_barra(s) in ("E", "A"):
        texto = _barra_estado(s)
        _reset_a_menu_principal(s)
        return f"NO SE GRABÓ: SAP dice '{texto}'"
    _guardar(s)
    barra = f"[{_tipo_barra(s)}] '{_barra_estado(s)}'"
    _reset_a_menu_principal(s)
    return f"grabado -> {barra}"


def main() -> int:
    s = _get_session()
    escribir = "--corregir" in sys.argv
    ok = True
    for orden in ORDENES:
        if escribir:
            print(f"{orden}: {corregir(s, orden)}")
        titulo = leer_titulo(s, orden)
        bien = titulo == NUEVO
        ok &= bien or not escribir
        print(f"{orden}: relectura IW33 = '{titulo}'" + (" OK" if bien else ""))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
