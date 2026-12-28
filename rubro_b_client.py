"""
=============================================================================
FLUJO RUBRO B ARBOLADO — NO MEZCLAR CON EMERGENCIAS NI CON "RUBRO B: ESPACIOS VERDES"
=============================================================================

Lee la solapa RUBRO B del Drive (retiro de cepas y otros trabajos de Rubro B de
arbolado) y arma una orden por fila. Paso a paso de Alexis en la videollamada
del 16/12/2026 (`docs/transcripcion-videollamada-guido.md`, "Videollamada 6";
spec en `docs/flujo-rubro-b.md`): "Rubro B es igual a emergencia de poda; lo
único diferente es que acá sí tenés número de aviso".

Nombre de cara al cliente: "Rubro B arbolado" (Jonathan, 16/12/2026). NO es el
proyecto `..\\espacios verdes\\` ("Rubro B: Espacios Verdes").

  - Una fila = una orden con UNA operación: la clave de `CLAVE MODELO` (N) con
    la cantidad de `CANT` (M) en Dur. ("siempre va a quedar una clave sola nada
    más, que es la de la columna N"). La `m lineal` (P) no se usa.
  - Se carga cuando tiene el mes en `liquidacion` (S), como emergencias: de
    cualquier mes (pregunta abierta a Guido).
  - Con aviso (B): la orden sale del aviso, por IW22.

Lo que NO se carga y va al informe de Guido (con aviso + dirección):
  - fila SIN aviso: Alexis dijo que va por IW31 "con los mismos pasos", pero
    falta saber qué título lleva y la col A (dirección) no tiene header —
    preguntado a Guido el 16/12/2026; hasta que conteste, no se carga;
  - dos filas candidatas con el MISMO aviso: en la solapa hay avisos con varias
    filas y una sola orden (OLLEROS 2270, filas 44–47); si van como varias
    posiciones de una orden no se mostró — no se adivina;
  - fila con ARRE y sin ARME (que no dejó este flujo), ARME sin REOK, Estado SAP
    lleno sin ARRE;
  - mes que no es mes; clave vacía / `#N/A` / `-`; CANT que no es número.

Columnas por NOMBRE de header (fila 1). La col A (dirección) NO tiene header:
se ancla a `Aviso` (la inmediatamente a su izquierda) y se valida que su
header esté vacío o diga `Dirección`; sólo identifica el caso en logs e informes.

Escritura al Drive: ARRE (D), ARME (E) y Estado SAP (F) = REOK, por contenido
(aviso + dirección + clave + mes), con el nº de fila de atajo.
"""

from __future__ import annotations

import logging
import os
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from typing import Optional

import gspread
from dotenv import load_dotenv
from gspread.utils import rowcol_to_a1

from poda_lineal_client import periodo_de, MESES_ES
from emergencias_poda_client import EstructuraCambiada, resolver_columnas as _resolver

load_dotenv()

logger = logging.getLogger(__name__)

SHEET_NAME = "RUBRO B"
FILA_HEADER = 1
FILA_PRIMER_DATO = 2

# Fila 96 de la videollamada: 408407815 / 408407816 / REOK.
ESTADO_FINAL = "REOK"

HEADERS = {
    "aviso": "Aviso",
    "arre": "ARRE",
    "arme": "ARME",
    "estado": "Estado SAP",
    "especie": "Especie",
    "dap": "DAP",
    "altura": "ALTURA",
    "intervencion": "INTERVENCION",
    "cant": "CANT",
    "clave": "CLAVE MODELO",
    "mes": "liquidacion",
}
# La col A no tiene título: es la inmediatamente a la izquierda de 'Aviso', y su
# header tiene que estar vacío o decir 'Dirección' (se lo pedimos a Guido: que
# ponerlo no frene el flujo).
HEADERS_DIRECCION_OK = ("", "direccion")

_PATRON_AVISO = re.compile(r"^S\d{6,}/\d{2,}$", re.IGNORECASE)
_CLAVE_INVALIDA = re.compile(r"^(#|-$)")


def _normalizar(texto: str) -> str:
    if not texto:
        return ""
    nfkd = unicodedata.normalize("NFKD", str(texto))
    sin_tildes = "".join(c for c in nfkd if not unicodedata.combining(c))
    return " ".join(sin_tildes.lower().replace("\n", " ").split())


def es_numero(texto: str) -> bool:
    return bool(re.fullmatch(r"\d+([.,]\d+)?", (texto or "").strip()))


def resolver_columnas(header_row: list[str]) -> dict[str, int]:
    # `_resolver` informa el problema "en la fila 2" (es de emergencias); acá los
    # headers están en la 1: se corrige el texto para que el aviso no mienta.
    try:
        cols = _resolver(header_row, HEADERS, {})
    except EstructuraCambiada as e:
        raise EstructuraCambiada(str(e).replace("en la fila 2", f"en la fila {FILA_HEADER}")) from None
    i = cols["aviso"] - 1
    real = header_row[i] if 0 <= i < len(header_row) else None
    if real is None or _normalizar(real) not in HEADERS_DIRECCION_OK:
        raise EstructuraCambiada(
            f"esperaba la dirección (sin título o 'Dirección') a la izquierda de 'Aviso' "
            f"y {'no hay columna' if real is None else f'dice {real!r}'}")
    cols["direccion"] = i
    return cols


# ---------------------------------------------------------------------------
# Modelo
# ---------------------------------------------------------------------------

@dataclass
class FilaRubroB:
    row_index: int
    direccion: str
    aviso: str
    arre: str
    arme: str
    estado: str
    especie: str
    dap: str
    altura: str
    intervencion: str
    cant: str
    clave: str
    mes: str

    def ident(self) -> str:
        """'Fila 97 (ELIZALDE, RUFINO DE 2820 / S01338278/26)': siempre con el dato del caso."""
        partes = [p for p in (self.direccion, self.aviso) if p]
        return f"Fila {self.row_index} ({' / '.join(partes)})" if partes else f"Fila {self.row_index}"

    def periodo(self) -> tuple[str, str, str]:
        return periodo_de(self.mes)

    def duracion(self) -> str:
        """CANT con coma decimal (SAP rechaza el punto)."""
        return self.cant.strip().replace(".", ",")

    def operaciones(self) -> list[str]:
        return [self.clave]

    def clave_registro(self) -> str:
        """Identidad estable de la orden para la memoria anti-duplicado."""
        return f"{_normalizar(self.mes)} :: {self.aviso} :: {self.clave}"


# ---------------------------------------------------------------------------
# Sheet
# ---------------------------------------------------------------------------

def get_sheet() -> gspread.Worksheet:
    creds_file = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
    spreadsheet_name = os.getenv("SPREADSHEET_NAME", "seguimiento arbolado 2026")
    client = gspread.service_account(filename=creds_file)
    return client.open(spreadsheet_name).worksheet(SHEET_NAME)


get_sheet_instance = get_sheet     # nombre que usa ..\_alertas\verificar_sheet.py


def verificar_estructura(sheet=None) -> list[str]:
    sheet = sheet or get_sheet()
    try:
        resolver_columnas(sheet.row_values(FILA_HEADER))
    except EstructuraCambiada as e:
        return [f"solapa {SHEET_NAME}: {e}"]
    return []


def _fila_de(row: list[str], row_index: int, cols: dict[str, int]) -> FilaRubroB:
    def col(campo: str) -> str:
        i = cols[campo]
        return " ".join(row[i].split()) if i < len(row) else ""
    return FilaRubroB(
        row_index=row_index, direccion=col("direccion"), aviso=col("aviso").upper(),
        arre=col("arre"), arme=col("arme"), estado=col("estado").upper(),
        especie=col("especie"), dap=col("dap"), altura=col("altura"),
        intervencion=col("intervencion"), cant=col("cant"), clave=col("clave").upper(),
        mes=col("mes"),
    )


# ---------------------------------------------------------------------------
# Filtro
# ---------------------------------------------------------------------------

def motivo_no_carga(f: FilaRubroB) -> Optional[str]:
    """Por qué una fila CON mes de liquidación no se carga (None = se carga).
    "" = no se carga y no hay que avisar (ya cargada o cancelada)."""
    if f.arme and f.estado == ESTADO_FINAL:
        return ""
    if f.estado in ("CANC", "ANUL"):
        return ""
    if f.arre and not f.arme:
        return (f"{f.ident()}: tiene la orden {f.arre} pero no el ARME — crear el ARME a "
                f"mano (IW36) y anotarlo, o avisar para completarlo")
    if f.arme:
        return (f"{f.ident()}: tiene orden {f.arre or '(sin ARRE)'} / ARME {f.arme} pero "
                f"el Estado SAP dice '{f.estado or '(vacío)'}' — revisar si el ARME quedó "
                f"aceptado y anotar {ESTADO_FINAL}")
    if f.estado:
        return (f"{f.ident()}: el Estado SAP dice {f.estado} pero la col ARRE está vacía — "
                f"parece cargada a mano sin anotar la orden; no se carga. Anotar el nº de "
                f"orden en la col ARRE")
    if not f.aviso:
        # Lo que además le falta va en el mismo renglón: si no, lo corrigen y
        # vuelve al informe por el dato siguiente (28/12/2026, fila 39 y Roldán).
        faltan = [n for n, falta in (
            ("la CLAVE MODELO", not f.clave or _CLAVE_INVALIDA.match(f.clave)),
            ("la cantidad (CANT)", not es_numero(f.cant))) if falta]
        if faltan:
            return (f"{f.ident()}: no tiene número de reclamo y además falta "
                    f"{' y '.join(faltan)}. Sin reclamo la orden va por IW31 — no se carga "
                    f"hasta que se complete en el Drive")
        return (f"{f.ident()}: no tiene número de reclamo. Sin reclamo la orden va por IW31 "
                f"y falta definir con qué título (la col A no tiene encabezado) — no se "
                f"carga hasta que se defina; por ahora, cargarla a mano")
    if not _PATRON_AVISO.match(f.aviso):
        return (f"{f.ident()}: el número de reclamo dice \"{f.aviso}\", que no tiene la "
                f"forma S00000000/26 — no se carga hasta que se corrija")
    if _normalizar(f.mes) not in MESES_ES[1:]:
        return (f"{f.ident()}: la liquidación dice \"{f.mes}\", que no es un mes — no se "
                f"sabe en qué mes va la orden, no se carga")
    if not f.clave or _CLAVE_INVALIDA.match(f.clave):
        return (f"{f.ident()}: falta la CLAVE MODELO (o tiene un error) — no se carga hasta "
                f"que se complete en el Drive")
    if not es_numero(f.cant):
        return (f"{f.ident()}: CANT dice \"{f.cant}\", que no es un número — va en la "
                f"duración de la orden; no se carga hasta que se complete")
    return None


def filtrar(all_rows: list[list[str]]) -> tuple[list[FilaRubroB], list[str]]:
    """(filas a cargar, avisos para el informe). Sin Drive: se testea con listas."""
    if len(all_rows) < FILA_HEADER:
        raise EstructuraCambiada(f"la solapa {SHEET_NAME} no tiene fila de headers")
    cols = resolver_columnas(all_rows[FILA_HEADER - 1])
    a_cargar, avisos = [], []
    for i, r in enumerate(all_rows):
        if i + 1 < FILA_PRIMER_DATO:
            continue
        f = _fila_de(r, i + 1, cols)
        if not f.mes:
            continue
        motivo = motivo_no_carga(f)
        if motivo is None:
            a_cargar.append(f)
        elif motivo:
            avisos.append(motivo)
    # Dos candidatas con el mismo aviso: ¿una orden con dos posiciones o dos
    # órdenes? No se mostró; en la solapa hay avisos con varias filas y una sola
    # orden (OLLEROS 2270). No se adivina: ninguna de las dos se carga.
    repetidos = {a for a, n in Counter(f.aviso for f in a_cargar).items() if n > 1}
    for f in [f for f in a_cargar if f.aviso in repetidos]:
        otras = [g.row_index for g in a_cargar if g.aviso == f.aviso and g is not f]
        avisos.append(f"{f.ident()}: el reclamo {f.aviso} está también en la fila "
                      f"{', '.join(map(str, otras))}, y no se sabe si van en una sola orden "
                      f"con varias posiciones o en órdenes separadas — no se carga hasta que "
                      f"se defina")
    return [f for f in a_cargar if f.aviso not in repetidos], avisos


def leer_pendientes() -> tuple[list[FilaRubroB], list[str], list[str]]:
    """(filas, avisos, problemas_de_estructura). Con problemas, filas vacía."""
    all_rows = get_sheet().get_all_values()
    try:
        filas, avisos = filtrar(all_rows)
    except EstructuraCambiada as e:
        return [], [], [f"solapa {SHEET_NAME}: {e}"]
    return filas, avisos, []


# ---------------------------------------------------------------------------
# Escritura (por contenido)
# ---------------------------------------------------------------------------

def _localizar(all_rows: list[list[str]], cols: dict[str, int], f: FilaRubroB,
               orden: str) -> Optional[int]:
    """Fila donde escribir: mismo aviso + dirección + clave + mes, y col ARRE vacía
    o ya con `orden`. Atajo por el row_index leído; si no, una sola candidata."""
    def encaja(r: list[str]) -> bool:
        g = _fila_de(r, 0, cols)
        return (g.aviso == f.aviso
                and _normalizar(g.direccion) == _normalizar(f.direccion)
                and g.clave == f.clave
                and _normalizar(g.mes) == _normalizar(f.mes)
                and g.arre in ("", orden))

    idx0 = f.row_index - 1
    if 0 <= idx0 < len(all_rows) and encaja(all_rows[idx0]):
        return f.row_index
    candidatas = [i + 1 for i, r in enumerate(all_rows)
                  if i + 1 >= FILA_PRIMER_DATO and encaja(r)]
    if len(candidatas) == 1:
        logger.warning(f"{f.ident()}: la fila se movió -> reubicada en la {candidatas[0]}")
        return candidatas[0]
    logger.error(f"{f.ident()}: no se pudo ubicar la fila con seguridad "
                 f"({len(candidatas)} candidatas) — NO se escribe")
    return None


def escribir(sheet: gspread.Worksheet, f: FilaRubroB, arre: str,
             arme: Optional[str], estado: Optional[str]) -> bool:
    """Escribe ARRE (+ ARME y Estado SAP si vienen). Relee para verificar."""
    all_rows = sheet.get_all_values()
    cols = resolver_columnas(all_rows[FILA_HEADER - 1])
    row = _localizar(all_rows, cols, f, arre)
    if row is None:
        return False
    valores = {"arre": arre}
    if arme:
        valores["arme"] = arme
    if estado:
        valores["estado"] = estado
    sheet.batch_update([{"range": rowcol_to_a1(row, cols[c] + 1), "values": [[v]]}
                        for c, v in valores.items()])
    logger.info(f"Drive (fila {row}, {f.aviso} {f.direccion}): ARRE={arre} "
                f"ARME={arme or '-'} Estado={estado or '-'}")
    releido = sheet.get_all_values()
    r = releido[row - 1] if row - 1 < len(releido) else []
    g = _fila_de(r, row, cols)
    if g.arre != arre or (arme and g.arme != arme) or (estado and g.estado != estado):
        logger.error(f"{f.ident()}: al releer el Drive, la orden {arre} no quedó escrita")
        return False
    return True
