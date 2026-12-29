"""
Cancela avisos denegados en SAP (transacción IW22).

Para cada aviso con col E=INIC y col O que empiece con "denegado" o "cancelado":
  1. Abre el aviso en IW22
  2. Escribe en el texto largo: "el ejemplar no requiere intervención"
  3. Cambia estado: INIC → PLAN → CANC
  4. Guarda
  5. Actualiza col E del Drive a CANC

Uso:
    py _cancelar_denegados.py
    py _cancelar_denegados.py --dry-run
    py _cancelar_denegados.py --limit 5
    py _cancelar_denegados.py --aviso S00XXXXXX

CALIBRACIÓN DEL BOTÓN "TEXTO":
  El ID_BTN_TEXTO puede no estar calibrado. Si el script falla al abrir el
  editor de texto largo, vuelca automáticamente _texto_btn_dump.txt.
  Pasos:
    1. Abrir IW22 con cualquier aviso (detalle abierto)
    2. py sap_inspector.py _texto_btn_dump.txt
    3. Buscar GuiButton/GuiToolbarButton con texto "Texto" o similar
    4. Actualizar ID_BTN_TEXTO más abajo con el ID real
"""

import argparse
import logging
import sys
from datetime import datetime

import gspread

from drive_client import (
    Aviso,
    Posicion,
    _get_sheet,
    _normalizar,
    es_condicion_no_se_carga,
    get_sheet_instance,
    localizar_filas_para_escribir,
    COL_B,
    COL_E,
    COL_O,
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
    _forzar_grupo_planif_puntual,
    PAUSA,
    PAUSA_L,
)

LOG_FILE = "arbolado.log"

TEXTO_CANCELACION = "el ejemplar no requiere intervención"

ID_CAMPO_AVISO = "wnd[0]/usr/ctxtRIWO00-QMNUM"
ID_ESTADO_AVISO = "wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050/txtRIWO00-ASTXT"

# Botón "Texto largo del aviso" (LTMELD) — al lado del campo título.
# Calibrado 01/06/2026 con _texto_btn_dump.txt (línea 216 del dump).
ID_BTN_TEXTO = ("wnd[0]/usr/subSCREEN_1:SAPLIQS0:1050"
                "/subNOTIF_TYPE:SAPLIQS0:1051/btnQMICON-LTMELD")


def configurar_logging() -> None:
    fmt = "%(asctime)s [%(levelname)s] %(message)s"
    handlers = [
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ]
    logging.basicConfig(level=logging.INFO, format=fmt, handlers=handlers)


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Drive
# ---------------------------------------------------------------------------

def leer_denegados_pendientes() -> list[Aviso]:
    """
    Lee la planilla y devuelve avisos con col E=INIC y col O que diga
    'denegado' o 'cancelado' (insensible a tildes, mayúsculas y a un typo).
    """
    sheet = _get_sheet()
    all_rows = sheet.get_all_values()
    data_rows = all_rows[1:]  # skip header

    avisos: dict[str, Aviso] = {}

    for i, row in enumerate(data_rows):
        row_index = i + 2

        def get_col(col_idx: int, r=row) -> str:
            return r[col_idx].strip() if col_idx < len(r) else ""

        aviso_num = get_col(COL_B)
        estado = get_col(COL_E)
        condicion_raw = get_col(COL_O)
        condicion = _normalizar(condicion_raw)

        if not aviso_num:
            continue
        if estado != "INIC":
            continue
        # El MISMO criterio que usa `drive_client` para descartarlas de la carga:
        # si los dos no coinciden, una fila se cae entre las dos sillas (no se
        # carga y no se cancela). Tolera un typo — ver `es_condicion_no_se_carga`.
        if not es_condicion_no_se_carga(condicion):
            continue

        posicion = Posicion(
            row_index=row_index,
            aviso=aviso_num,
            especie="",
            altura="",
            clave_poda="",
            clave_retiro="",
            condicion=condicion_raw,
            estado=estado,
        )

        if aviso_num not in avisos:
            avisos[aviso_num] = Aviso(numero=aviso_num)
        avisos[aviso_num].posiciones.append(posicion)

    result = list(avisos.values())
    logger.info(f"Avisos denegados/cancelados pendientes: {len(result)}")
    return result


def escribir_cancelado(sheet: gspread.Worksheet, posiciones: list[Posicion]) -> None:
    """Actualiza col E = CANC para todas las filas del aviso.

    Defensa contra desfase de filas (sesión 18): relee el Sheet y verifica que la
    col B de cada fila siga siendo el aviso esperado antes de escribir; si alguien
    editó el Sheet durante la corrida, reubica por nº de aviso + estado INIC. Si no
    se puede reubicar con seguridad, NO escribe (para no pisar filas vecinas)."""
    if not posiciones:
        return
    all_rows = sheet.get_all_values()
    filas, ok = localizar_filas_para_escribir(all_rows, posiciones)
    if not ok:
        raise RuntimeError(
            f"Aviso {posiciones[0].aviso}: se canceló en SAP pero NO se pudo ubicar "
            f"la fila en el Sheet sin riesgo de corromper vecinas. Marcar a mano E=CANC."
        )
    updates = [{"range": f"E{row}", "values": [["CANC"]]} for row in filas]
    sheet.batch_update(updates)
    logger.info(f"Drive: {len(filas)} fila(s) marcadas CANC en fila(s) {filas}")


# ---------------------------------------------------------------------------
# SAP
# ---------------------------------------------------------------------------

def _abrir_texto_aviso(session) -> bool:
    """
    Presiona el botón 'Texto' en el detalle del aviso.
    Si falla, vuelca _texto_btn_dump.txt para calibrar ID_BTN_TEXTO.
    """
    try:
        session.findById(ID_BTN_TEXTO).Press()
        _pausa(PAUSA_L)
        return True
    except Exception as e:
        logger.warning(f"Botón Texto no encontrado ({ID_BTN_TEXTO}): {e}")
        logger.warning("Volcando dump a _texto_btn_dump.txt para calibrar ID_BTN_TEXTO")
        _dump_arbol_wnd(session, "wnd[0]", "_texto_btn_dump.txt")
        return False


def _escribir_en_editor_texto(session, texto: str) -> bool:
    """
    Escribe texto en el editor clásico de líneas SAP (tblSAPLSTXXEDITAREA).
    REQUIERE que el editor SAPscript esté configurado como 'Editor de líneas'
    (Pasar a > Cambiar editor en el editor). El editor de Word NO funciona via scripting.

    Busca la primera línea vacía en la columna TXLINE[2,N] y escribe el texto ahí.
    Calibrado 01/06/2026 con _editor_clasico_dump.txt.
    """
    TBL = "wnd[0]/usr/tblSAPLSTXXEDITAREA"
    COL_TEXTO = "txtRSTXT-TXLINE[2,{fila}]"
    MENU_CAMBIAR_EDITOR = "wnd[0]/mbar/menu[2]/menu[2]"  # Pasar a > Cambiar editor

    def _existe_editor_lineas() -> bool:
        try:
            session.findById(TBL)
            return True
        except Exception:
            return False

    # Si SAP abrió el editor en modo Word, alternar a editor de líneas (clásico)
    if not _existe_editor_lineas():
        logger.info("Editor de Word detectado; alternando a editor de lineas via menu")
        try:
            session.findById(MENU_CAMBIAR_EDITOR).Select()
            _pausa(PAUSA_L)
        except Exception as e:
            logger.warning(f"No se pudo seleccionar 'Cambiar editor': {e}")

    if not _existe_editor_lineas():
        logger.warning("Editor clasico (tblSAPLSTXXEDITAREA) no encontrado. Dump: _editor_texto_dump.txt")
        _dump_arbol_wnd(session, "wnd[0]", "_editor_texto_dump.txt")
        return False

    # Buscar la primera línea vacía (suele ser la siguiente a la última con texto)
    fila_destino = None
    for fila in range(40):  # 40 filas alcanza para cualquier texto razonable
        try:
            contenido = session.findById(f"{TBL}/{COL_TEXTO.format(fila=fila)}").Text
            if not contenido.strip():
                fila_destino = fila
                break
        except Exception:
            continue

    if fila_destino is None:
        logger.warning("No se encontro linea vacia en el editor de texto")
        return False

    try:
        session.findById(f"{TBL}/{COL_TEXTO.format(fila=fila_destino)}").Text = texto
        _pausa(0.3)
        logger.info(f"Texto largo escrito en linea {fila_destino}: '{texto}'")
        return True
    except Exception as e:
        logger.warning(f"Error escribiendo en linea {fila_destino} del editor: {e}")
        return False


def _leer_estado_aviso(session) -> str:
    try:
        return session.findById(ID_ESTADO_AVISO).Text or ""
    except Exception:
        return ""


def _seleccionar_status_en_popup(session, codigo: str) -> bool:
    """
    En el popup 'Fijar status de usuario' (wnd[1]) marca el radio del código dado
    (INIC/PLAN/VERI/CANC...). Mismo formato de tabla que el popup que abre
    _fijar_status: radJ_STMAINT-ANWS[0,fila]=radio, txtJEST_BUF_E-ETX04[2,fila]=código.

    Se usa cuando, al grabar, SAP reabre este diálogo: si no se vuelve a marcar CANC,
    el aviso queda con el status que estuviera activo (p.ej. VERI) y la cancelación no
    se aplica (caso S00741961/26, 29/06/2026).
    """
    TBL = "wnd[1]/usr/tblSAPLBSVATC_E"
    try:
        tabla = session.findById(TBL)
    except Exception:
        return False
    for row in range(tabla.RowCount):
        try:
            code = session.findById(f"{TBL}/txtJEST_BUF_E-ETX04[2,{row}]").Text.strip().upper()
        except Exception:
            continue
        if code == codigo.upper():
            try:
                session.findById(f"{TBL}/radJ_STMAINT-ANWS[0,{row}]").Select()
                logger.info(f"Popup post-grabado: seleccionado {codigo} (fila {row})")
                return True
            except Exception as e:
                logger.warning(f"No se pudo seleccionar {codigo} en popup post-grabado: {e}")
                return False
    return False


def _verificar_cancelado_en_sap(session, numero_aviso: str) -> str:
    """
    Reabre el aviso en IW22 (sin grabar) y devuelve su estado de usuario (ASTXT).
    Sirve para confirmar que la cancelación quedó realmente COMMITEADA en SAP, no
    sólo intentada. Releer el estado real cierra el agujero del falso positivo
    (Drive marcaba CANC pero SAP seguía sin cancelar — reportado en S00673094/26 y
    S00673617/26 el 11/06/2026).
    """
    _ir_a_transaccion(session, "IW22")
    try:
        _escribir_campo(session, ID_CAMPO_AVISO, numero_aviso)
        _enter(session, 1)
    except Exception as e:
        logger.warning(f"No se pudo reabrir {numero_aviso} para verificar el estado: {e}")
        return ""
    return _leer_estado_aviso(session)


def cancelar_aviso_sap(session, numero_aviso: str) -> None:
    """
    Ejecuta el flujo de cancelación de un aviso denegado en IW22:
    texto largo → PLAN → CANC → guardar, y VERIFICA que SAP quedó en CANC.
    Lanza RuntimeError si la cancelación no quedó aplicada (así el caller NO
    marca CANC en el Drive).
    """
    logger.info(f"IW22: abriendo aviso denegado {numero_aviso}")
    _ir_a_transaccion(session, "IW22")

    _escribir_campo(session, ID_CAMPO_AVISO, numero_aviso)
    _enter(session, 1)

    # Abrir editor de texto largo
    if not _abrir_texto_aviso(session):
        raise RuntimeError(
            f"No se pudo abrir el editor de texto para {numero_aviso} — "
            "calibrar ID_BTN_TEXTO (ver _texto_btn_dump.txt)"
        )

    # Escribir justificación de cancelación
    if not _escribir_en_editor_texto(session, TEXTO_CANCELACION):
        raise RuntimeError(
            f"No se pudo escribir en el editor de texto para {numero_aviso} "
            "(ver _editor_texto_dump.txt)"
        )

    # Volver al detalle del aviso
    _volver(session)

    # Forzar Grupo planif. = ARP si viene distinto (anomalía SUACI, sesión 13).
    # Sin esto, al grabar SAP dispara el popup "Las Prestaciones no corresponden al
    # Grp. Planif seleccionado" y NO commitea el CANC (el aviso vuelve a INIC).
    # Detectado el 11/06/2026 como causa de 3 cancelaciones que nunca se aplicaron.
    _forzar_grupo_planif_puntual(session)

    # Leer estado actual para saber qué transiciones hacer
    estado_actual = ""
    try:
        estado_actual = session.findById(ID_ESTADO_AVISO).Text
    except Exception:
        pass
    estado_norm = estado_actual.strip().upper()
    logger.info(f"Estado actual del aviso: '{estado_actual}'")

    # Avanzar a PLAN SOLO si el aviso todavía está en INIC (su estado normal recién
    # llegado de SUACI). Si ya está más avanzado por una desincronización Drive↔SAP
    # (p.ej. VERI: el Drive dice INIC pero SAP ya lo verificó), forzar PLAN haría
    # RETROCEDER el status y al grabar SAP reabre el popup de status dejando el aviso
    # pegado en VERI (caso S00741961/26, 29/06/2026). En ese caso vamos directo a CANC.
    if estado_norm.startswith("INIC"):
        _fijar_status(session, "PLAN")
    elif "CANC" not in estado_norm:
        logger.info(f"Aviso ya avanzado ('{estado_actual}'): se omite PLAN, va directo a CANC")

    # Avanzar a CANC (si no está ya cancelado)
    if "CANC" not in estado_norm:
        _fijar_status(session, "CANC")

    # Guardar via menú Aviso PM > Grabar (mismo mecanismo que procesar_iw22)
    logger.info(f"IW22: guardando cancelación de aviso {numero_aviso}")
    try:
        session.findById("wnd[0]/mbar/menu[0]/menu[7]").Select()
        _pausa(PAUSA_L)
    except Exception as e:
        logger.warning(f"Menú[7] no disponible, usando guardar genérico: {e}")
        _guardar(session)

    # El Grabar puede abrir un popup (confirmación / advertencia / texto estándar)
    # que, si no se atiende, deja la transición a CANC sin commitear (barra vacía,
    # estado vuelve a INIC). Atender hasta 4 popups encadenados; dumpear el primero
    # para diagnóstico.
    for intento in range(4):
        try:
            wnd1 = session.findById("wnd[1]")
        except Exception:
            break
        txt = (wnd1.Text or "")
        logger.warning(f"Popup tras Grabar de {numero_aviso}: '{txt}'")
        if intento == 0:
            _dump_arbol_wnd(session, "wnd[1]", "_cancel_save_popup.txt")
        # Si SAP reabre el diálogo 'Fijar status de usuario' al grabar, volver a marcar
        # CANC antes de confirmar; si no, queda el status previo (p.ej. VERI) y la
        # cancelación no se aplica (caso S00741961/26, 29/06/2026).
        if "status" in txt.lower():
            _seleccionar_status_en_popup(session, "CANC")
        # Preferir el botón afirmativo (Sí/Continuar); si no, Enter.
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

    # --- Verificación anti falso positivo ---------------------------------
    # _fijar_status no señala si la transición a CANC se aplicó, y el grabar
    # podría haber sido rechazado por SAP sin que lo detectemos. Reabrimos el
    # aviso y confirmamos que SAP realmente quedó en CANC antes de dejar que el
    # caller marque CANC en el Drive.
    estado_post = _verificar_cancelado_en_sap(session, numero_aviso)
    logger.info(f"Aviso {numero_aviso}: estado verificado en SAP = '{estado_post}'")
    if "CANC" not in estado_post.upper():
        raise RuntimeError(
            f"Aviso {numero_aviso}: tras grabar, SAP reporta estado '{estado_post}' "
            f"(esperado CANC). La cancelación NO quedó aplicada en SAP — NO se marca "
            f"CANC en el Drive. Mensaje de barra al grabar: '{barra}'"
        )
    logger.info(f"Aviso {numero_aviso}: cancelación CONFIRMADA en SAP (CANC).")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="Cancela avisos denegados en SAP")
    parser.add_argument("--dry-run", action="store_true",
                        help="Lista los avisos sin tocar SAP ni Drive")
    parser.add_argument("--aviso", type=str, default=None,
                        help="Procesar un solo aviso (para testing)")
    parser.add_argument("--limit", type=int, default=None,
                        help="Procesar como máximo N avisos")
    args = parser.parse_args()

    configurar_logging()
    inicio = datetime.now()
    logger.info("=" * 60)
    logger.info(f"Cancelar denegados — {inicio.strftime('%Y-%m-%d %H:%M:%S')}")
    if args.dry_run:
        logger.info("MODO DRY-RUN — no se modifica nada")
    logger.info("=" * 60)

    avisos = leer_denegados_pendientes()

    if not avisos:
        logger.info("No hay avisos denegados/cancelados pendientes. Fin.")
        return

    if args.aviso:
        avisos = [a for a in avisos if a.numero == args.aviso]
        if not avisos:
            logger.warning(f"Aviso {args.aviso} no encontrado como denegado/cancelado con estado INIC.")
            return

    if args.limit:
        total_orig = len(avisos)
        avisos = avisos[: args.limit]
        logger.info(f"--limit {args.limit}: procesando {len(avisos)} de {total_orig} avisos")

    logger.info(f"Avisos a cancelar: {len(avisos)}")
    for av in avisos:
        logger.info(f"  {av.numero} | {len(av.posiciones)} fila(s) | cond='{av.posiciones[0].condicion}'")

    if args.dry_run:
        logger.info("Dry-run completado.")
        return

    sheet = get_sheet_instance()
    session = _get_session()

    exitosos = []
    errores = []

    from pausa_entre_casos import entre_casos
    for aviso in entre_casos(avisos):
        session = _get_session()  # SAP pudo haberse reabierto en la pausa
        logger.info(f"--- Cancelando aviso {aviso.numero} ---")
        try:
            cancelar_aviso_sap(session, aviso.numero)
            escribir_cancelado(sheet, aviso.posiciones)
            exitosos.append(aviso.numero)
            logger.info(f"OK: {aviso.numero} cancelado")
        except SapNoAbrioPantalla as e:
            logger.error(f"ERROR aviso {aviso.numero}: {e}")
            errores.append({"aviso": aviso.numero, "error": str(e)})
            logger.error("Corto: SAP no esta abriendo IW22. No sigo con los demas.")
            break
        except Exception as e:
            logger.error(f"ERROR aviso {aviso.numero}: {e}", exc_info=True)
            errores.append({"aviso": aviso.numero, "error": str(e)})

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
