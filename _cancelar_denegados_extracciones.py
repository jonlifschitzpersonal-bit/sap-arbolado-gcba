"""
Cancela avisos denegados/cancelados de la solapa EXTRACCIONES en SAP (IW22).

Clon del flujo de `_cancelar_denegados.py` (puntuales) adaptado a extracciones.
Reutiliza los helpers YA CALIBRADOS de ese módulo (editor de texto largo, popup de
status post-grabado, verificación anti-falso-positivo) y sólo cambia:

  - FUENTE DRIVE: solapa EXTRACCIONES (`extracciones_drive._get_sheet`), filtrando
    filas con col E == INIC y col L (denegado/cancelado). En puntuales la marca vive
    en col O de la solapa `puntuales`; acá está en col L de otra solapa.

  - GRUPO PLANIF.: el flujo de puntuales fuerza INGRP→ARP porque la prestación de
    poda (6.06) sólo es válida con ARP. Extracciones usa otra prestación/grupo, así
    que acá NO se fuerza ARP por defecto (pisaría un grupo válido y dispararía el
    popup "Las Prestaciones no corresponden al Grp. Planif"). Si en la calibración
    aparece ese popup, pasar --forzar-grupo <COD> con el grupo correcto de extracciones.

  - ESCRITURA DRIVE: col E = CANC, con la misma defensa anti-desfase de filas
    (reubicar por nº de aviso + estado INIC sobre un snapshot fresco antes de escribir).

Flujo SAP por aviso (idéntico a puntuales): IW22 → texto largo "el ejemplar no
requiere intervención" → PLAN → CANC → grabar por menú → reabrir y VERIFICAR que
SAP quedó realmente en CANC (si no, NO se marca CANC en el Drive).

Uso:
    py _cancelar_denegados_extracciones.py --dry-run          # lista, no toca nada
    py _cancelar_denegados_extracciones.py --aviso S00695761/26   # calibrar 1
    py _cancelar_denegados_extracciones.py --limit 5
    py _cancelar_denegados_extracciones.py                    # batch completo
    py _cancelar_denegados_extracciones.py --forzar-grupo AR1 # si aparece popup grupo
"""

import argparse
import logging
import sys
from datetime import datetime

import gspread

import _cancelar_denegados as cd
from extracciones_drive import (
    _get_sheet,
    _normalizar,
    _parsear_aviso_col_b,
    _primer_aviso,
    MARCAS_EXCLUIR_L,
    COL_B,
    COL_E,
    COL_L,
)
from sap_client import (
    SapNoAbrioPantalla,
    _get_session,
    _ir_a_transaccion,
    _escribir_campo,
    _enter,
    _volver,
    _guardar,
    _fijar_status,
    _barra_estado,
    _pausa,
    _dump_arbol_wnd,
    _ID_INGRP_PRIMARY,
    _ID_INGRP_FALLBACK,
    PAUSA_L,
)

LOG_FILE = "extracciones.log"

logger = logging.getLogger(__name__)


def configurar_logging() -> None:
    fmt = "%(asctime)s [%(levelname)s] %(message)s"
    handlers = [
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ]
    logging.basicConfig(level=logging.INFO, format=fmt, handlers=handlers)


# ---------------------------------------------------------------------------
# Drive
# ---------------------------------------------------------------------------

def leer_denegados_pendientes() -> list[dict]:
    """
    Lee la solapa EXTRACCIONES y devuelve las filas con col E == INIC y col L que
    contenga 'denegado' o 'cancelado' (insensible a tildes/mayúsculas). Devuelve una
    lista de dicts {row_index, aviso, condicion} deduplicada por nº de aviso.
    """
    sheet = _get_sheet()
    all_rows = sheet.get_all_values()
    data_rows = all_rows[1:]  # encabezado fila 1

    vistos: dict[str, dict] = {}

    for i, row in enumerate(data_rows):
        row_index = i + 2

        def get_col(col_idx: int, r=row) -> str:
            return r[col_idx].strip() if col_idx < len(r) else ""

        aviso_crudo = get_col(COL_B)
        estado = get_col(COL_E)
        condicion_raw = get_col(COL_L)
        condicion = _normalizar(condicion_raw)

        if not aviso_crudo:
            continue
        if estado != "INIC":
            continue
        if not any(m in condicion for m in MARCAS_EXCLUIR_L):
            continue

        aviso, n_avisos = _parsear_aviso_col_b(aviso_crudo)
        if not aviso:
            continue
        if n_avisos >= 2:
            logger.warning(
                f"Fila {row_index}: col B tiene {n_avisos} avisos ({aviso_crudo!r}) "
                f"— se saltea la cancelación hasta que quede uno solo"
            )
            continue

        if aviso not in vistos:
            vistos[aviso] = {
                "row_index": row_index,
                "aviso": aviso,
                "condicion": condicion_raw,
            }

    result = list(vistos.values())
    logger.info(f"Avisos denegados/cancelados pendientes en EXTRACCIONES: {len(result)}")
    return result


def _localizar_fila(all_rows: list[list[str]], row_index: int, aviso: str):
    """Reubica la fila a marcar CANC de forma defensiva (sesión 18).

    Camino rápido: si la col B del row_index cacheado sigue siendo el aviso esperado,
    usa ese índice. Si no, reubica por (col B == aviso AND col E == INIC). Si hay
    exactamente una candidata, la usa; si no, devuelve None (no se escribe)."""
    idx0 = row_index - 1
    if 0 <= idx0 < len(all_rows) and COL_B < len(all_rows[idx0]):
        if _primer_aviso(all_rows[idx0][COL_B]) == aviso:
            return row_index

    logger.warning(
        f"Desfase de filas para aviso {aviso}: col B del row_index cacheado "
        f"({row_index}) no coincide. Reubicando por aviso + estado INIC."
    )
    candidatas = [
        i + 1
        for i, r in enumerate(all_rows)
        if (_primer_aviso(r[COL_B]) if COL_B < len(r) else "") == aviso
        and (r[COL_E].strip() if COL_E < len(r) else "") == "INIC"
    ]
    if len(candidatas) == 1:
        logger.warning(f"Aviso {aviso}: reubicado a fila {candidatas[0]}.")
        return candidatas[0]

    logger.error(
        f"Aviso {aviso}: NO se pudo reubicar con seguridad "
        f"(encontró {len(candidatas)} fila(s) INIC con ese aviso). NO se escribe."
    )
    return None


def escribir_cancelado(sheet: gspread.Worksheet, row_index: int, aviso: str) -> None:
    """Marca col E = CANC para la fila del aviso, con defensa anti-desfase."""
    all_rows = sheet.get_all_values()
    row = _localizar_fila(all_rows, row_index, aviso)
    if row is None:
        raise RuntimeError(
            f"Aviso {aviso}: se canceló en SAP pero NO se pudo ubicar la fila en el "
            f"Sheet sin riesgo de corromper vecinas. Marcar a mano E=CANC."
        )
    sheet.batch_update([{"range": f"E{row}", "values": [["CANC"]]}])
    logger.info(f"Drive: fila {row} marcada CANC (aviso {aviso})")


# ---------------------------------------------------------------------------
# SAP
# ---------------------------------------------------------------------------

def _forzar_grupo_planif(session, grupo: str) -> None:
    """Reescribe el Grupo planif. del aviso (VIQMEL-INGRP) al valor dado, si difiere.

    Sólo se usa si se pasa --forzar-grupo (extracciones NO fuerza ARP por defecto)."""
    for path in (_ID_INGRP_PRIMARY, _ID_INGRP_FALLBACK):
        try:
            campo = session.findById(path)
            actual = campo.Text.strip()
            if actual == grupo:
                return
            campo.Text = grupo
            _pausa(0.3)
            logger.info(f"Grupo planif. reescrito: '{actual}' -> '{grupo}'")
            return
        except Exception:
            continue
    logger.warning("No se encontró el campo Grupo planif. (VIQMEL-INGRP) — sigo igual")


def cancelar_aviso_sap(session, numero_aviso: str, forzar_grupo: str = None) -> None:
    """
    Cancela un aviso denegado de extracciones en IW22 (texto largo → PLAN → CANC →
    grabar) y VERIFICA que SAP quedó en CANC. Lanza RuntimeError si no quedó aplicado
    (así el caller NO marca CANC en el Drive).
    """
    logger.info(f"IW22: abriendo aviso denegado {numero_aviso} (extracciones)")
    _ir_a_transaccion(session, "IW22")

    _escribir_campo(session, cd.ID_CAMPO_AVISO, numero_aviso)
    _enter(session, 1)

    # Editor de texto largo (helpers calibrados en _cancelar_denegados)
    if not cd._abrir_texto_aviso(session):
        raise RuntimeError(
            f"No se pudo abrir el editor de texto para {numero_aviso} "
            "(ver _texto_btn_dump.txt)"
        )
    if not cd._escribir_en_editor_texto(session, cd.TEXTO_CANCELACION):
        raise RuntimeError(
            f"No se pudo escribir en el editor de texto para {numero_aviso} "
            "(ver _editor_texto_dump.txt)"
        )

    _volver(session)

    # Extracciones NO fuerza ARP; sólo si el usuario pasó un grupo explícito.
    if forzar_grupo:
        _forzar_grupo_planif(session, forzar_grupo)

    # Leer estado actual para decidir transiciones
    estado_actual = ""
    try:
        estado_actual = session.findById(cd.ID_ESTADO_AVISO).Text
    except Exception:
        pass
    estado_norm = estado_actual.strip().upper()
    logger.info(f"Estado actual del aviso: '{estado_actual}'")

    # Sólo pasar por PLAN si todavía está en INIC (evita retroceder un status ya
    # avanzado, que dejaría el aviso pegado en VERI al grabar — ver S00741961/26).
    if estado_norm.startswith("INIC"):
        _fijar_status(session, "PLAN")
    elif "CANC" not in estado_norm:
        logger.info(f"Aviso ya avanzado ('{estado_actual}'): se omite PLAN, va directo a CANC")

    if "CANC" not in estado_norm:
        _fijar_status(session, "CANC")

    # Grabar via menú Aviso PM > Grabar
    logger.info(f"IW22: guardando cancelación de aviso {numero_aviso}")
    try:
        session.findById("wnd[0]/mbar/menu[0]/menu[7]").Select()
        _pausa(PAUSA_L)
    except Exception as e:
        logger.warning(f"Menú[7] no disponible, usando guardar genérico: {e}")
        _guardar(session)

    # Atender popups encadenados tras el Grabar (status / prestaciones / confirmación)
    grupo_popup = False
    for intento in range(4):
        try:
            wnd1 = session.findById("wnd[1]")
        except Exception:
            break
        txt = (wnd1.Text or "")
        logger.warning(f"Popup tras Grabar de {numero_aviso}: '{txt}'")
        if intento == 0:
            _dump_arbol_wnd(session, "wnd[1]", "_cancel_save_popup_ext.txt")
        low = txt.lower()
        if "prestac" in low or "grp" in low or "planif" in low:
            grupo_popup = True
        if "status" in low:
            cd._seleccionar_status_en_popup(session, "CANC")
        manejado = False
        for btn in ("usr/btnSPOP-OPTION1", "tbar[0]/btn[0]"):
            try:
                wnd1.findById(btn).Press()
                manejado = True
                break
            except Exception:
                continue
        if not manejado:
            try:
                wnd1.sendVKey(0)  # Enter
            except Exception:
                break
        _pausa(PAUSA_L)

    barra = _barra_estado(session)
    logger.info(f"Aviso {numero_aviso}: grabado. Barra: '{barra}'")
    if grupo_popup:
        logger.warning(
            f"Aviso {numero_aviso}: apareció popup de Grupo planif./Prestaciones al "
            f"grabar. Si la cancelación no queda en CANC, recalibrar con --forzar-grupo <COD>."
        )

    # Verificación anti falso positivo (reabre y relee el estado real)
    estado_post = cd._verificar_cancelado_en_sap(session, numero_aviso)
    logger.info(f"Aviso {numero_aviso}: estado verificado en SAP = '{estado_post}'")
    if "CANC" not in estado_post.upper():
        raise RuntimeError(
            f"Aviso {numero_aviso}: tras grabar, SAP reporta estado '{estado_post}' "
            f"(esperado CANC). La cancelación NO quedó aplicada — NO se marca CANC en "
            f"el Drive. Mensaje de barra: '{barra}'"
        )
    logger.info(f"Aviso {numero_aviso}: cancelación CONFIRMADA en SAP (CANC).")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Cancela avisos denegados/cancelados de la solapa EXTRACCIONES en SAP"
    )
    parser.add_argument("--dry-run", action="store_true",
                        help="Lista los avisos sin tocar SAP ni Drive")
    parser.add_argument("--aviso", type=str, default=None,
                        help="Procesar un solo aviso (para calibrar)")
    parser.add_argument("--limit", type=int, default=None,
                        help="Procesar como máximo N avisos")
    parser.add_argument("--forzar-grupo", type=str, default=None, dest="forzar_grupo",
                        help="Forzar el Grupo planif. del aviso a este código antes de grabar "
                             "(sólo si aparece el popup de Prestaciones/Grp. Planif)")
    args = parser.parse_args()

    configurar_logging()
    inicio = datetime.now()
    logger.info("=" * 60)
    logger.info(f"Cancelar denegados EXTRACCIONES — {inicio.strftime('%Y-%m-%d %H:%M:%S')}")
    if args.dry_run:
        logger.info("MODO DRY-RUN — no se modifica nada")
    if args.forzar_grupo:
        logger.info(f"Grupo planif. forzado a: {args.forzar_grupo}")
    logger.info("=" * 60)

    avisos = leer_denegados_pendientes()

    if not avisos:
        logger.info("No hay avisos denegados/cancelados pendientes en EXTRACCIONES. Fin.")
        return

    if args.aviso:
        avisos = [a for a in avisos if a["aviso"] == args.aviso]
        if not avisos:
            logger.warning(
                f"Aviso {args.aviso} no encontrado como denegado/cancelado con estado INIC "
                f"en EXTRACCIONES."
            )
            return

    if args.limit:
        total_orig = len(avisos)
        avisos = avisos[: args.limit]
        logger.info(f"--limit {args.limit}: procesando {len(avisos)} de {total_orig} avisos")

    logger.info(f"Avisos a cancelar: {len(avisos)}")
    for a in avisos:
        logger.info(f"  {a['aviso']} | fila {a['row_index']} | cond='{a['condicion']}'")

    if args.dry_run:
        logger.info("Dry-run completado.")
        return

    sheet = _get_sheet()
    session = _get_session()

    exitosos = []
    errores = []

    from pausa_entre_casos import entre_casos
    for a in entre_casos(avisos):
        session = _get_session()  # SAP pudo haberse reabierto en la pausa
        logger.info(f"--- Cancelando aviso {a['aviso']} (extracciones) ---")
        try:
            cancelar_aviso_sap(session, a["aviso"], forzar_grupo=args.forzar_grupo)
            escribir_cancelado(sheet, a["row_index"], a["aviso"])
            exitosos.append(a["aviso"])
            logger.info(f"OK: {a['aviso']} cancelado (extracciones)")
        except SapNoAbrioPantalla as e:
            logger.error(f"ERROR aviso {a['aviso']}: {e}")
            errores.append({"aviso": a["aviso"], "error": str(e)})
            logger.error("Corto: SAP no esta abriendo IW22. No sigo con los demas.")
            break
        except Exception as e:
            logger.error(f"ERROR aviso {a['aviso']}: {e}", exc_info=True)
            errores.append({"aviso": a["aviso"], "error": str(e)})

    fin = datetime.now()
    logger.info("=" * 60)
    logger.info(f"Resumen: {len(exitosos)}/{len(avisos)} cancelados correctamente")
    if errores:
        logger.warning(f"Errores ({len(errores)}):")
        for err in errores:
            logger.warning(f"  Aviso {err['aviso']}: {err['error']}")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
