"""
Cambia el CODIGO DE PRESTACION (medida) de un aviso en IW22 / pestaña
Prestaciones (TAB11). Caso de uso inicial: fila 516 mal clasificada
(aviso S00630286/26) que tiene 6.11 (EXTRACCION) y debe quedar en 6.10
(SOLICITUD DE PLANTACIONES) para poder cargarse por aceptar-plantaciones.

Procedimiento (segun Guido/Ale, 05-25/06/2026):
  1. IW22 -> entrar al aviso
  2. Pestania Prestaciones (TAB11)
  3. En la columna "Codigo medidas" (ctxtVIQMSM-MNCOD[2,0]) borrar el codigo
     viejo y escribir el nuevo -> Enter
  4. Si aparece el popup "Seleccion catalogo", seleccionar la prestacion
  5. Grabar (menu Aviso PM > Grabar)

Por defecto NO graba (modo prueba: escribe el codigo, da Enter, dumpea el
estado y vuelve al menu SIN guardar). Pasar --grabar para confirmar el cambio.

Uso:
    py _cambiar_prestacion.py --aviso S00630286/26 --de 6.11 --a 6.10
    py _cambiar_prestacion.py --aviso S00630286/26 --de 6.11 --a 6.10 --grabar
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
    _barra_estado,
    _pausa,
    _dump_arbol_wnd,
    PAUSA,
    PAUSA_L,
)

LOG_FILE = "arbolado.log"

ID_CAMPO_AVISO = "wnd[0]/usr/ctxtRIWO00-QMNUM"
TAB_PRESTACIONES = "wnd[0]/usr/tabsTAB_GROUP_10/tabp10\\TAB11"
_TBL = (
    "wnd[0]/usr/tabsTAB_GROUP_10/tabp10\\TAB11"
    "/ssubSUB_GROUP_10:SAPLIQS0:7120/tblSAPLIQS0MASSNAHMEN_VIEWER"
)
ID_MNCOD_0 = f"{_TBL}/ctxtVIQMSM-MNCOD[2,0]"
ID_TXTCDSM_0 = f"{_TBL}/ctxtRIWO00-TXTCDSM[3,0]"


def configurar_logging() -> None:
    fmt = "%(asctime)s [%(levelname)s] %(message)s"
    handlers = [
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ]
    logging.basicConfig(level=logging.INFO, format=fmt, handlers=handlers)


logger = logging.getLogger(__name__)


def _leer(session, path: str) -> str:
    try:
        return (session.findById(path).Text or "").strip()
    except Exception:
        return "<no existe>"


def _hay_popup(session) -> bool:
    try:
        session.findById("wnd[1]")
        return True
    except Exception:
        return False


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--aviso", required=True)
    parser.add_argument("--de", required=True, help="Codigo esperado actual (ej 6.11)")
    parser.add_argument("--a", required=True, help="Codigo destino (ej 6.10)")
    parser.add_argument("--grabar", action="store_true",
                        help="Si se pasa, graba el cambio. Default: NO graba (prueba).")
    args = parser.parse_args()

    configurar_logging()
    logger.info("=" * 60)
    logger.info(f"Cambiar prestacion {args.de} -> {args.a} | aviso {args.aviso} "
                f"| {'GRABAR' if args.grabar else 'PRUEBA (no graba)'}")
    logger.info("=" * 60)

    session = _get_session()

    _reset_a_menu_principal(session)
    _ir_a_transaccion(session, "IW22")
    _escribir_campo(session, ID_CAMPO_AVISO, args.aviso)
    _enter(session, 1)

    barra = _barra_estado(session)
    if "bloqueado" in barra.lower():
        raise RuntimeError(f"Aviso {args.aviso} bloqueado (barra: '{barra}')")

    # Pestania Prestaciones
    session.findById(TAB_PRESTACIONES).Select()
    _pausa(PAUSA_L)

    actual = _leer(session, ID_MNCOD_0)
    texto_actual = _leer(session, ID_TXTCDSM_0)
    logger.info(f"Codigo actual MNCOD[2,0] = '{actual}'  ({texto_actual})")

    if actual == args.a:
        logger.info(f"Ya esta en {args.a}; nada que hacer (idempotente).")
        _reset_a_menu_principal(session)
        return
    if actual != args.de:
        logger.warning(
            f"El codigo actual '{actual}' no coincide con el esperado '{args.de}'. "
            "Abortando por seguridad (revisar el aviso)."
        )
        _reset_a_menu_principal(session)
        return

    # Escribir el codigo nuevo en la celda
    campo = session.findById(ID_MNCOD_0)
    campo.SetFocus()
    campo.Text = args.a
    _pausa(PAUSA)
    logger.info(f"Escrito '{args.a}' en MNCOD[2,0]. Enter para validar...")
    _enter(session, 1)
    _pausa(PAUSA_L)

    # Manejar popup si aparece
    if _hay_popup(session):
        logger.warning("Aparecio un popup (wnd[1]). Volcando arbol para calibrar.")
        _dump_arbol_wnd(session, "wnd[1]", "_presta_popup_dump.txt")
        logger.warning("Dump del popup en _presta_popup_dump.txt. NO se graba; "
                       "revisar para calibrar la seleccion del catalogo.")
        # No cerramos a ciegas: dejamos el dump y abortamos sin guardar.
        _reset_a_menu_principal(session)
        return

    # Sin popup: SAP resolvio el codigo directo. Verificar el texto.
    nuevo = _leer(session, ID_MNCOD_0)
    texto_nuevo = _leer(session, ID_TXTCDSM_0)
    logger.info(f"Post-Enter: MNCOD[2,0]='{nuevo}'  ({texto_nuevo})")

    if nuevo != args.a:
        logger.warning(f"El codigo no quedo en '{args.a}' (quedo '{nuevo}'). "
                       "No se graba. Volcando dump.")
        _dump_arbol_wnd(session, "wnd[0]", "_presta_postenter_dump.txt")
        _reset_a_menu_principal(session)
        return

    if not args.grabar:
        logger.info("MODO PRUEBA: el cambio se ve OK pero NO se graba. "
                    "Re-ejecutar con --grabar para confirmar.")
        _dump_arbol_wnd(session, "wnd[0]", "_presta_postenter_dump.txt")
        _reset_a_menu_principal(session)
        return

    # Grabar
    logger.info("Grabando (menu Aviso PM > Grabar)...")
    try:
        session.findById("wnd[0]/mbar/menu[0]/menu[7]").Select()
        _pausa(PAUSA_L)
    except Exception as e:
        logger.warning(f"Menu Grabar fallo ({e}); intento Ctrl+S")
        session.findById("wnd[0]").sendVKey(11)
        _pausa(PAUSA_L)

    barra_post = _barra_estado(session)
    logger.info(f"GRABADO. Barra: '{barra_post}'")
    _reset_a_menu_principal(session)


if __name__ == "__main__":
    main()
