"""
Lee la planilla de Drive, filtra filas a procesar y escribe resultados.
"""

import os
import logging
import unicodedata
from dataclasses import dataclass, field
from typing import Optional
import gspread
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

# Índices de columna (base 0)
COL_B = 1   # Número de aviso
COL_C = 2   # Número de orden ARRE
COL_D = 3   # Número de ARME
COL_E = 4   # Estado (INIC / PROG)
COL_O = 14  # Condición del relevamiento
COL_Q = 16  # Especie
COL_R = 17  # Altura
COL_U = 20  # Clave operación poda
COL_V = 21  # Clave retiro de poda

ESTADOS_VALIDOS = {"aceptado", "segunda posicion", "tercera posicion"}

# Regla confirmada por Guido (03/06/2026): si U/V vienen vacíos en el Drive,
# rellenar según condición. U siempre AR-PP01; V según posición.
DEFAULT_U = "AR-PP01"
DEFAULT_V_POR_CONDICION = {
    "aceptado": "AR-RP01",
    "segunda posicion": "AR-RP02",
    "tercera posicion": "AR-RP03",
}


def _normalizar(texto: str) -> str:
    """Quita tildes, pasa a minúsculas y colapsa espacios — para comparar contra
    los valores 'oficiales' del filtro sin que tildes/mayúsculas/espacios molesten."""
    if not texto:
        return ""
    # Quitar tildes/diacríticos
    nfkd = unicodedata.normalize("NFKD", texto)
    sin_tildes = "".join(c for c in nfkd if not unicodedata.combining(c))
    return " ".join(sin_tildes.lower().split())


@dataclass
class Posicion:
    """Una fila del Drive que corresponde a una posición dentro de un aviso."""
    row_index: int      # fila en la hoja (base 1)
    aviso: str
    especie: str
    altura: str
    clave_poda: str     # col U
    clave_retiro: str   # col V
    condicion: str      # col O
    estado: str         # col E


@dataclass
class Aviso:
    """Agrupa todas las posiciones de un mismo número de aviso."""
    numero: str
    posiciones: list[Posicion] = field(default_factory=list)


def _get_sheet() -> gspread.Worksheet:
    creds_file = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
    spreadsheet_name = os.getenv("SPREADSHEET_NAME", "seguimiento arbolado 2026")
    sheet_name = os.getenv("SHEET_NAME", "puntuales")

    client = gspread.service_account(filename=creds_file)
    spreadsheet = client.open(spreadsheet_name)
    return spreadsheet.worksheet(sheet_name)


def _get_spreadsheet():
    """Devuelve el objeto Spreadsheet completo (para acceder a varias solapas)."""
    creds_file = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
    spreadsheet_name = os.getenv("SPREADSHEET_NAME", "seguimiento arbolado 2026")
    client = gspread.service_account(filename=creds_file)
    return client.open(spreadsheet_name)


def leer_avisos_pendientes(dry_run: bool = False) -> list[Aviso]:
    """
    Lee la planilla y devuelve una lista de Aviso con sus posiciones,
    filtrando solo filas con estado INIC y condición válida.
    """
    sheet = _get_sheet()
    all_rows = sheet.get_all_values()

    # Detectar fila de encabezado: buscar la primera fila donde col E tenga 'Estado' o similar,
    # o simplemente saltar la primera fila si tiene encabezados.
    # Por seguridad, empezamos desde fila 2 (índice 1).
    data_rows = all_rows[1:]  # skip header

    avisos: dict[str, Aviso] = {}

    for i, row in enumerate(data_rows):
        row_index = i + 2  # fila real en la hoja (base 1, con header en fila 1)

        def get_col(col_idx: int) -> str:
            return row[col_idx].strip() if col_idx < len(row) else ""

        aviso_num = get_col(COL_B)
        estado = get_col(COL_E)
        condicion_raw = get_col(COL_O)
        condicion = _normalizar(condicion_raw)

        if not aviso_num:
            continue
        if estado != "INIC":
            continue
        if condicion not in ESTADOS_VALIDOS:
            logger.debug(f"Fila {row_index}: aviso {aviso_num} omitido (condición '{condicion_raw}')")
            continue

        clave_poda = get_col(COL_U)
        clave_retiro = get_col(COL_V)
        if not clave_poda:
            clave_poda = DEFAULT_U
            logger.info(f"Fila {row_index} ({aviso_num}): U vacia -> auto-rellenada con {DEFAULT_U}")
        if not clave_retiro:
            default_v = DEFAULT_V_POR_CONDICION.get(condicion, "AR-RP01")
            clave_retiro = default_v
            logger.info(f"Fila {row_index} ({aviso_num}): V vacia -> auto-rellenada con {default_v} (condicion='{condicion}')")

        posicion = Posicion(
            row_index=row_index,
            aviso=aviso_num,
            especie=get_col(COL_Q),
            altura=get_col(COL_R),
            clave_poda=clave_poda,
            clave_retiro=clave_retiro,
            condicion=get_col(COL_O),
            estado=estado,
        )

        if aviso_num not in avisos:
            avisos[aviso_num] = Aviso(numero=aviso_num)
        avisos[aviso_num].posiciones.append(posicion)

    result = list(avisos.values())
    logger.info(f"Avisos pendientes encontrados: {len(result)}")
    if dry_run:
        for av in result:
            logger.info(f"  Aviso {av.numero}: {len(av.posiciones)} posición/es")
            for p in av.posiciones:
                logger.info(f"    fila {p.row_index} | especie={p.especie} | altura={p.altura} | U={p.clave_poda} | V={p.clave_retiro}")
    return result


def escribir_resultados(
    sheet: Optional[gspread.Worksheet],
    posiciones: list[Posicion],
    numero_orden: str,
    numero_arme: str,
    dry_run: bool = False,
) -> None:
    """
    Actualiza col C (orden), col D (ARME) y col E (PROG) para todas las posiciones del aviso.
    """
    if dry_run:
        for p in posiciones:
            logger.info(f"[DRY-RUN] fila {p.row_index}: C={numero_orden} | D={numero_arme} | E=PROG")
        return

    if sheet is None:
        sheet = _get_sheet()

    updates = []
    bold_ranges = []
    for p in posiciones:
        row = p.row_index
        updates.append({"range": f"C{row}", "values": [[numero_orden]]})
        updates.append({"range": f"D{row}", "values": [[numero_arme]]})
        updates.append({"range": f"E{row}", "values": [["PROG"]]})
        bold_ranges.append(f"C{row}:D{row}")

    sheet.batch_update(updates)

    # Aplicar negrita en cols C y D para que los números destaquen
    fmt_bold = {"textFormat": {"bold": True}}
    for rng in bold_ranges:
        sheet.format(rng, fmt_bold)

    logger.info(f"Drive actualizado: orden={numero_orden} ARME={numero_arme} en {len(posiciones)} fila/s")


def get_sheet_instance() -> gspread.Worksheet:
    return _get_sheet()
