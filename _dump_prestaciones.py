"""
Read-only: abre IW22 con un aviso, navega a la pestaña Prestaciones y
vuelca el árbol completo de la ventana para calibrar IDs.

Uso:
    py _dump_prestaciones.py --aviso S00662271/26

Sale a `_prestaciones_dump.txt`. NO toca nada (solo Select de la pestaña),
y al final hace /n para volver al menú principal.
"""

import argparse
import logging
import sys

from sap_client import (
    _get_session,
    _ir_a_transaccion,
    _reset_a_menu_principal,
    _escribir_campo,
    _enter,
    _pausa,
    _dump_arbol_wnd,
    PAUSA_L,
)


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)


def _intentar_seleccionar_tab_prestaciones(session) -> str:
    """
    En IW22 los tabs del aviso están bajo `wnd[0]/usr/tabsTAB_GROUP_10/`.
    El tab de Prestaciones suele estar en una posición fija — probamos los
    tab IDs típicos para esa pantalla. Devuelve el ID que funcionó (o "" si
    ninguno anduvo).
    """
    candidatos = [
        f"wnd[0]/usr/tabsTAB_GROUP_10/tabp10\\TAB{i:02d}"
        for i in range(1, 16)
    ]
    for tab_id in candidatos:
        try:
            tab = session.findById(tab_id)
            texto = (tab.Text or "").lower()
            logger.info(f"  candidato {tab_id}: text={texto!r}")
            if "prestaci" in texto:
                tab.Select()
                _pausa(PAUSA_L)
                return tab_id
        except Exception:
            continue
    return ""


def _dump_lista_tabs(session, path: str) -> None:
    """Vuelca a archivo el texto de cada tab del tabstrip principal del aviso."""
    lineas = []
    base = "wnd[0]/usr/tabsTAB_GROUP_10/tabp10\\TAB"
    for i in range(1, 12):
        tid = f"{base}{i:02d}"
        try:
            tab = session.findById(tid)
            lineas.append(f"{tid}  text={tab.Text!r}")
        except Exception as e:
            lineas.append(f"{tid}  -- no existe ({e})")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lineas))
    logger.info(f"Lista de tabs volcada a {path}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--aviso", type=str, required=True)
    parser.add_argument(
        "--out", type=str, default="_prestaciones_dump.txt",
        help="Archivo de salida del dump (default _prestaciones_dump.txt)",
    )
    args = parser.parse_args()

    session = _get_session()

    _reset_a_menu_principal(session)
    _ir_a_transaccion(session, "IW22")
    _escribir_campo(session, "wnd[0]/usr/ctxtRIWO00-QMNUM", args.aviso)
    _enter(session, 1)
    logger.info(f"Aviso {args.aviso} abierto en IW22")

    # 1. Dumpear la lista de tabs primero (para saber cuáles existen)
    _dump_lista_tabs(session, "_iw22_tabs_dump.txt")

    # 2. Seleccionar la pestaña Prestaciones
    tab_id = _intentar_seleccionar_tab_prestaciones(session)
    if tab_id:
        logger.info(f"Pestaña Prestaciones seleccionada: {tab_id}")
    else:
        logger.warning(
            "No se encontró pestaña 'Prestaciones' por nombre. "
            "Revisar _iw22_tabs_dump.txt y reintentar con un TAB id forzado."
        )

    # 3. Dumpear árbol completo de wnd[0]
    _dump_arbol_wnd(session, "wnd[0]", args.out)
    logger.info(f"Dump escrito en {args.out}")

    # 4. Volver al menú principal SIN guardar (descartando cambios si los hubo)
    _reset_a_menu_principal(session)
    logger.info("Vuelto al menú principal. Read-only completo.")


if __name__ == "__main__":
    main()
