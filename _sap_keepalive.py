"""
=============================================================================
Keep-alive de la sesión SAP — NO PARTE DE NINGÚN FLUJO DE CARGA.
=============================================================================

Mantiene viva la sesión de SAP GUI para que el servidor (GCBA) no la cierre
por inactividad (WSAECONNRESET).

Mecánica:
    Cada `INTERVALO_SEG` (7 min) intenta agarrar la sesión SAP y:
      - Si SAP no está abierto / no hay sesión → loguea y reintenta.
      - Si la pantalla activa es el "SAP Easy Access" (menú principal) →
        manda un Enter inofensivo (`sendVKey 0`) para generar tráfico al
        servidor y resetear el contador de inactividad.
      - Si está en cualquier OTRA pantalla (IW22, IW31, IW36, popups, etc.)
        → NO toca nada. Esto garantiza que el keep-alive NUNCA interfiera
        con una corrida de `main.py` / `main_plantaciones.py` /
        `_cancelar_denegados.py` / `_campana_a_poda.py` que esté en curso.

Uso:
    py _sap_keepalive.py

    Lo dejás corriendo en una consola PowerShell todo el día. Cuando
    quieras parar: Ctrl+C. También se puede programar con Task Scheduler
    para que arranque solo al iniciar sesión (ver run_sap_keepalive.bat).

Salida:
    Log en `keepalive.log` (encoding utf-8) y stdout. Una línea por intento.
"""

import logging
import sys
import time
from datetime import datetime

import win32com.client

LOG_FILE = "keepalive.log"
INTERVALO_SEG = 7 * 60     # 7 minutos entre intentos
PAUSA_TRAS_ERROR_SEG = 60  # si SAP no está, reintenta cada 1 min hasta el próximo ciclo


def _config_logging() -> None:
    fmt = "%(asctime)s [%(levelname)s] %(message)s"
    logging.basicConfig(
        level=logging.INFO,
        format=fmt,
        handlers=[
            logging.FileHandler(LOG_FILE, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )


logger = logging.getLogger(__name__)


def _get_session():
    """
    Devuelve la sesión SAP o None si SAP no está abierto / no responde.
    NUNCA lanza — el keep-alive no debe matarse por errores transitorios.
    """
    try:
        sap = win32com.client.GetObject("SAPGUI")
        app = sap.GetScriptingEngine
        conn = app.Children(0)
        return conn.Children(0)
    except Exception as e:
        logger.warning(f"SAP no disponible: {e}")
        return None


# Transacciones donde Enter es inofensivo (probado manualmente).
# Útil para usuarios que tienen una transacción de inicio distinta a Easy Access
# (ej. ZAVISOSFULL como pantalla de selección).
# - S000: pantalla "SAP" / "Iniciar SAP Easy Access" (programa SAPMSYST) donde queda
#   SAP al terminar un flujo programado o tras _reset_sap.py (fallback StartTransaction).
#   Verificado el 16/06/2026 (sesión 22): Enter ahí no abre popup ni cambia de pantalla,
#   solo genera tráfico. Sin esto el keep-alive NO pingeaba S000 y SAP podía morir por
#   inactividad entre flujos (justo el WSAECONNRESET que el keep-alive debe evitar).
TX_SAFE_PARA_PING = {"ZAVISOSFULL", "S000"}


def _en_menu_principal(session) -> tuple[bool, str]:
    """
    Devuelve (esta_safe_para_ping, descripcion) sin tocar SAP.
    Se considera "safe" si:
      - Está en SAP Easy Access (título o programa SAPLSMTR_NAVIGATION), o
      - Está en una transacción explícitamente whitelisteada (TX_SAFE_PARA_PING)
        donde sabemos que Enter no dispara nada.
    Si por cualquier motivo no se puede leer, devuelve False (= no tocar nada).
    """
    try:
        titulo = session.findById("wnd[0]").Text or ""
    except Exception:
        return False, "no-wnd[0]"

    titulo_low = titulo.strip().lower()
    if "easy access" in titulo_low:
        return True, f"titulo='{titulo}'"

    # Segundo check: el programa activo. SAP Easy Access usa SAPLSMTR_NAVIGATION.
    try:
        info = session.Info
        programa = (info.Program or "").upper()
        transaccion = (info.Transaction or "").upper()
        if "SAPLSMTR_NAVIGATION" in programa or transaccion in ("", "SESSION_MANAGER"):
            return True, f"programa='{programa}' tx='{transaccion}'"
        if transaccion in TX_SAFE_PARA_PING:
            return True, f"tx whitelisteada='{transaccion}' programa='{programa}'"
        return False, f"transaccion activa='{transaccion}' programa='{programa}'"
    except Exception:
        return False, f"titulo='{titulo}' info=fallo"


def _ping(session) -> bool:
    """Manda Enter en el menú principal. Devuelve True si lo logró."""
    try:
        session.findById("wnd[0]").sendVKey(0)
        return True
    except Exception as e:
        logger.warning(f"Ping (sendVKey 0) falló: {e}")
        return False


def _ciclo() -> bool:
    """
    Un intento de mantener viva la sesión. Loguea siempre el resultado.

    Devuelve True si la sesión SAP estaba disponible (haya hecho ping o no),
    False si SAP no estaba abierto. El caller usa esa info para decidir el
    tiempo de espera al próximo ciclo: corto si aún no hay SAP (detectar
    apertura rápido), largo si ya hay sesión (intervalo normal de keep-alive).
    """
    session = _get_session()
    if session is None:
        logger.info("CICLO: SAP no abierto / sin sesión — me quedo esperando")
        return False

    en_menu, motivo = _en_menu_principal(session)
    if en_menu:
        ok = _ping(session)
        if ok:
            logger.info(f"CICLO: ping OK ({motivo})")
        else:
            logger.warning(f"CICLO: ping fallo aunque estaba en menú ({motivo})")
    else:
        # SAP en transacción → NO interferir. Solo loguear.
        logger.info(f"CICLO: SAP ocupado, NO toco nada ({motivo})")
    return True


def main() -> None:
    _config_logging()
    logger.info("=" * 60)
    logger.info(
        f"Keep-alive SAP iniciado — intervalo normal: {INTERVALO_SEG//60} min, "
        f"poll mientras SAP no esté abierto: {PAUSA_TRAS_ERROR_SEG} s"
    )
    logger.info(f"PID Python: {sys.executable}")
    logger.info("=" * 60)

    try:
        while True:
            sesion_ok = False
            try:
                sesion_ok = _ciclo()
            except Exception as e:
                # Última red de seguridad: cualquier excepción no contemplada
                # NO debe matar el loop. Solo loguear y seguir.
                logger.error(f"Ciclo lanzó excepción inesperada: {e}", exc_info=True)
            # Si aún no hay SAP, polleamos rápido (PAUSA_TRAS_ERROR_SEG) para
            # detectar la apertura apenas el usuario abra SAP por primera vez
            # en el día. Cuando ya hay sesión, vamos al intervalo normal.
            espera = INTERVALO_SEG if sesion_ok else PAUSA_TRAS_ERROR_SEG
            time.sleep(espera)
    except KeyboardInterrupt:
        logger.info("Keep-alive detenido por usuario (Ctrl+C). Chau.")


if __name__ == "__main__":
    main()
