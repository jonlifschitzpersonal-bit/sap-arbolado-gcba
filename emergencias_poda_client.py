"""
=============================================================================
FLUJO EMERGENCIAS DE PODA — NO MEZCLAR CON PODA LINEAL NI CON PUNTUALES
=============================================================================

Lee la solapa EMERGENCIAS PODA del Drive y arma una orden por fila. Paso a paso
de Alexis en la videollamada del 15/12/2026 (`docs/transcripcion-videollamada-
guido.md`, "Videollamada 5"; spec en `docs/flujo-emergencias-poda.md`):

  - Una fila = un árbol = una orden. Se carga cuando tiene el MES DE LIQUIDACIÓN
    (col V): "solamente se va a cargar cuando tenga el mes de liquidación". Vale
    cualquier mes, también el anterior ("si estamos en enero y me aparecen de
    diciembre, los cargo": "sí, correcto").
  - Dos operaciones: la clave de `clave modelo` (poda, col W) y la de `Clave
    modelo RP` (retiro, col X). La de poda lleva la ampliación ARB-DG con
    especie / altura / DAP (cols J / K / L).
  - "La orden siempre carga": especie, altura o DAP vacíos no frenan.

Lo que NO se carga y va al informe de Guido (con el dato del caso):
  - fila con aviso (en la col Chapa o Ubicación): Guido (WhatsApp 15/12/2026)
    dijo que van desde el aviso, por IW22; ese camino no está hecho todavía;
  - fila con ARRE y sin ARME (que no dejó este flujo);
  - Estado SAP completo sin nº de orden (cargada a mano sin anotar la ARRE);
  - mes que no se entiende, clave de poda o de retiro vacía / con error;
  - altura o DAP que no son un número (SAP no deja salir de la Ampliación).

Columnas por NOMBRE de header (fila 2). Ojo: `clave modelo` (W) y `Clave Modelo`
(Z, bloque MANTELECTRIC) son el mismo texto normalizado. La de poda se ancla a
su vecina: es la columna inmediatamente a la izquierda de `Clave modelo RP`, y
tiene que decir `clave modelo`; si no, el flujo frena.

Escritura al Drive: ARRE (E), ARME (F) y Estado SAP (G) = REOK, por contenido
(calle + chapa + ubicación + clave de poda + mes), con el nº de fila de atajo.
"""

from __future__ import annotations

import logging
import os
import re
import unicodedata
from dataclasses import dataclass
from typing import Optional

import gspread
from dotenv import load_dotenv
from gspread.utils import rowcol_to_a1

from poda_lineal_client import periodo_de, MESES_ES

load_dotenv()   # SPREADSHEET_NAME y credenciales, igual que drive_client

logger = logging.getLogger(__name__)

SHEET_NAME = "EMERGENCIAS PODA"
FILA_HEADER = 2
FILA_PRIMER_DATO = 3

# Estado final de la col "Estado SAP": el ARME queda aceptado (fila 36, cargada
# a mano por Alexis en la videollamada: 408407324 / 408407325 / REOK).
ESTADO_FINAL = "REOK"

# Columnas que usa el flujo -> header esperado (se compara normalizado).
HEADERS = {
    "calle": "Calle",
    "chapa": "Chapa",
    "ubicacion": "Ubicación",
    "arre": "ARRE",
    "arme": "ARME",
    "estado": "Estado SAP",
    "especie": "Especie",
    "altura": "Altura",
    "dap": "DAP",
    "mes": "Mes de Liquidación",
    "clave_retiro": "Clave modelo RP",
}
# Columnas con header repetido: se ubican por su posición respecto de otra.
# campo -> (header esperado, campo ancla, desplazamiento desde el ancla)
ANCLADAS = {
    "clave_poda": ("clave modelo", "clave_retiro", -1),
}

_PATRON_AVISO = re.compile(r"S\d{6,}/\d{2,}", re.IGNORECASE)
# Lo que deja una fórmula rota o una clave que no es clave.
_CLAVE_INVALIDA = re.compile(r"^(#|-$)")


def _normalizar(texto: str) -> str:
    if not texto:
        return ""
    nfkd = unicodedata.normalize("NFKD", str(texto))
    sin_tildes = "".join(c for c in nfkd if not unicodedata.combining(c))
    return " ".join(sin_tildes.lower().replace("\n", " ").split())


def ident_caso(row_index: int, direccion: str) -> str:
    """'Fila 37 (Julian Alvarez 1205)' — siempre con el dato del caso."""
    direccion = " ".join(direccion.split())
    return f"Fila {row_index} ({direccion})" if direccion else f"Fila {row_index}"


def es_numero(texto: str) -> bool:
    """'16', '16,5', '16.5' sí; 'x', '16 m', '' no."""
    return bool(re.fullmatch(r"\d+([.,]\d+)?", (texto or "").strip()))


# ---------------------------------------------------------------------------
# Columnas por nombre
# ---------------------------------------------------------------------------

class EstructuraCambiada(Exception):
    """Falta un header, está repetido o el anclado no está donde debe."""


def _letra(i: int) -> str:
    return rowcol_to_a1(1, i + 1)[:-1]


def resolver_columnas(header_row: list[str], headers: dict = None,
                      ancladas: dict = None) -> dict[str, int]:
    """{campo: índice 0-based} buscando cada header por nombre en la fila de headers.

    Frena si falta alguno o si aparece más de una vez. Los `ancladas` (headers
    repetidos a propósito en la solapa) se toman a un desplazamiento fijo de su
    ancla y se valida que el header de esa posición sea el esperado.
    """
    headers = HEADERS if headers is None else headers
    ancladas = ANCLADAS if ancladas is None else ancladas
    normal = [_normalizar(h) for h in header_row]
    cols, problemas = {}, []
    for campo, header in headers.items():
        idx = [i for i, h in enumerate(normal) if h == _normalizar(header)]
        if not idx:
            problemas.append(f"no encuentro la columna '{header}' en la fila {FILA_HEADER}")
        elif len(idx) > 1:
            letras = ", ".join(_letra(i) for i in idx)
            problemas.append(f"la columna '{header}' aparece más de una vez ({letras})")
        else:
            cols[campo] = idx[0]
    for campo, (header, ancla, desp) in ancladas.items():
        if ancla not in cols:
            continue                                  # ya reportado arriba
        i = cols[ancla] + desp
        real = normal[i] if 0 <= i < len(normal) else ""
        if real != _normalizar(header):
            problemas.append(f"esperaba '{header}' en la col {_letra(i)} (junto a "
                             f"'{headers[ancla]}') y dice '{header_row[i] if real else '(vacío)'}'")
        else:
            cols[campo] = i
    if problemas:
        raise EstructuraCambiada("; ".join(problemas))
    return cols


# ---------------------------------------------------------------------------
# Modelo
# ---------------------------------------------------------------------------

@dataclass
class FilaEmergencia:
    row_index: int
    calle: str
    chapa: str
    ubicacion: str
    arre: str
    arme: str
    estado: str
    especie: str
    altura: str
    dap: str
    mes: str
    clave_poda: str
    clave_retiro: str

    def direccion(self) -> str:
        """Calle + chapa + ubicación: 'Vuelta de Obligado 1171 LA2', 'Silvio Ruggieri 2944 LA1'."""
        return " ".join(f"{self.calle} {self.chapa} {self.ubicacion}".split())

    def ident(self) -> str:
        return ident_caso(self.row_index, self.direccion())

    def titulo_base(self) -> str:
        """Título de la orden sin el sufijo (la fila 36 de la videollamada: 'Vuelta
        de Obligado 1171 LA2' -> 'Vuelta de Obligado 1171 LA2 - EME PODA')."""
        return self.direccion()

    def periodo(self) -> tuple[str, str, str]:
        """(fecha_ini, fecha_fin, 'MM/AAAA') del mes de liquidación."""
        return periodo_de(self.mes)

    def operaciones(self) -> list[str]:
        """0010 = poda (col W, lleva la ampliación), 0020 = retiro (col X)."""
        return [self.clave_poda, self.clave_retiro]

    def aviso(self) -> str:
        """El aviso, si la fila lo trae en Chapa o Ubicación ('' si no)."""
        for valor in (self.chapa, self.ubicacion, self.calle):
            m = _PATRON_AVISO.search(valor or "")
            if m:
                return m.group(0).upper()
        return ""

    def clave_registro(self) -> str:
        """Identidad estable de la orden para la memoria anti-duplicado."""
        return (f"{_normalizar(self.mes)} :: {_normalizar(self.direccion())} :: "
                f"{self.clave_poda} :: {self.clave_retiro}")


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
    """Problemas de headers ([] = OK): cada columna que usa el flujo, por nombre."""
    sheet = sheet or get_sheet()
    try:
        resolver_columnas(sheet.row_values(FILA_HEADER))
    except EstructuraCambiada as e:
        return [f"solapa {SHEET_NAME}: {e}"]
    return []


def _fila_de(row: list[str], row_index: int, cols: dict[str, int]) -> FilaEmergencia:
    def col(campo: str) -> str:
        i = cols[campo]
        return " ".join(row[i].split()) if i < len(row) else ""
    return FilaEmergencia(
        row_index=row_index,
        calle=col("calle"), chapa=col("chapa"), ubicacion=col("ubicacion"),
        arre=col("arre"), arme=col("arme"), estado=col("estado").upper(),
        especie=col("especie"), altura=col("altura"), dap=col("dap"),
        mes=col("mes"), clave_poda=col("clave_poda").upper(),
        clave_retiro=col("clave_retiro").upper(),
    )


# ---------------------------------------------------------------------------
# Lectura y filtro
# ---------------------------------------------------------------------------

def motivo_no_carga(f: FilaEmergencia) -> Optional[str]:
    """Por qué una fila CON mes de liquidación no se carga (None = se carga).

    Devuelve "" para las que no se cargan y no hay que avisar (ya cargadas).
    """
    if f.arme and f.estado == ESTADO_FINAL:
        return ""                                     # ya cargada y aceptada
    aviso = f.aviso()
    if aviso:
        return (f"{f.ident()}: la fila trae el número de reclamo {aviso}; esas van "
                f"desde el reclamo (IW22, Guido 15/12/2026) y el robot todavía no tiene "
                f"ese camino — no se carga; por ahora, cargarla a mano")
    if f.arre and not f.arme:
        return (f"{f.ident()}: tiene la orden {f.arre} pero no el ARME — el robot "
                f"todavía no completa emergencias a medias; crear el ARME a mano (IW36)")
    if f.arme:
        return (f"{f.ident()}: tiene orden {f.arre or '(sin ARRE)'} / ARME {f.arme} pero "
                f"el Estado SAP dice '{f.estado or '(vacío)'}' — revisar si el ARME quedó "
                f"aceptado y anotar {ESTADO_FINAL}")
    if f.estado:
        return (f"{f.ident()}: el Estado SAP dice {f.estado} pero la col ARRE está "
                f"vacía — parece cargada a mano sin anotar la orden; no se carga. "
                f"Anotar el nº de orden en la col ARRE")
    if not f.calle:
        return f"{f.ident()}: tiene mes de liquidación pero no la calle — no se carga"
    if _normalizar(f.mes) not in MESES_ES[1:]:
        return (f"{f.ident()}: el mes de liquidación dice \"{f.mes}\", que no es un "
                f"mes — no se sabe en qué mes va la orden, no se carga")
    faltan = [n for n, v in (("clave modelo (poda)", f.clave_poda),
                             ("clave modelo RP (retiro)", f.clave_retiro))
              if not v or _CLAVE_INVALIDA.match(v)]
    if faltan:
        return (f"{f.ident()}: falta la {' y la '.join(faltan)} (o tiene un error) — "
                f"no se carga hasta que se complete en el Drive")
    for nombre, valor in (("altura", f.altura), ("DAP", f.dap)):
        if valor and not es_numero(valor):
            return (f"{f.ident()}: la {nombre} dice \"{valor}\", que no es un número — "
                    f"SAP no la acepta; no se carga hasta que se corrija")
    return None


def filtrar(all_rows: list[list[str]]) -> tuple[list[FilaEmergencia], list[str]]:
    """(filas a cargar, avisos para el informe). Sin Drive: se testea con listas.

    Frena con `EstructuraCambiada` si los headers no están.
    """
    if len(all_rows) < FILA_HEADER:
        raise EstructuraCambiada(f"la solapa {SHEET_NAME} no tiene fila de headers")
    cols = resolver_columnas(all_rows[FILA_HEADER - 1])
    a_cargar, avisos = [], []
    for i, r in enumerate(all_rows):
        if i + 1 < FILA_PRIMER_DATO:
            continue
        f = _fila_de(r, i + 1, cols)
        if not f.mes:
            continue                                  # sin mes de liquidación: no es candidata
        motivo = motivo_no_carga(f)
        if motivo is None:
            a_cargar.append(f)
        elif motivo:
            avisos.append(motivo)
    return a_cargar, avisos


def leer_pendientes() -> tuple[list[FilaEmergencia], list[str], list[str]]:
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

def _localizar(all_rows: list[list[str]], cols: dict[str, int], f: FilaEmergencia,
               orden: str) -> Optional[int]:
    """Fila donde escribir: misma dirección + claves + mes, y col ARRE vacía o ya
    con `orden`. Atajo por el row_index leído; si no, una sola candidata o nada."""
    def encaja(r: list[str]) -> bool:
        g = _fila_de(r, 0, cols)
        return (_normalizar(g.direccion()) == _normalizar(f.direccion())
                and g.clave_poda == f.clave_poda
                and g.clave_retiro == f.clave_retiro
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


def escribir(sheet: gspread.Worksheet, f: FilaEmergencia, arre: str,
             arme: Optional[str], estado: Optional[str]) -> bool:
    """Escribe ARRE (+ ARME y Estado SAP si vienen). Relee para verificar.
    Devuelve True si quedó escrito."""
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
    logger.info(f"Drive (fila {row}, {f.direccion()}): ARRE={arre} "
                f"ARME={arme or '-'} Estado={estado or '-'}")

    # Verificar releyendo: el OK del batch_update no es evidencia.
    releido = sheet.get_all_values()
    r = releido[row - 1] if row - 1 < len(releido) else []
    g = _fila_de(r, row, cols)
    if g.arre != arre or (arme and g.arme != arme) or (estado and g.estado != estado):
        logger.error(f"{f.ident()}: al releer el Drive, la orden {arre} no quedó escrita")
        return False
    return True
