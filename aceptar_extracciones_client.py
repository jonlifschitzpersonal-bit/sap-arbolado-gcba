"""
=============================================================================
FLUJO ACEPTACIÓN DE EXTRACCIONES — NO MEZCLAR CON LA CARGA DE EXTRACCIONES
=============================================================================

Lee la solapa EXTRACCIONES del Drive y arma la lista de ARMEs a ACEPTAR. Paso a
paso de Alexis en la videollamada del 15/12/2026 (`docs/transcripcion-
videollamada-guido.md`, "Videollamada 5"; spec en `docs/flujo-aceptar-
extracciones.md`).

Es OTRO flujo que la carga (`main_extracciones.py` + `extracciones_drive.py`):
la carga crea ARRE + ARME y deja `OPER`; éste toma esas filas cuando tienen el
MES DE LIQUIDACIÓN (col AB), carga en el ARME lo que efectivamente se ejecutó
(bloque EJECUCION COMUNA 14, que puede diferir del relevamiento: ZABALA 1900,
4,8 m lineales relevados -> 8,2 ejecutados) y lo acepta. Alexis pidió que vaya
aparte "por las dudas".

Candidata: mes de liquidación válido + Estado SAP `OPER` + ARRE y ARME anotados.
`Cancelado` en el mes de liquidación no es candidata y no se avisa.

La orden tiene que quedar IGUAL a la ejecución (Guido, WhatsApp 15/12/2026):
m² hormigón y m cordón llevan AR-RV36 / AR-CC01 aunque no tengan 'Clave modelo'
al lado; lo que la orden tiene y la ejecución no, se borra; y si la ejecución no
trae vereda, la orden queda sólo con la extracción ("si en la ejecución no tiene
nada, no tendría que ir nada en la orden").

Lo que NO se acepta y va al informe de Guido (con dirección + aviso):
  - sin 'Clave modelo ext' (no hay ejecución cargada);
  - cantidad que no es un número, o 'Clave modelo' que no coincide con su columna;
  - mes de liquidación que no es un mes, o con mes pero la orden sin crear.

Columnas por NOMBRE (fila 2). El bloque de ejecución repite headers del de
relevamiento ('m² Mosaico (AR-RV35)', 'm cordon (AR-CC01)') y trae dos 'Clave
modelo': se ubica anclado a 'Clave modelo ext' (único) y se valida el header de
cada columna del bloque. Si algo no está donde debe, el flujo frena.

Escritura al Drive: Estado SAP = REOK, por contenido (ARME + dirección).
"""

from __future__ import annotations

import logging
import os
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Optional

import gspread
from dotenv import load_dotenv
from gspread.utils import rowcol_to_a1

from poda_lineal_client import periodo_de, MESES_ES
from emergencias_poda_client import EstructuraCambiada, resolver_columnas as _resolver

load_dotenv()

logger = logging.getLogger(__name__)

SHEET_NAME = "EXTRACCIONES"
FILA_HEADER = 2
FILA_PRIMER_DATO = 3

ESTADO_CANDIDATA = "OPER"      # lo que deja la carga de extracciones
ESTADO_FINAL = "REOK"          # "hay que pasarlo a REOK" (Alexis)

HEADERS = {
    "direccion": "Dirección",
    "aviso": "Aviso",
    "arre": "ARRE",
    "arme": "ARME",
    "estado": "Estado SAP",
    "mes": "Mes de Liquidación",
    "clave_ext": "Clave modelo ext",
}
# Bloque EJECUCION COMUNA 14, anclado a 'Clave modelo ext' (AF).
ANCLADAS = {
    "tipo_ejec": ("Tipo de extraccion", "clave_ext", -1),
    "m_lineal": ("m lineal (AR-RV37)", "clave_ext", +1),
    "clave_m_lineal": ("Clave modelo", "clave_ext", +2),
    "m2_mosaico": ("m² mosaico (AR-RV35)", "clave_ext", +3),
    "m2_hormigon": ("m² hormigón (AR-RV36)", "clave_ext", +4),
    "m_cordon": ("m cordon (AR-CC01)", "clave_ext", +5),
    "clave_mosaico": ("Clave modelo", "clave_ext", +6),
}

# Cantidad de ejecución -> (clave SAP, columna 'Clave modelo' que la acompaña o
# None). La clave sale del header (como hace la carga de corte de raíz con las
# mismas columnas); la de la planilla, si está, tiene que coincidir. Hormigón y
# cordón no tienen 'Clave modelo' al lado: Guido confirmó AR-RV36 / AR-CC01
# (WhatsApp 15/12/2026, "como el caso de Zabala que tiene AR-CC01").
CANTIDADES = (
    ("m_lineal", "AR-RV37", "clave_m_lineal"),
    ("m2_mosaico", "AR-RV35", "clave_mosaico"),
    ("m2_hormigon", "AR-RV36", None),
    ("m_cordon", "AR-CC01", None),
)


def _normalizar(texto: str) -> str:
    if not texto:
        return ""
    nfkd = unicodedata.normalize("NFKD", str(texto))
    sin_tildes = "".join(c for c in nfkd if not unicodedata.combining(c))
    return " ".join(sin_tildes.lower().replace("\n", " ").split())


def parsear_cantidad(texto: str) -> Optional[str]:
    """'8,2' / '8.2' / '7' -> '8,2' / '8,2' / '7' (coma: el separador de SAP).
    Vacío -> None. Lo que no es número levanta ValueError."""
    s = (texto or "").strip()
    if not s:
        return None
    if not re.fullmatch(r"\d+([.,]\d+)?", s):
        raise ValueError(s)
    return s.replace(".", ",")


def cantidad_float(texto: str) -> float:
    return float(texto.replace(",", "."))


def resolver_columnas(header_row: list[str]) -> dict[str, int]:
    return _resolver(header_row, HEADERS, ANCLADAS)


# ---------------------------------------------------------------------------
# Modelo
# ---------------------------------------------------------------------------

@dataclass
class FilaAceptarExtraccion:
    row_index: int
    direccion: str
    aviso: str
    arre: str
    arme: str
    estado: str
    mes: str
    clave_ext: str
    tipo_ejec: str
    # (clave, cantidad con coma) de la ejecución, en el orden de las columnas
    operaciones: list[tuple[str, str]] = field(default_factory=list)

    def ident(self) -> str:
        partes = [p for p in (self.direccion, self.aviso) if p]
        return f"Fila {self.row_index} ({' / '.join(partes)})" if partes else f"Fila {self.row_index}"

    def periodo(self) -> tuple[str, str, str]:
        return periodo_de(self.mes)


# ---------------------------------------------------------------------------
# Sheet
# ---------------------------------------------------------------------------

def get_sheet() -> gspread.Worksheet:
    creds_file = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
    spreadsheet_name = os.getenv("SPREADSHEET_NAME", "seguimiento arbolado 2026")
    client = gspread.service_account(filename=creds_file)
    return client.open(spreadsheet_name).worksheet(SHEET_NAME)


get_sheet_instance = get_sheet


def verificar_estructura(sheet=None) -> list[str]:
    sheet = sheet or get_sheet()
    try:
        resolver_columnas(sheet.row_values(FILA_HEADER))
    except EstructuraCambiada as e:
        return [f"solapa {SHEET_NAME}: {e}"]
    return []


def _celda(row: list[str], cols: dict[str, int], campo: str) -> str:
    i = cols[campo]
    return " ".join(row[i].split()) if i < len(row) else ""


def analizar_fila(row: list[str], row_index: int,
                  cols: dict[str, int]) -> tuple[Optional[FilaAceptarExtraccion], str]:
    """(fila a aceptar, "") · (None, motivo para el informe) · (None, "") si no es
    candidata y no hay nada que avisar."""
    c = lambda campo: _celda(row, cols, campo)
    mes = c("mes")
    if not mes:
        return None, ""
    f = FilaAceptarExtraccion(
        row_index=row_index, direccion=c("direccion"), aviso=c("aviso"),
        arre=c("arre"), arme=c("arme"), estado=c("estado").upper(), mes=mes,
        clave_ext=c("clave_ext").upper(), tipo_ejec=c("tipo_ejec"))
    nmes = _normalizar(mes)
    if nmes.startswith("cancel") or f.estado in ("CANC", "ANUL", ESTADO_FINAL):
        return None, ""                               # cancelada o ya aceptada
    if nmes not in MESES_ES[1:]:
        return None, (f"{f.ident()}: el mes de liquidación dice \"{mes}\", que no es un "
                      f"mes — no se acepta la orden hasta que se corrija")
    if not f.estado.startswith(ESTADO_CANDIDATA) or not f.arre or not f.arme:
        return None, (f"{f.ident()}: tiene mes de liquidación ({mes}) pero la orden no está "
                      f"cargada (Estado SAP '{f.estado or 'vacío'}', ARRE "
                      f"'{f.arre or '-'}', ARME '{f.arme or '-'}') — no se puede aceptar")
    if not f.clave_ext or f.clave_ext.startswith("#"):
        return None, (f"{f.ident()}: tiene mes de liquidación pero no la 'Clave modelo ext' "
                      f"de la ejecución — no se acepta hasta que se complete la ejecución")

    for campo, clave, campo_clave in CANTIDADES:
        try:
            cant = parsear_cantidad(c(campo))
        except ValueError:
            return None, (f"{f.ident()}: la cantidad de {clave} de la ejecución dice "
                          f"\"{c(campo)}\", que no es un número — no se acepta")
        en_planilla = c(campo_clave).upper() if campo_clave else ""
        if cant is None:
            continue
        if en_planilla and en_planilla != clave:
            return None, (f"{f.ident()}: la ejecución trae {c(campo)} con 'Clave modelo' "
                          f"{en_planilla}, y esa columna es de {clave} — no se acepta "
                          f"hasta que se aclare")
        f.operaciones.append((clave, cant))
    # Sin ninguna cantidad de vereda la fila se acepta igual: la orden queda sólo
    # con la extracción (Guido, 15/12/2026). Lo que la orden traiga del
    # relevamiento lo borra `sap_aceptar_extracciones.plan_cambios`.
    return f, ""


def filtrar(all_rows: list[list[str]]) -> tuple[list[FilaAceptarExtraccion], list[str]]:
    """(filas a aceptar, avisos para el informe). Sin Drive: se testea con listas."""
    if len(all_rows) < FILA_HEADER:
        raise EstructuraCambiada(f"la solapa {SHEET_NAME} no tiene fila de headers")
    cols = resolver_columnas(all_rows[FILA_HEADER - 1])
    filas, avisos = [], []
    for i, r in enumerate(all_rows):
        if i + 1 < FILA_PRIMER_DATO:
            continue
        f, motivo = analizar_fila(r, i + 1, cols)
        if f:
            filas.append(f)
        elif motivo:
            avisos.append(motivo)
    return filas, avisos


def leer_pendientes() -> tuple[list[FilaAceptarExtraccion], list[str], list[str]]:
    all_rows = get_sheet().get_all_values()
    try:
        filas, avisos = filtrar(all_rows)
    except EstructuraCambiada as e:
        return [], [], [f"solapa {SHEET_NAME}: {e}"]
    return filas, avisos, []


# ---------------------------------------------------------------------------
# Escritura (por contenido)
# ---------------------------------------------------------------------------

def escribir_aceptada(sheet: gspread.Worksheet, f: FilaAceptarExtraccion) -> bool:
    """Estado SAP = REOK en la fila de ese ARME + dirección. Relee para verificar."""
    all_rows = sheet.get_all_values()
    cols = resolver_columnas(all_rows[FILA_HEADER - 1])

    def encaja(r: list[str]) -> bool:
        return (_celda(r, cols, "arme") == f.arme
                and _normalizar(_celda(r, cols, "direccion")) == _normalizar(f.direccion))

    row = f.row_index if (f.row_index - 1 < len(all_rows)
                          and encaja(all_rows[f.row_index - 1])) else None
    if row is None:
        cand = [i + 1 for i, r in enumerate(all_rows) if i + 1 >= FILA_PRIMER_DATO and encaja(r)]
        if len(cand) != 1:
            logger.error(f"{f.ident()}: no se pudo ubicar la fila del ARME {f.arme} "
                         f"({len(cand)} candidatas) — NO se escribe")
            return False
        row = cand[0]
        logger.warning(f"{f.ident()}: la fila se movió -> reubicada en la {row}")
    sheet.update_acell(rowcol_to_a1(row, cols["estado"] + 1), ESTADO_FINAL)
    releido = sheet.get_all_values()
    if _celda(releido[row - 1], cols, "estado").upper() != ESTADO_FINAL:
        logger.error(f"{f.ident()}: al releer el Drive, el Estado SAP no quedó en {ESTADO_FINAL}")
        return False
    logger.info(f"Drive (fila {row}, {f.direccion}): Estado SAP = {ESTADO_FINAL}")
    return True
