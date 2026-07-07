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
  K  (idx 10) PRESUPUESTO MANTELECTRIC      — nº de presupuesto (clave de agrupación)
  L  (idx 11) LINK PRESUPUESTO MANTELECTRIC — URL al PDF en Drive
  P  (idx 15) ESTADO                        — driver del filtro
  T  (idx 19) ORDEN SAP                     — destino del número (Y solo escribir si vacío)

Filtro de procesamiento:
  col P (ESTADO) normalizada ∈ {"pendiente de ejecucion", "realizado"}
  AND col T (ORDEN SAP) vacía
  AND col L (LINK PRESUPUESTO) no vacía

Agrupación (Guido 11/06/2026): las filas con el MISMO nº de presupuesto (col K)
son UNA sola orden — el presupuesto suele venir dividido en varias filas/ítems del
mismo PDF. `FilaEEVV.cluster_key()` agrupa por presupuesto (o por file_id del PDF
si la col K está vacía); `main_eevv.py` procesa una fila representante por grupo y
escribe el mismo nº de orden en todas las filas del grupo.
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
COL_K_PRESUPUESTO   = 10   # "PRESUPUESTO MANTELECTRIC" — nº de presupuesto (ej 20.013)
COL_L_LINK_PDF      = 11   # "LINK PRESUPUESTO MANTELECTRIC"
COL_P_ESTADO        = 15   # "ESTADO"
COL_T_ORDEN_SAP     = 19   # "ORDEN SAP"

# Verificacion de estructura (se usa SOLO cuando una corrida da 0 pendientes).
# Headers en la fila 1. Si estas columnas clave no estan donde se espera, el
# "0 pendientes" no es confiable. Ver _estructura.py.
FILA_HEADER = 1
HEADERS_ESPERADOS = {
    COL_K_PRESUPUESTO: "PRESUPUESTO MANTELECTRIC",
    COL_L_LINK_PDF:    "LINK PRESUPUESTO MANTELECTRIC",
    COL_P_ESTADO:      "ESTADO",
    COL_T_ORDEN_SAP:   "ORDEN SAP",
}


def verificar_estructura(sheet) -> list[str]:
    """Devuelve discrepancias de headers ([] = estructura OK). Ver _estructura."""
    import _estructura
    return _estructura.verificar_headers(sheet, HEADERS_ESPERADOS, FILA_HEADER)

# Estados procesables (normalizados: sin tildes / lower / espacios colapsados).
# Guido (25/06/2026) confirmó que el filtro debe tomar SIEMPRE estos dos:
# "pendiente de ejecucion" y "realizado" (las órdenes que faltaban cargar
# estaban en estado "realizado"). NO incluye "presupuesto entregado" (etapa
# previa) ni "solicitado".
ESTADOS_PROCESABLES = {"pendiente de ejecucion", "realizado"}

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
    presupuesto: str   # col K — nº de presupuesto (clave de agrupación)
    link_pdf: str      # col L — URL al PDF en Drive
    orden_sap: str     # col T — vacío al filtrar; ya cargado si no

    def file_id(self) -> Optional[str]:
        """Extrae el file_id del PDF de la URL en col L. None si no matchea."""
        return extraer_file_id(self.link_pdf)

    def cluster_key(self) -> str:
        """Clave de agrupación: filas con el MISMO nº de presupuesto son UNA sola
        orden (Guido 11/06/2026 — el presupuesto suele venir dividido en varias
        filas/ítems del mismo PDF). Se usa el nº de presupuesto (col K); si está
        vacío, se cae al file_id del PDF (mismo PDF = mismo presupuesto); último
        recurso, la propia fila (nunca fusionar filas desconocidas)."""
        ppto = _normalizar(self.presupuesto)
        if ppto:
            return f"ppto:{ppto}"
        fid = self.file_id()
        return f"file:{fid}" if fid else f"row:{self.row_index}"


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


def _leer_uris_col_L(sheet: gspread.Worksheet) -> dict[int, str]:
    """Devuelve {row_index (base 1): uri} para las celdas de col L cuyo enlace
    real (Drive) vive en la metadata de la celda y NO en el texto visible:
    smart-chips (chipRuns) y texto con hipervínculo (textFormatRuns / hyperlink).
    Una sola llamada a la Sheets API sobre toda la columna L.
    """
    import requests
    from google.oauth2.service_account import Credentials
    from google.auth.transport.requests import Request

    creds_file = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
    creds = Credentials.from_service_account_file(
        creds_file,
        scopes=["https://www.googleapis.com/auth/spreadsheets.readonly"],
    )
    creds.refresh(Request())
    ssid = sheet.spreadsheet.id
    rng = f"'{SHEET_NAME_EEVV}'!L1:L"
    url = f"https://sheets.googleapis.com/v4/spreadsheets/{ssid}"
    params = {
        "ranges": rng,
        "includeGridData": "true",
        "fields": (
            "sheets/data/rowData/values("
            "hyperlink,"
            "chipRuns/chip/richLinkProperties/uri,"
            "textFormatRuns/format/link/uri)"
        ),
    }
    r = requests.get(
        url, params=params, headers={"Authorization": f"Bearer {creds.token}"}
    )
    r.raise_for_status()
    out: dict[int, str] = {}
    sheets = r.json().get("sheets", [])
    if not sheets:
        return out
    data = (sheets[0].get("data") or [{}])[0]
    for i, rowdata in enumerate(data.get("rowData", [])):
        vals = rowdata.get("values") or []
        if not vals:
            continue
        cell = vals[0]
        uri = cell.get("hyperlink")
        if not uri:
            for cr in cell.get("chipRuns", []) or []:
                uri = (cr.get("chip", {})
                         .get("richLinkProperties", {})
                         .get("uri"))
                if uri:
                    break
        if not uri:
            for tr in cell.get("textFormatRuns", []) or []:
                uri = tr.get("format", {}).get("link", {}).get("uri")
                if uri:
                    break
        if uri:
            out[i + 1] = uri
    return out


def get_sheet_instance() -> gspread.Worksheet:
    return _get_sheet()


# ---------------------------------------------------------------------------
# Lectura
# ---------------------------------------------------------------------------

def leer_pendientes(dry_run: bool = False) -> list[FilaEEVV]:
    """
    Devuelve las filas a procesar:
        col P (ESTADO) normalizada ∈ {"pendiente de ejecucion", "realizado"}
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
        if _normalizar(estado_raw) not in ESTADOS_PROCESABLES:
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
            presupuesto=col(COL_K_PRESUPUESTO),
            link_pdf=link_pdf,
            orden_sap=orden_sap,
        )
        resultado.append(fila)

    # Fallback smart-chip / hyperlink: si el texto visible de col L no trae una
    # URL de Drive (caso típico cuando el PDF se pega como "chip" de Drive en vez
    # de como URL de texto), la URL real vive en la metadata de la celda y
    # get_all_values() no la ve. Se rescata con UNA llamada a la Sheets API.
    faltan_link = [f for f in resultado if not f.file_id()]
    if faltan_link:
        try:
            uris = _leer_uris_col_L(sheet)
        except Exception as e:
            logger.warning(f"No pude leer URIs de smart-chip de col L: {e}")
            uris = {}
        for f in faltan_link:
            uri = uris.get(f.row_index)
            if uri:
                f.link_pdf = uri
                logger.info(
                    f"Fila {f.row_index}: link de col L tomado del smart-chip/"
                    f"hyperlink -> {uri[:80]}"
                )

    logger.info(f"EEVV: {len(resultado)} fila(s) pendiente(s) para procesar")
    if dry_run:
        for f in resultado:
            file_id = f.file_id() or "(no se pudo extraer file_id)"
            logger.info(
                f"  fila {f.row_index} | ppto={f.presupuesto!r} | "
                f"espacio='{f.espacio[:50]}' | file_id={file_id}"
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
