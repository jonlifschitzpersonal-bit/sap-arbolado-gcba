"""
Mueve a la solapa PODA los avisos que en col O del Drive ('puntuales') dicen
"se hace en campaña". El flujo en SAP es simplemente cambiar el Grupo
planificador del aviso a AR1 y grabar (confirmado por Guido / Sharon —
05/06/2026).

Filtro:
  - col E = INIC
  - col O matchea alguno de PREFIJOS_CAMPANA (insensible a tildes y mayúsculas)

Por cada aviso:
  1. IW22 → entrar al detalle del aviso
  2. Campo "Grupo planif." (VIQMEL-INGRP) → AR1
  3. Grabar
  4. Drive: cortar la(s) fila(s) de 'puntuales' y appendear al final de 'PODA'
     (todas las columnas)

Uso:
    py _campana_a_poda.py
    py _campana_a_poda.py --dry-run
    py _campana_a_poda.py --limit 5
    py _campana_a_poda.py --aviso S00XXXXXX/26

Notas:
  - El script es manual (no entra al scheduler). El ritmo de avisos de campaña
    es bajo y conviene revisarlos a ojo antes.
  - NO se toca la pestaña Prestaciones. NO se cambia ningún código de medidas.
  - Si Sharon/Guido confirman después que "cambiar prestacion" / "poda lineal"
    / "corredor" también requieren este flujo, agregar los prefijos en
    PREFIJOS_CAMPANA. Hoy esos casos se manejan a mano.
"""

import argparse
import logging
import os
import sys
from datetime import datetime

from drive_client import (
    Aviso,
    Posicion,
    _get_sheet,
    _get_spreadsheet,
    _normalizar,
    COL_B,
    COL_E,
    COL_O,
)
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

# Grupo planificador destino. Por ahora fijo (Guido 05/06/2026).
GRUPO_PLANIF_DESTINO = "AR1"

# --- Mapeo de columnas PUNTUALES (origen) → PODA (destino) ---
# Confirmado con Guido 05/06/2026, después de que agregó la columna "aviso" en A.
# Indices 0-based.
SRC_A_DIRECCION       = 0
SRC_B_AVISO           = 1
SRC_O_OBSERVACIONES   = 14
SRC_Q_ESPECIE         = 16
SRC_R_ALTURA          = 17
SRC_U_CLAVE_PODA      = 20
SRC_V_CLAVE_RETIRO    = 21

DST_A_AVISO           = 0    # PODA col A: aviso (nueva)
DST_B_CALLE           = 1    # PODA col B
DST_L_ESPECIE         = 11   # PODA col L
DST_M_ALTURA          = 12   # PODA col M
DST_Y_OBSERVACIONES   = 24   # PODA col Y
DST_AE_CLAVE_MODELO   = 30   # PODA col AE
DST_AF_CLAVE_MODELO_RP = 31  # PODA col AF

PODA_ANCHO = 34   # total de columnas de PODA (A..AH)

# Prefijos en col O (normalizada) que disparan este flujo.
# Variantes para tolerar errores de tipeo en el Drive.
PREFIJOS_CAMPANA = (
    "se hace en campana",
    "se hacen campana",
    "se hace campana",
    "campana",
)

# IDs SAP del aviso
ID_CAMPO_AVISO = "wnd[0]/usr/ctxtRIWO00-QMNUM"

# Campo "Grupo planif." en el detalle del aviso (calibrado a partir de dumps previos:
# _dump_OK.txt línea 41, _texto_btn_dump.txt línea 238).
ID_GRUPO_PLANIF = (
    "wnd[0]/usr/tabsTAB_GROUP_10/tabp10\\TAB01"
    "/ssubSUB_GROUP_10:SAPLIQS0:7235/subCUSTOM_SCREEN:SAPLIQS0:7212"
    "/subSUBSCREEN_2:SAPLIQS0:7326/ctxtVIQMEL-INGRP"
)
# Fallback más corto por si el path con tabstrip cambia en otra release
ID_GRUPO_PLANIF_FALLBACK = "wnd[0]/usr/ctxtVIQMEL-INGRP"


def configurar_logging() -> None:
    fmt = "%(asctime)s [%(levelname)s] %(message)s"
    handlers = [
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ]
    logging.basicConfig(level=logging.INFO, format=fmt, handlers=handlers)


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Drive — lectura
# ---------------------------------------------------------------------------

def leer_avisos_campana() -> list[Aviso]:
    """Avisos con col E=INIC y col O matcheando 'se hace en campaña' (variantes)."""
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
        if not any(condicion.startswith(p) for p in PREFIJOS_CAMPANA):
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
        avisos.setdefault(aviso_num, Aviso(numero=aviso_num)).posiciones.append(posicion)

    result = list(avisos.values())
    logger.info(f"Avisos de campana pendientes: {len(result)}")
    return result


# ---------------------------------------------------------------------------
# Drive — mover filas a PODA
# ---------------------------------------------------------------------------

def _mapear_a_poda(valores_origen: list[str]) -> list[str]:
    """
    Construye una fila de PODA (lista de PODA_ANCHO elementos) con los datos
    relevantes de PUNTUALES en la posición correcta. El resto queda vacío.
    """
    def get(idx):
        return valores_origen[idx] if idx < len(valores_origen) else ""

    out = [""] * PODA_ANCHO
    out[DST_A_AVISO]            = get(SRC_B_AVISO)
    out[DST_B_CALLE]            = get(SRC_A_DIRECCION)
    out[DST_L_ESPECIE]          = get(SRC_Q_ESPECIE)
    out[DST_M_ALTURA]           = get(SRC_R_ALTURA)
    out[DST_Y_OBSERVACIONES]    = get(SRC_O_OBSERVACIONES)
    out[DST_AE_CLAVE_MODELO]    = get(SRC_U_CLAVE_PODA)
    out[DST_AF_CLAVE_MODELO_RP] = get(SRC_V_CLAVE_RETIRO)
    return out


def _siguiente_fila_libre(ws) -> int:
    """Devuelve el row_index (1-based) de la primera fila vacía después del último dato."""
    return len(ws.get_all_values()) + 1


def mover_filas_a_poda(spreadsheet, row_indices: list[int]) -> list[int]:
    """
    Mueve las filas de PUNTUALES a PODA con mapeo de columnas (no copia literal).
    Borra de mayor a menor row_index para no invalidar los índices restantes.
    Devuelve la lista de filas efectivamente borradas.
    """
    nombre_origen = os.getenv("SHEET_NAME", "puntuales")
    src = spreadsheet.worksheet(nombre_origen)
    dst = spreadsheet.worksheet("PODA")

    rows_desc = sorted(set(row_indices), reverse=True)
    borradas = []

    for r in rows_desc:
        try:
            valores_origen = src.row_values(r)
        except Exception as e:
            logger.error(f"No se pudo leer fila {r} de '{nombre_origen}': {e}")
            continue
        if not any(v.strip() for v in valores_origen):
            logger.warning(f"Fila {r} de '{nombre_origen}' esta vacia; se omite move")
            continue

        fila_destino = _mapear_a_poda(valores_origen)
        target_row = _siguiente_fila_libre(dst)
        rng = f"A{target_row}:AH{target_row}"

        # Si el grid de PODA no tiene espacio para esta fila, expandirlo.
        if target_row > dst.row_count:
            faltantes = target_row - dst.row_count
            dst.add_rows(faltantes)
            logger.info(f"PODA: agregadas {faltantes} fila(s) al grid (ahora row_count={dst.row_count})")

        try:
            dst.update(values=[fila_destino], range_name=rng, value_input_option="USER_ENTERED")
            logger.info(
                f"PODA fila {target_row} <- PUNTUALES fila {r} "
                f"(aviso={fila_destino[DST_A_AVISO]}, calle={fila_destino[DST_B_CALLE]})"
            )
        except Exception as e:
            logger.error(f"No se pudo escribir en PODA fila {target_row}: {e}")
            continue

        try:
            src.delete_rows(r)
            borradas.append(r)
            logger.info(f"Drive: fila {r} borrada de '{nombre_origen}'")
        except Exception as e:
            logger.error(
                f"Fila {r} escrita en PODA pero no se pudo borrar de '{nombre_origen}': {e}. "
                "REVISAR a mano para evitar duplicado."
            )
    return borradas


def _ajustar_row_indices(avisos_pendientes: list[Aviso], filas_borradas: list[int]) -> None:
    """Cuando se borran filas, los row_index pendientes que estaban más abajo se corren."""
    for fila in sorted(filas_borradas):
        for aviso in avisos_pendientes:
            for pos in aviso.posiciones:
                if pos.row_index > fila:
                    pos.row_index -= 1


# ---------------------------------------------------------------------------
# SAP — cambiar Grupo planif. a AR1 y grabar
# ---------------------------------------------------------------------------

def _escribir_grupo_planif(session, valor: str) -> bool:
    """Escribe el grupo planificador. Prueba el ID calibrado y un fallback."""
    for path in (ID_GRUPO_PLANIF, ID_GRUPO_PLANIF_FALLBACK):
        try:
            campo = session.findById(path)
            actual = campo.Text.strip()
            if actual == valor:
                logger.info(f"Grupo planif. ya es '{valor}' (path={path}); no se reescribe")
                return True
            campo.Text = valor
            _pausa(0.3)
            logger.info(f"Grupo planif. escrito: '{actual}' -> '{valor}' ({path})")
            return True
        except Exception:
            continue
    return False


def cambiar_grupo_planif_sap(session, numero_aviso: str) -> None:
    """Abre IW22, cambia Grupo planif. a AR1 y graba."""
    logger.info(f"IW22: abriendo aviso {numero_aviso} para cambiar grupo planif a {GRUPO_PLANIF_DESTINO}")
    _reset_a_menu_principal(session)
    _ir_a_transaccion(session, "IW22")

    _escribir_campo(session, ID_CAMPO_AVISO, numero_aviso)
    _enter(session, 1)

    # Aviso bloqueado por otro usuario → SAP no abre el detalle. Abortar limpio.
    barra = _barra_estado(session)
    if "bloqueado" in barra.lower():
        raise RuntimeError(
            f"Aviso {numero_aviso} bloqueado por otro usuario (barra: '{barra}'). "
            "Pedir que lo cierre y reintentar."
        )

    # Escribir AR1 en Grupo planif.
    if not _escribir_grupo_planif(session, GRUPO_PLANIF_DESTINO):
        logger.error("No se pudo escribir Grupo planif. Volcando dump.")
        _dump_arbol_wnd(session, "wnd[0]", "_grupo_planif_dump.txt")
        raise RuntimeError(
            "Campo Grupo planif. (VIQMEL-INGRP) no encontrado — revisar _grupo_planif_dump.txt"
        )

    # Validar el cambio
    _enter(session, 1)

    # Grabar via menú Aviso PM > Grabar
    logger.info(f"IW22: grabando aviso {numero_aviso}")
    try:
        session.findById("wnd[0]/mbar/menu[0]/menu[7]").Select()
        _pausa(PAUSA_L)
    except Exception as e:
        logger.warning(f"Menu Grabar fallo, intento Ctrl+S: {e}")
        try:
            session.findById("wnd[0]").sendVKey(11)
            _pausa(PAUSA_L)
        except Exception as e2:
            raise RuntimeError(f"No se pudo grabar el aviso {numero_aviso}: {e2}")

    barra_post = _barra_estado(session)
    logger.info(f"Aviso {numero_aviso}: grupo planif. = {GRUPO_PLANIF_DESTINO}. Barra: '{barra_post}'")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Cambia Grupo planif. a AR1 y mueve la fila del Drive a la solapa PODA"
    )
    parser.add_argument("--dry-run", action="store_true",
                        help="Lista los avisos sin tocar SAP ni Drive")
    parser.add_argument("--aviso", type=str, default=None,
                        help="Procesar un solo numero de aviso (para testing)")
    parser.add_argument("--limit", type=int, default=None,
                        help="Procesar como maximo N avisos")
    args = parser.parse_args()

    configurar_logging()
    inicio = datetime.now()
    logger.info("=" * 60)
    logger.info(f"Campana -> PODA  |  {inicio.strftime('%Y-%m-%d %H:%M:%S')}")
    if args.dry_run:
        logger.info("MODO DRY-RUN — no se modifica nada")
    logger.info("=" * 60)

    avisos = leer_avisos_campana()

    if not avisos:
        logger.info("No hay avisos de campana pendientes. Fin.")
        return

    if args.aviso:
        avisos = [a for a in avisos if a.numero == args.aviso]
        if not avisos:
            logger.warning(f"Aviso {args.aviso} no encontrado como 'campana' con estado INIC.")
            return

    if args.limit:
        total_orig = len(avisos)
        avisos = avisos[: args.limit]
        logger.info(f"--limit {args.limit}: procesando {len(avisos)} de {total_orig} avisos")

    logger.info(f"Avisos a procesar: {len(avisos)}")
    for av in avisos:
        for p in av.posiciones:
            logger.info(f"  {av.numero} | fila {p.row_index} | cond='{p.condicion}'")

    if args.dry_run:
        logger.info("Dry-run completado.")
        return

    spreadsheet = _get_spreadsheet()
    session = _get_session()

    exitosos = []
    errores = []
    pendientes = list(avisos)

    while pendientes:
        aviso = pendientes.pop(0)
        logger.info(f"--- Procesando aviso {aviso.numero} ---")
        try:
            cambiar_grupo_planif_sap(session, aviso.numero)
        except Exception as e:
            logger.error(f"ERROR aviso {aviso.numero} en SAP: {e}", exc_info=True)
            errores.append({"aviso": aviso.numero, "error": f"SAP: {e}"})
            continue

        # SAP OK → mover filas en el Drive
        row_indices = [p.row_index for p in aviso.posiciones]
        try:
            borradas = mover_filas_a_poda(spreadsheet, row_indices)
        except Exception as e:
            logger.error(f"ERROR aviso {aviso.numero} moviendo Drive: {e}", exc_info=True)
            errores.append({
                "aviso": aviso.numero,
                "error": f"SAP OK pero Drive fallo: {e} — REVISAR a mano",
            })
            continue

        if not borradas:
            errores.append({
                "aviso": aviso.numero,
                "error": "SAP OK pero ninguna fila se movio en el Drive",
            })
            continue

        _ajustar_row_indices(pendientes, borradas)
        exitosos.append(aviso.numero)
        logger.info(f"OK: {aviso.numero} grupo planif=AR1 + filas movidas a PODA")

    fin = datetime.now()
    logger.info("=" * 60)
    logger.info(f"Resumen: {len(exitosos)}/{len(avisos)} avisos OK")
    for ok in exitosos:
        logger.info(f"  OK  {ok}")
    if errores:
        logger.warning(f"Errores ({len(errores)}):")
        for err in errores:
            logger.warning(f"  Aviso {err['aviso']}: {err['error']}")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
