"""
Calibración puntual del flujo ACEPTAR PLANTACIONES (sesión 25, 24/06/2026).
Read-only: abre en IW32 la ARRE y el ARME creados en la primera corrida real
(fila 586) y vuelca dos pantallas para calibrar:
  1. Ampliación de la ARRE → campo de especie (USR00 falló con "invalid argument")
  2. Tabla "Modificar status" del ARME → código real de "Aceptada" (ACEP no se halló)
NO graba nada (sale con F3 / descarta popups de "se perderán datos").
"""
import sys
import logging

from sap_client import (
    _get_session, _ir_a_transaccion, _enter, _pausa, _volver,
    _confirmar_advertencias, _seleccionar_tab, _seleccionar_fila_oper,
    _abrir_ampliacion, _dump_arbol_wnd, _descartar_popup_cambios,
    BTN_STATUS_ORDEN, BTN_STATUS_ORDEN_OPER, STATUS_ORDEN_TABLA,
    PAUSA, PAUSA_L,
)
from sap_aceptar_plantaciones import _ir_a_pestana_oper

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

ARRE = "408339536"
ARME = "408339537"


def _abrir_iw32(session, orden):
    _ir_a_transaccion(session, "IW32")
    session.findById("wnd[0]/usr/ctxtCAUFVD-AUFNR").Text = orden
    _enter(session, 1)
    _pausa(PAUSA_L)
    _confirmar_advertencias(session)


def calibrar_ampliacion(session):
    logger.info(f"=== Ampliación de la ARRE {ARRE} ===")
    _abrir_iw32(session, ARRE)
    if not _ir_a_pestana_oper(session):
        logger.error("No se pudo abrir Oper")
        return
    _seleccionar_fila_oper(session, 0)
    _abrir_ampliacion(session)
    _dump_arbol_wnd(session, "wnd[0]", "_calib_ampliacion_dump.txt")
    logger.info("Dump ampliación -> _calib_ampliacion_dump.txt")
    _volver(session)


def calibrar_status_arme(session):
    logger.info(f"=== Tabla de status del ARME {ARME} ===")
    _abrir_iw32(session, ARME)
    _seleccionar_tab(session, "tabpIHKZ")
    _confirmar_advertencias(session)
    presionado = False
    for path in (BTN_STATUS_ORDEN, BTN_STATUS_ORDEN_OPER):
        try:
            session.findById(path).Press()
            presionado = True
            break
        except Exception:
            continue
    if not presionado:
        logger.error("No se encontró botón de status")
        return
    _pausa(PAUSA_L)
    try:
        tabla = session.findById(STATUS_ORDEN_TABLA)
    except Exception as e:
        logger.error(f"No abrió Modificar status: {e}")
        _dump_arbol_wnd(session, "wnd[0]", "_calib_status_arme_dump.txt")
        return
    logger.info(f"[E] Status CON núm.clasif. — filas: {tabla.RowCount}")
    for row in range(tabla.RowCount):
        try:
            cod = session.findById(f"{STATUS_ORDEN_TABLA}/txtJEST_BUF_E-ETX04[1,{row}]").Text.strip()
            desc = session.findById(f"{STATUS_ORDEN_TABLA}/txtJEST_BUF_E-ETX30[2,{row}]").Text.strip()
            if cod or desc:
                logger.info(f"  [E] fila {row}: cod='{cod}' desc='{desc}'")
        except Exception:
            pass

    # Tabla "sin núm.clasif." (status tipo checkbox) — donde podría estar ACEP
    EO = ("wnd[0]/usr/tabsTABSTRIP_0300/tabpANWS"
          "/ssubSUBSCREEN:SAPLBSVA:0302/tblSAPLBSVATC_EO")
    try:
        tablaEO = session.findById(EO)
        total = tablaEO.RowCount
        ncols = tablaEO.Columns.Count
        logger.info(f"[EO] Status SIN núm.clasif. — filas: {total}, columnas: {ncols}")
        seen = {}
        pos = 0
        while pos < total:
            try:
                tablaEO.verticalScrollbar.Position = pos
            except Exception:
                pass
            _pausa(0.4)
            tablaEO = session.findById(EO)
            vis = tablaEO.VisibleRowCount
            for r in range(vis):
                try:
                    vals = [tablaEO.GetCell(r, c).Text.strip() for c in range(ncols)]
                except Exception:
                    vals = None
                if vals and any(vals):
                    seen[pos + r] = vals
            pos += max(vis, 1)
        for k in sorted(seen):
            logger.info(f"  [EO] fila {k}: {seen[k]}")
    except Exception as e:
        logger.info(f"[EO] no disponible o vacía: {e}")

    _dump_arbol_wnd(session, "wnd[0]", "_calib_status_arme_dump.txt")
    logger.info("Dump status ARME -> _calib_status_arme_dump.txt")
    _volver(session)
    _descartar_popup_cambios(session)


def main():
    session = _get_session()
    try:
        calibrar_status_arme(session)
    except Exception as e:
        logger.error(f"Error calibrando status: {e}", exc_info=True)
    try:
        calibrar_ampliacion(session)
    except Exception as e:
        logger.error(f"Error calibrando ampliación: {e}", exc_info=True)


if __name__ == "__main__":
    main()
