"""
Reparación puntual: crea SOLO el ARME (IW36) para órdenes ARRE que ya estaban
cargadas pero quedaron sin suborden. Después escribe orden + ARME + PROG al Drive.

Caso de uso: los 3 avisos del skip_avisos.txt al 29/05/2026 — ya tenían orden ARRE
de pruebas previas, solo faltaba el ARME.

NO crea órdenes ARRE nuevas. NO toca el aviso. Solo IW36 + Drive.
"""
import logging
import time
from datetime import datetime
import win32com.client

from sap_client import procesar_iw36
from drive_client import get_sheet_instance, leer_avisos_pendientes, escribir_resultados
from report_pdf import registrar_corrida

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(), logging.FileHandler("arbolado.log", encoding="utf-8")],
)
logger = logging.getLogger(__name__)

# (aviso_num, orden_arre_existente)
CASOS = [
    ("S00527619/26", "408326926"),
]


def _get_session():
    sap = win32com.client.GetObject("SAPGUI")
    return sap.GetScriptingEngine.Children(0).Children(0)


def _leer_titulo_orden(session, nro: str) -> str:
    """Abre IW33 con la orden y lee el campo título."""
    session.StartTransaction("IW33")
    time.sleep(1.0)
    # descartar popups
    for w in ("wnd[2]", "wnd[1]"):
        try:
            session.findById(w).sendVKey(0)
            time.sleep(0.3)
        except Exception:
            pass
    session.findById("wnd[0]/usr/ctxtCAUFVD-AUFNR").Text = nro
    session.findById("wnd[0]").sendVKey(0)
    time.sleep(1.2)
    KOPF = ("wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1100"
            "/subSUB_KOPF:SAPLCOIH:1102")
    return session.findById(f"{KOPF}/txtCAUFVD-KTEXT").Text.strip()


def main():
    session = _get_session()
    sheet = get_sheet_instance()
    avisos_drive = {a.numero: a for a in leer_avisos_pendientes()}
    logger.info(f"Avisos INIC en el Drive: {len(avisos_drive)}")

    inicio = datetime.now()
    exitosos = []
    errores = []

    for aviso_num, orden in CASOS:
        try:
            logger.info(f"--- Reparando {aviso_num} (orden existente {orden}) ---")
            titulo = _leer_titulo_orden(session, orden)
            if not titulo.upper().endswith("PPU"):
                titulo = (titulo + " PPU").strip()
            logger.info(f"Titulo: '{titulo}'")

            arme = procesar_iw36(orden, titulo)
            if not arme or arme.startswith("%"):
                errores.append({"aviso": aviso_num,
                                "error": f"ARME no se pudo leer (orden={orden})"})
                continue

            aviso_obj = avisos_drive.get(aviso_num)
            if not aviso_obj:
                errores.append({
                    "aviso": aviso_num,
                    "error": f"ARME={arme} creado pero el aviso no esta INIC en el Drive; cargar a mano",
                })
                continue

            escribir_resultados(sheet, aviso_obj.posiciones, orden, arme)
            exitosos.append({
                "aviso": aviso_num,
                "orden": orden,
                "arme": arme,
                "posiciones": len(aviso_obj.posiciones),
            })
            logger.info(f"OK {aviso_num}: orden={orden} ARME={arme}")
        except Exception as e:
            logger.error(f"ERROR {aviso_num}: {e}", exc_info=True)
            errores.append({"aviso": aviso_num, "error": str(e)})

    fin = datetime.now()
    try:
        pdf = registrar_corrida(exitosos, errores, inicio, fin,
                                total_pendientes=len(avisos_drive))
        logger.info(f"PDF actualizado: {pdf}")
    except Exception as e:
        logger.error(f"No se pudo actualizar el PDF: {e}", exc_info=True)

    logger.info(f"Reparacion fin: {len(exitosos)} OK, {len(errores)} errores")


if __name__ == "__main__":
    main()
