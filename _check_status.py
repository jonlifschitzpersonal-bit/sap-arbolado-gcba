"""Chequeo read-only del status de usuario activo de varias órdenes (IW32)."""
import logging
from sap_client import (
    _get_session, _ir_a_transaccion, _enter, _pausa, _volver,
    _confirmar_advertencias, _descartar_popup_cambios, _seleccionar_tab,
    BTN_STATUS_ORDEN, BTN_STATUS_ORDEN_OPER, STATUS_ORDEN_TABLA, PAUSA_L,
)
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

ORDENES = ["408339644", "408339537", "408339583", "408339536"]


def status_activo(session, orden):
    _ir_a_transaccion(session, "IW32")
    session.findById("wnd[0]/usr/ctxtCAUFVD-AUFNR").Text = orden
    _enter(session, 1)
    _pausa(PAUSA_L)
    _confirmar_advertencias(session)
    _seleccionar_tab(session, "tabpIHKZ")
    presionado = False
    for path in (BTN_STATUS_ORDEN, BTN_STATUS_ORDEN_OPER):
        try:
            session.findById(path).Press(); presionado = True; break
        except Exception:
            continue
    if not presionado:
        logger.info(f"{orden}: no se pudo abrir status"); return
    _pausa(PAUSA_L)
    activos = []
    try:
        tabla = session.findById(STATUS_ORDEN_TABLA)
        total = tabla.RowCount
        pos = 0
        while pos < total:
            try:
                tabla.verticalScrollbar.Position = pos
            except Exception:
                pass
            _pausa(0.3)
            tabla = session.findById(STATUS_ORDEN_TABLA)
            vis = max(tabla.VisibleRowCount, 1)
            for r in range(vis):
                try:
                    cod = session.findById(f"{STATUS_ORDEN_TABLA}/txtJEST_BUF_E-ETX04[1,{r}]").Text.strip()
                    sel = session.findById(f"{STATUS_ORDEN_TABLA}/radJ_STMAINT-ANWS[0,{r}]").Selected
                    if sel and cod:
                        activos.append(cod)
                except Exception:
                    continue
            pos += vis
    except Exception as e:
        logger.info(f"{orden}: error leyendo status: {e}")
    logger.info(f">>> {orden}: status de usuario ACTIVO = {activos}")
    _volver(session)
    _descartar_popup_cambios(session)


def main():
    session = _get_session()
    for o in ORDENES:
        try:
            status_activo(session, o)
        except Exception as e:
            logger.info(f"{o}: error {e}")


if __name__ == "__main__":
    main()
