"""
=============================================================================
FLUJO EEVV (Espacios Verdes ARBOLADO) — NO MEZCLAR CON OTROS FLUJOS
=============================================================================

Cliente del Drive para la solapa EEVV del sheet "Seguimiento Arbolado 2026".

Este módulo es exclusivo del flujo EEVV (presupuestos de Mantelectric sobre
arbolado dentro de espacios verdes). NO se usa para puntuales, plantaciones,
cancelación de denegados ni para el proyecto "espacios verdes" stand-alone.
Cuando el usuario pida "corrida de arbolado eevv" se usa este archivo +
`main_eevv.py`.

Estructura de la solapa EEVV (confirmada con get_all_values 07/06/2026):

  Fila 1: headers (FECHA DE CARGA / ESPACIO / REFERENCIA / INTERVENCION /
                   ESPECIE / ... / LINK PRESUPUESTO MANTELECTRIC / MONTO /
                   ok ale / aprobacion sharon / ESTADO / FECHA DE APROBACION /
                   ... / ORDEN SAP / Mes de Liquidacion / ...)
  Fila 2+: datos

Columnas usadas por el flujo:
  B  (idx 1)  ESPACIO                       — referencia legible (no se usa para SAP)
  L  (idx 11) LINK PRESUPUESTO MANTELECTRIC — URL al PDF en Drive
  P  (idx 15) ESTADO                        — driver del filtro
  T  (idx 19) ORDEN SAP                     — destino del número (Y solo escribir si vacío)

Filtro de procesamiento:
  col P (ESTADO) normalizada == "pendiente de ejecucion"
  AND col T (ORDEN SAP) vacía
  AND col L (LINK PRESUPUESTO) no vacía
"""

from __future__ import annotations

import os
import re
import logging
import unicodedata
from dataclasses import dataclass
from typing import Optional

import gspread
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Índices de columna (base 0) — solapa EEVV
# ---------------------------------------------------------------------------

COL_B_ESPACIO       = 1
COL_L_LINK_PDF      = 11   # "LINK PRESUPUESTO MANTELECTRIC"
COL_P_ESTADO        = 15   # "ESTADO"
COL_T_ORDEN_SAP     = 19   # "ORDEN SAP"

# Estado procesable (normalizado: sin tildes / lower / espacios colapsados).
# Guido podría ampliar a "realizado" más adelante; por ahora SOLO el pedido
# explícito: "pendiente de ejecucion".
ESTADO_PROCESABLE = "pendiente de ejecucion"

SHEET_NAME_EEVV = os.getenv("SHEET_NAME_EEVV", "EEVV")

# Regex para extraer file_id de URLs típicas de Drive:
#   https://drive.google.com/file/d/<ID>/view?usp=...
#   https://drive.google.com/open?id=<ID>
_RE_FILE_ID_PATH = re.compile(r"/file/d/([A-Za-z0-9_-]+)")
_RE_FILE_ID_QS   = re.compile(r"[?&]id=([A-Za-z0-9_-]+)")


# ---------------------------------------------------------------------------
# Tipos
# ---------------------------------------------------------------------------

@dataclass
class FilaEEVV:
    row_index: int     # fila real en la hoja (base 1)
    espacio: str       # col B — texto legible (logging)
    estado: str        # col P — estado crudo (para logging)
    link_pdf: str      # col L — URL al PDF en Drive
    orden_sap: str     # col T — vacío al filtrar; ya cargado si no

    def file_id(self) -> Optional[str]:
        """Extrae el file_id del PDF de la URL en col L. None si no matchea."""
        return extraer_file_id(self.link_pdf)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _normalizar(texto: str) -> str:
    """Quita tildes, lower, colapsa espacios — para comparar estados sin sufrir."""
    if not texto:
        return ""
    nfkd = unicodedata.normalize("NFKD", texto)
    sin_tildes = "".join(c for c in nfkd if not unicodedata.combining(c))
    return " ".join(sin_tildes.lower().split())


def extraer_file_id(url: str) -> Optional[str]:
    """Devuelve el file_id de Drive a partir de una URL como las que pega Guido."""
    if not url:
        return None
    m = _RE_FILE_ID_PATH.search(url)
    if m:
        return m.group(1)
    m = _RE_FILE_ID_QS.search(url)
    if m:
        return m.group(1)
    return None


def _get_sheet() -> gspread.Worksheet:
    creds_file = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
    spreadsheet_name = os.getenv("SPREADSHEET_NAME", "Seguimiento Arbolado 2026")
    client = gspread.service_account(filename=creds_file)
    return client.open(spreadsheet_name).worksheet(SHEET_NAME_EEVV)


def get_sheet_instance() -> gspread.Worksheet:
    return _get_sheet()


# ---------------------------------------------------------------------------
# Lectura
# ---------------------------------------------------------------------------

def leer_pendientes(dry_run: bool = False) -> list[FilaEEVV]:
    """
    Devuelve las filas a procesar:
        col P (ESTADO) normalizada == "pendiente de ejecucion"
        AND col T (ORDEN SAP) vacía
        AND col L (LINK PRESUPUESTO) no vacía
    """
    sheet = _get_sheet()
    all_rows = sheet.get_all_values()

    # Fila 1 = headers; datos desde fila 2.
    data_rows = all_rows[1:]
    resultado: list[FilaEEVV] = []

    for i, row in enumerate(data_rows):
        row_index = i + 2

        def col(idx: int) -> str:
            return row[idx].strip() if idx < len(row) else ""

        estado_raw = col(COL_P_ESTADO)
        if _normalizar(estado_raw) != ESTADO_PROCESABLE:
            continue
        orden_sap = col(COL_T_ORDEN_SAP)
        if orden_sap:
            # Ya tiene número cargado → no procesar.
            continue
        link_pdf = col(COL_L_LINK_PDF)
        if not link_pdf:
            logger.info(
                f"Fila {row_index}: estado='{estado_raw}' y T vacía pero col L "
                "sin link de PDF — se omite (sin PDF no hay carga)"
            )
            continue

        fila = FilaEEVV(
            row_index=row_index,
            espacio=col(COL_B_ESPACIO),
            estado=estado_raw,
            link_pdf=link_pdf,
            orden_sap=orden_sap,
        )
        resultado.append(fila)

    logger.info(f"EEVV: {len(resultado)} fila(s) pendiente(s) para procesar")
    if dry_run:
        for f in resultado:
            file_id = f.file_id() or "(no se pudo extraer file_id)"
            logger.info(
                f"  fila {f.row_index} | espacio='{f.espacio[:60]}' | "
                f"file_id={file_id}"
            )
    return resultado


# ---------------------------------------------------------------------------
# Escritura
# ---------------------------------------------------------------------------

def escribir_orden_sap(
    sheet: Optional[gspread.Worksheet],
    fila: FilaEEVV,
    numero_orden: str,
    dry_run: bool = False,
) -> None:
    """Escribe el nº de orden SAP en col T (con negrita) de la fila indicada."""
    if dry_run:
        logger.info(f"[DRY-RUN] fila {fila.row_index}: T={numero_orden}")
        return

    if sheet is None:
        sheet = _get_sheet()

    rng = f"T{fila.row_index}"
    sheet.batch_update([{"range": rng, "values": [[numero_orden]]}])
    sheet.format(rng, {"textFormat": {"bold": True}})
    logger.info(f"Drive actualizado (fila {fila.row_index}): T={numero_orden}")
