"""
Reparación puntual (sesión 25, 24/06/2026): la primera prueba real de ACEPTAR
PLANTACIONES (fila 586) quedó incompleta:
  - ARRE 408339536: sin la especie en la Ampliación (ARB-DG / USR00)
  - ARME 408339537: status en TFIN (no llegó a ACEP)
El Drive ya quedó en REOK. Este script termina ambas órdenes en IW32 y graba.
"""
import logging

from sap_client import (
    _get_session, _ir_a_transaccion, _enter, _guardar, _pausa,
    _confirmar_advertencias, _descartar_popup_cambios, _barra_estado,
    PAUSA_L,
)
from sap_aceptar_plantaciones import (
    _cargar_ampliacion_primera_clave, _fijar_status_orden_scroll,
)
import aceptar_plantaciones_client as cli

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

ARRE = "408339536"
ARME = "408339537"
FILA = 586


def _especie_de_la_fila():
    sheet = cli.get_sheet_instance()
    rows = sheet.get_all_values()
    fila = rows[FILA - 1]
    especie = fila[cli.COL_T_ESPECIE].strip() if cli.COL_T_ESPECIE < len(fila) else ""
    logger.info(f"Especie leída de la fila {FILA} (col T): '{especie}'")
    return especie


def _abrir_iw32(session, orden):
    _ir_a_transaccion(session, "IW32")
    session.findById("wnd[0]/usr/ctxtCAUFVD-AUFNR").Text = orden
    _enter(session, 1)
    _pausa(PAUSA_L)
    _confirmar_advertencias(session)


def reparar_ampliacion(session, especie):
    logger.info(f"=== ARRE {ARRE}: cargando especie en Ampliación ===")
    _abrir_iw32(session, ARRE)
    _cargar_ampliacion_primera_clave(session, especie)
    _guardar(session)
    logger.info(f"ARRE {ARRE}: guardado. Barra: '{_barra_estado(session)}'")


def reparar_status_arme(session, especie):
    logger.info(f"=== ARME {ARME}: cargando ampliación + pasando a ACEP ===")
    _abrir_iw32(session, ARME)
    # El ARME heredó la ampliación ARB-DG con especie vacía (la ARRE estaba rota
    # al crearlo). Hay que cargarle la especie en SU propia ampliación y guardar
    # antes de poder aceptarlo (ACEP = "Medición Aceptada").
    if especie and not especie.startswith("#"):
        _cargar_ampliacion_primera_clave(session, especie)
        _guardar(session)
        logger.info(f"ARME {ARME}: ampliación guardada. Barra: '{_barra_estado(session)}'")
        # Tras guardar, IW32 vuelve a la pantalla de acceso → re-abrir para el status.
        _abrir_iw32(session, ARME)
    ok = _fijar_status_orden_scroll(session, "ACEP")
    if not ok:
        logger.error("No se pudo seleccionar ACEP — no se graba el ARME")
        return
    _guardar(session)
    logger.info(f"ARME {ARME}: guardado. Barra: '{_barra_estado(session)}'")


def main():
    session = _get_session()
    especie = _especie_de_la_fila()
    if not especie or especie.startswith("#"):
        logger.error(f"Especie inválida ('{especie}') — abortando ampliación")
    else:
        reparar_ampliacion(session, especie)
    reparar_status_arme(session, especie)
    logger.info("Reparación 586 terminada.")


if __name__ == "__main__":
    main()
