"""
=============================================================================
FLUJO PLANTACIONES — NO MEZCLAR CON PUNTUALES NI CAMPAÑA
=============================================================================

Cliente del Drive para la solapa PLANTACIONES del Sheet "Seguimiento Arbolado 2026".

Este módulo es exclusivo del flujo de PLANTACIONES (apertura y cierre de
plantera). NO se usa para puntuales (ver `drive_client.py`) ni para campaña
(ver `_campana_a_poda.py`). Cuando el usuario pida "corrida de plantaciones"
se usa este archivo y `main_plantaciones.py`.

Estructura de la solapa PLANTACIONES (confirmada con Guido 05/06/2026):

  Fila 1: banner azul (descartable)
  Fila 2: headers (n | Direccion | Aviso | ARRE | ARME | Estado SAP | Fecha |
                   Fecha límite | ESTADO DICIEMBRE | Comentario |
                   Mes de Liquidación | Fecha de liberacion de orden |
                   Fecha de plantacion | Inspector | Estado de SAP ale |
                   Observaciones | ...)
  Fila 3: banner intermedio "DIRECCIONES LIQUIDADAS PARA REMPLAZAR" (descartable)
  Fila 4+: datos

Columnas usadas por el flujo:
  A  (0)  n             — número interno (no se usa)
  B  (1)  Direccion     — se pega tal cual como título de la orden
  C  (2)  Aviso         — nº de aviso (puede estar vacío). Formato SXXXXXXXX/YY
  D  (3)  ARRE          — nº de orden ARRE (vacío si la orden no fue creada)
  E  (4)  ARME          — nº de ARME (vacío si el ARME no fue creado)
  F  (5)  Estado SAP    — INIC / PROG / vacío (a procesar) | OPER (cerrado)
  L (11)  Fecha de liberacion de orden — el script procesa SOLO filas con L = hoy

Tabla de operaciones (Oper. en SAP) — primera y segunda clave:
  Y (24)  Clave Modelo 1
  X (23)  Cantidad 1  (duración para la 1ª clave)
  AB(27)  Clave Modelo 2
  AA(26)  Cantidad 2  (duración para la 2ª clave)

Sub-casos (resueltos dentro del flujo, no en el filtro de lectura):
  Caso A — col C vacía + col D vacía → IW31 (crear orden) + IW36 (ARME)
  Caso B — col C llena + col D vacía → IW22 (crear orden desde aviso) + IW36
  Caso C — col D llena + col E vacía → solo IW36

Al terminar: col D = orden ARRE, col E = ARME, col F = "OPER".
"""

import os
import logging
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional

import gspread
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Índices de columna (base 0) — solapa PLANTACIONES
# ---------------------------------------------------------------------------

COL_A_N                 = 0   # número interno
COL_B_DIRECCION         = 1   # dirección (título de la orden)
COL_C_AVISO             = 2   # nº de aviso (puede venir vacío)
COL_D_ARRE              = 3   # nº orden ARRE
COL_E_ARME              = 4   # nº ARME
COL_F_ESTADO            = 5   # Estado SAP — driver del filtro
COL_L_FECHA_LIBERACION  = 11  # Fecha de liberacion de orden — driver del filtro

# Tabla de operaciones (Oper.) — primera y segunda clave + cantidades
COL_X_CANT_1            = 23  # cantidad / duración para la 1ª clave
COL_Y_CLAVE_1           = 24  # 1ª clave modelo
COL_AA_CANT_2           = 26  # cantidad / duración para la 2ª clave
COL_AB_CLAVE_2          = 27  # 2ª clave modelo

# Verificacion de estructura (SOLO cuando una corrida da 0 pendientes). Headers
# en fila 2. Si estas columnas clave (sobre todo Estado y Fecha de liberacion, que
# son el filtro) no estan, el "0 pendientes" no es confiable.
FILA_HEADER = 2
HEADERS_ESPERADOS = {
    COL_B_DIRECCION:        "Direccion",
    COL_C_AVISO:            "Aviso",
    COL_F_ESTADO:           "Estado SAP",
    COL_L_FECHA_LIBERACION: "Fecha de liberacion de orden",
}


def verificar_estructura(sheet) -> list[str]:
    """Devuelve discrepancias de headers ([] = estructura OK). Ver _estructura."""
    import _estructura
    return _estructura.verificar_headers(sheet, HEADERS_ESPERADOS, FILA_HEADER)


# Estados de col F que SE PROCESAN (normalizados). OPER queda fuera (ya cerrado).
ESTADOS_PROCESABLES = {"inic", "prog", ""}

# Estado final que se escribe a col F al terminar la fila.
ESTADO_FINAL_OPER = "OPER"

# Solapa
SHEET_NAME_PLANTACIONES = os.getenv("SHEET_NAME_PLANTACIONES", "PLANTACIONES")

# Fila desde la que arrancan los datos (1-based). Las filas 1, 2 y 3 son
# banner/headers/banner intermedio. Datos = 4 en adelante.
FILA_PRIMER_DATO = 4


# ---------------------------------------------------------------------------
# Tipos de fila
# ---------------------------------------------------------------------------

@dataclass
class FilaPlantacion:
    """Una fila procesable de la solapa PLANTACIONES."""
    row_index: int          # fila real en la hoja (base 1)
    direccion: str          # col B — título de la orden
    aviso: str              # col C — nº de aviso (puede ser "")
    arre: str               # col D — nº de orden (puede ser "")
    arme: str               # col E — nº de ARME (puede ser "")
    estado: str             # col F — INIC / PROG / vacío
    fecha_liberacion: str   # col L — fecha cruda (string como llega del Sheet)
    # Operaciones
    clave_1: str            # col Y
    cant_1: str             # col X
    clave_2: str            # col AB
    cant_2: str             # col AA

    def caso(self) -> str:
        """Devuelve 'A' | 'B' | 'C' | 'INDEFINIDO' según el estado de las cols C/D/E."""
        tiene_aviso = bool(self.aviso.strip())
        tiene_arre = bool(self.arre.strip())
        tiene_arme = bool(self.arme.strip())
        if not tiene_arre and not tiene_aviso:
            return "A"
        if not tiene_arre and tiene_aviso:
            return "B"
        if tiene_arre and not tiene_arme:
            return "C"
        return "INDEFINIDO"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _normalizar(texto: str) -> str:
    """Quita tildes, lower, colapsa espacios — para comparar contra estados."""
    if not texto:
        return ""
    nfkd = unicodedata.normalize("NFKD", texto)
    sin_tildes = "".join(c for c in nfkd if not unicodedata.combining(c))
    return " ".join(sin_tildes.lower().split())


def _parse_fecha(texto: str) -> Optional[date]:
    """
    Intenta parsear la fecha cruda de Sheets en varios formatos comunes.
    Devuelve date o None si no se pudo. El formato más probable en este Sheet
    es DD/MM/YYYY (como se ve en la imagen: '13/1/2026', '12/07/2026', etc.).
    """
    if not texto:
        return None
    txt = texto.strip()
    if not txt:
        return None
    formatos = (
        "%d/%m/%Y", "%d/%m/%y",
        "%d-%m-%Y", "%d-%m-%y",
        "%Y-%m-%d",
        "%d.%m.%Y",
    )
    for fmt in formatos:
        try:
            return datetime.strptime(txt, fmt).date()
        except ValueError:
            continue
    return None


def _get_sheet() -> gspread.Worksheet:
    creds_file = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
    spreadsheet_name = os.getenv("SPREADSHEET_NAME", "seguimiento arbolado 2026")
    client = gspread.service_account(filename=creds_file)
    spreadsheet = client.open(spreadsheet_name)
    return spreadsheet.worksheet(SHEET_NAME_PLANTACIONES)


def get_sheet_instance() -> gspread.Worksheet:
    return _get_sheet()


# ---------------------------------------------------------------------------
# Lectura
# ---------------------------------------------------------------------------

def leer_filas_pendientes(
    dry_run: bool = False,
    referencia: Optional[date] = None,
) -> list[FilaPlantacion]:
    """
    Lee la solapa PLANTACIONES y devuelve filas a procesar según:

        col L (fecha de liberación) == `referencia` (default = hoy)
        AND col F (estado) ∈ {INIC, PROG, vacío}

    El routing entre Caso A/B/C se hace después (ver `FilaPlantacion.caso()`).
    """
    if referencia is None:
        referencia = date.today()

    sheet = _get_sheet()
    all_rows = sheet.get_all_values()

    # Saltar banner+header+banner: datos desde fila FILA_PRIMER_DATO (1-based)
    # all_rows[0] = fila 1 ... all_rows[FILA_PRIMER_DATO - 1] = primera fila de datos.
    data_rows = all_rows[FILA_PRIMER_DATO - 1:]

    resultado: list[FilaPlantacion] = []

    for i, row in enumerate(data_rows):
        row_index = FILA_PRIMER_DATO + i

        def col(idx: int) -> str:
            return row[idx].strip() if idx < len(row) else ""

        fecha_liberacion_raw = col(COL_L_FECHA_LIBERACION)
        estado = col(COL_F_ESTADO)
        estado_norm = _normalizar(estado)

        # Filtro #1: estado procesable
        if estado_norm not in ESTADOS_PROCESABLES:
            continue

        # Filtro #2: fecha de liberación == referencia (hoy)
        fecha_liberacion = _parse_fecha(fecha_liberacion_raw)
        if fecha_liberacion is None:
            # Sin fecha → no se procesa.
            continue
        if fecha_liberacion != referencia:
            continue

        direccion = col(COL_B_DIRECCION)
        if not direccion:
            # Sin dirección no podemos cargar la orden (es el título).
            logger.warning(
                f"Fila {row_index}: estado='{estado}' y fecha matchea, pero "
                f"col B (Direccion) está vacía — se omite"
            )
            continue

        fila = FilaPlantacion(
            row_index=row_index,
            direccion=direccion,
            aviso=col(COL_C_AVISO),
            arre=col(COL_D_ARRE),
            arme=col(COL_E_ARME),
            estado=estado,
            fecha_liberacion=fecha_liberacion_raw,
            clave_1=col(COL_Y_CLAVE_1),
            cant_1=col(COL_X_CANT_1),
            clave_2=col(COL_AB_CLAVE_2),
            cant_2=col(COL_AA_CANT_2),
        )
        resultado.append(fila)

    logger.info(
        f"PLANTACIONES: {len(resultado)} fila(s) pendiente(s) para {referencia.isoformat()}"
    )

    if dry_run:
        for f in resultado:
            logger.info(
                f"  fila {f.row_index} | caso {f.caso()} | direccion='{f.direccion}' | "
                f"aviso='{f.aviso}' | ARRE='{f.arre}' | ARME='{f.arme}' | "
                f"clave1={f.clave_1}({f.cant_1}) | clave2={f.clave_2}({f.cant_2})"
            )
    return resultado


# ---------------------------------------------------------------------------
# Escritura
# ---------------------------------------------------------------------------

def escribir_resultado(
    sheet: Optional[gspread.Worksheet],
    fila: FilaPlantacion,
    numero_orden: Optional[str] = None,
    numero_arme: Optional[str] = None,
    estado_final: str = ESTADO_FINAL_OPER,
    dry_run: bool = False,
) -> None:
    """
    Actualiza la fila con los nuevos valores. Solo escribe las columnas cuyos
    valores se le pasaron (los None se ignoran — útil para Caso C que solo
    necesita escribir col E + col F).

    - numero_orden → col D
    - numero_arme  → col E
    - estado_final → col F (default OPER)
    """
    if dry_run:
        logger.info(
            f"[DRY-RUN] fila {fila.row_index}: "
            f"D={numero_orden} | E={numero_arme} | F={estado_final}"
        )
        return

    if sheet is None:
        sheet = _get_sheet()

    updates = []
    bold_ranges = []
    row = fila.row_index

    if numero_orden is not None:
        updates.append({"range": f"D{row}", "values": [[numero_orden]]})
        bold_ranges.append(f"D{row}")
    if numero_arme is not None:
        updates.append({"range": f"E{row}", "values": [[numero_arme]]})
        bold_ranges.append(f"E{row}")
    if estado_final is not None:
        updates.append({"range": f"F{row}", "values": [[estado_final]]})

    if not updates:
        logger.info(f"fila {fila.row_index}: nada para escribir")
        return

    sheet.batch_update(updates)

    fmt_bold = {"textFormat": {"bold": True}}
    for rng in bold_ranges:
        sheet.format(rng, fmt_bold)

    logger.info(
        f"Drive actualizado (fila {row}): D={numero_orden} E={numero_arme} F={estado_final}"
    )
