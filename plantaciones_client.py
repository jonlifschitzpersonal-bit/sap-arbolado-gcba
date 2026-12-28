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
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional

import gspread
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Resolución de columnas POR HEADER, no por posición fija.
# ---------------------------------------------------------------------------
#
# ⚠️ Igual que en el proyecto vecino de "espacios verdes" (ver
# `drive_helpers.resolver_columnas`), las columnas de esta solapa se resuelven
# buscando cada header por su NOMBRE, no por un índice hardcodeado. Motivo: el
# 17/07/2026 la corrida de plantaciones falló 24/24 porque le habían insertado
# columnas nuevas ('MO PLANTACION', 'Apertura', 'Otros', ...) y todo el bloque
# de operaciones se corrió +1 posición. El código leía 'Apertura'="SI" como
# cantidad y '0,6' como clave → SAP rechazaba el formato ("Entrada sólo en la
# forma _.__~,_") y quedaba trabado.
#
# Si falta algún header reventamos con ColumnasError (nunca cargamos leyendo la
# columna equivocada, que es el peligro silencioso).
#
# Detalle: el header "Clave Modelo" aparece VARIAS veces en la solapa (col V de
# otro bloque, y las de Oper). Por eso la clave de cada operación NO se resuelve
# por nombre (sería ambiguo) sino por ADYACENCIA: es la columna inmediatamente a
# la derecha de la cantidad ('Cant' para la 1ª, 'Cantidad' para la 2ª), que es
# como está construido el Sheet.

FILA_HEADER = 2  # los headers de esta solapa viven en la fila 2 (1-based)


class ColumnasError(Exception):
    """La solapa PLANTACIONES no tiene las columnas esperadas (cambió la estructura)."""


@dataclass
class ColsPlant:
    """Índices 0-based de cada campo lógico, resueltos por header."""
    direccion: int
    aviso: int
    arre: int
    arme: int
    estado: int
    fecha_liberacion: int
    cant_1: int
    clave_1: int
    cant_2: int
    clave_2: int


def _norm_header(s) -> str:
    """Normaliza un header: sin tildes/grados, MAYÚS, colapsa espacios y '\\n'."""
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace("°", "").replace("º", "")
    return " ".join(s.upper().split())


def _col_letra(idx0: int) -> str:
    """0 -> 'A', 3 -> 'D', 24 -> 'Y'."""
    s, n = "", idx0 + 1
    while n > 0:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


# Headers que se resuelven por match directo de nombre (normalizado) -> campo.
_HEADERS_DIRECTOS = {
    "DIRECCION":                    "direccion",
    "AVISO":                        "aviso",
    "ARRE":                         "arre",
    "ARME":                         "arme",
    "ESTADO SAP":                   "estado",   # header real trae '\n': 'Estado \nSAP'
    "FECHA DE LIBERACION DE ORDEN": "fecha_liberacion",
}

# Pares de Oper: header de la cantidad -> (campo_cant, campo_clave). La clave es
# la columna INMEDIATA A LA DERECHA de la cantidad (debe ser 'Clave Modelo').
_HEADERS_OPER = {
    "CANT":     ("cant_1", "clave_1"),   # 1ª operación (col Cant + Clave Modelo)
    "CANTIDAD": ("cant_2", "clave_2"),   # 2ª operación (col Cantidad + Clave Modelo)
}


def resolver_columnas(header: list[str]) -> ColsPlant:
    """
    Mapea los headers de la fila `FILA_HEADER` a los índices lógicos (0-based).
    Revienta con ColumnasError si falta alguno o si la clave no está a la derecha
    de la cantidad como se espera.
    """
    norm_a_idx: dict[str, int] = {}
    for i, h in enumerate(header):  # 0-based
        norm_a_idx.setdefault(_norm_header(h), i)  # primera ocurrencia gana

    idx: dict[str, int] = {}
    faltan: list[str] = []

    for hnorm, campo in _HEADERS_DIRECTOS.items():
        col = norm_a_idx.get(hnorm)
        if col is None:
            faltan.append(f"{campo} (header esperado: '{hnorm}')")
        else:
            idx[campo] = col

    for hnorm, (campo_cant, campo_clave) in _HEADERS_OPER.items():
        col = norm_a_idx.get(hnorm)
        if col is None:
            faltan.append(f"{campo_cant} (header esperado: '{hnorm}')")
            continue
        idx[campo_cant] = col
        clave_col = col + 1  # la clave es la columna de al lado (a la derecha)
        real = header[clave_col] if clave_col < len(header) else ""
        if _norm_header(real) != "CLAVE MODELO":
            faltan.append(
                f"{campo_clave} (esperaba 'Clave Modelo' en col "
                f"{_col_letra(clave_col)}, a la derecha de '{hnorm}'; "
                f"encontré '{real or '(vacío)'}')"
            )
        else:
            idx[campo_clave] = clave_col

    if faltan:
        raise ColumnasError(
            "No pude resolver estas columnas en la solapa PLANTACIONES "
            "(¿cambió la estructura del Sheet?): " + "; ".join(faltan)
        )
    return ColsPlant(**idx)


def verificar_estructura(sheet) -> list[str]:
    """Devuelve discrepancias de headers ([] = estructura OK). Ver _estructura."""
    header = sheet.row_values(FILA_HEADER)
    try:
        resolver_columnas(header)
        return []
    except ColumnasError as e:
        return [str(e)]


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
    # Operaciones (resueltas por header)
    clave_1: str            # 1ª clave modelo (a la derecha de 'Cant')
    cant_1: str             # 1ª cantidad ('Cant')
    clave_2: str            # 2ª clave modelo (a la derecha de 'Cantidad')
    cant_2: str             # 2ª cantidad ('Cantidad')
    # Columnas de ESCRITURA resueltas por header (letras, ej. 'D'/'E'/'F').
    # Se completan al leer para no depender de posiciones fijas al escribir.
    col_arre_letra: str = "D"
    col_arme_letra: str = "E"
    col_estado_letra: str = "F"
    # La col C puede traer 2 o 3 avisos (Guido 21/08/2026): el primero es el
    # principal —el que entra a IW22— y el resto se VINCULAN pegándolos en la
    # pestaña Objetos de la orden ya creada. Antes la celda entera se mandaba
    # como QMNUM y SAP la rechazaba (fila 502/481, en skip desde el 17/07/2026).
    avisos_secundarios: list = field(default_factory=list)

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

_PATRON_AVISO = re.compile(r"S\d{6,}/\d{2,}", re.IGNORECASE)


def _parsear_avisos(texto: str) -> list:
    """
    TODOS los avisos de una celda, en el orden en que aparecen.

    Una celda puede traer dos (a veces tres) avisos separados por espacio o por
    salto de línea. El primero es el principal; el resto se vinculan en la
    pestaña Objetos de la orden (Guido 21/08/2026).
    """
    if not texto:
        return []
    matches = _PATRON_AVISO.findall(texto)
    if matches:
        vistos, unicos = set(), []
        for m in matches:
            m = m.upper()
            if m not in vistos:
                vistos.add(m)
                unicos.append(m)
        return unicos
    crudo = texto.strip()
    return [crudo] if crudo else []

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

def msg_fecha_liberacion_vencida(row_index: int, direccion: str, aviso: str,
                                 fecha_raw: str, estado: str, arre: str = "",
                                 arme: str = "") -> str:
    """Renglón del PDF de Guido para una fila con fecha de liberación pasada que
    nunca se cargó. Identifica con dirección + reclamo (no sólo el nº de fila)."""
    partes = [p for p in (" ".join(direccion.split()), " ".join(aviso.split())) if p]
    ident = f"Fila {row_index} ({' / '.join(partes)})" if partes else f"Fila {row_index}"
    if arre and not arme:
        # Ya tiene orden: decir "nunca llegó a OPER" hacía pensar que faltaba crearla
        # (Dorrego 4019, Rep. Dominicana 3340 y Olleros 1806; 28/12/2026).
        return (f"{ident}: ya tiene la orden {arre} pero le falta el ARME, y la fecha de "
                f"liberación de orden ({fecha_raw}) ya pasó — la IA sólo carga las filas con la "
                f"fecha del día. Si hay que completarla, poner la fecha de hoy en la columna "
                f"'Fecha de liberacion de orden'; si ya no va, corregir el Estado SAP")
    return (f"{ident}: la fecha de liberación de orden es {fecha_raw} y la fila nunca llegó "
            f"a OPER (Estado SAP '{estado or 'vacío'}') — la IA sólo carga las filas con la "
            f"fecha del día. Si todavía hay que liberarla, poner la fecha de hoy en la "
            f"columna 'Fecha de liberacion de orden'; si ya no va, corregir el Estado SAP")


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

    # Resolver columnas POR HEADER (fila FILA_HEADER). Si la estructura cambió,
    # ColumnasError sube y aborta la lectura — nunca leemos la columna equivocada.
    header = all_rows[FILA_HEADER - 1] if len(all_rows) >= FILA_HEADER else []
    cols = resolver_columnas(header)
    logger.info(
        f"PLANTACIONES columnas resueltas por header: "
        f"direccion={_col_letra(cols.direccion)} aviso={_col_letra(cols.aviso)} "
        f"ARRE={_col_letra(cols.arre)} ARME={_col_letra(cols.arme)} "
        f"estado={_col_letra(cols.estado)} fecha_lib={_col_letra(cols.fecha_liberacion)} "
        f"| Oper: cant1={_col_letra(cols.cant_1)}/clave1={_col_letra(cols.clave_1)} "
        f"cant2={_col_letra(cols.cant_2)}/clave2={_col_letra(cols.clave_2)}"
    )
    col_arre_letra = _col_letra(cols.arre)
    col_arme_letra = _col_letra(cols.arme)
    col_estado_letra = _col_letra(cols.estado)

    # Saltar banner+header+banner: datos desde fila FILA_PRIMER_DATO (1-based)
    # all_rows[0] = fila 1 ... all_rows[FILA_PRIMER_DATO - 1] = primera fila de datos.
    data_rows = all_rows[FILA_PRIMER_DATO - 1:]

    resultado: list[FilaPlantacion] = []

    for i, row in enumerate(data_rows):
        row_index = FILA_PRIMER_DATO + i

        def col(idx: int) -> str:
            return row[idx].strip() if idx < len(row) else ""

        fecha_liberacion_raw = col(cols.fecha_liberacion)
        estado = col(cols.estado)
        estado_norm = _normalizar(estado)

        # Filtro #1: estado procesable
        if estado_norm not in ESTADOS_PROCESABLES:
            continue

        # Filtro #2: fecha de liberación == referencia (hoy)
        fecha_liberacion = _parse_fecha(fecha_liberacion_raw)
        if fecha_liberacion is None:
            # Sin fecha → no se procesa.
            continue
        if fecha_liberacion < referencia and (col(cols.direccion) or col(cols.aviso)):
            # Fecha PASADA y la orden sigue sin cargar: el filtro pide la fecha
            # exacta del día, así que si ese día no hubo corrida (PC apagada,
            # feriado) o la fecha se cargó después de las 12:45, la fila quedaba
            # afuera PARA SIEMPRE y sin avisar (Acuña de Figueroa 11-08-2026,
            # BONPLAND 2376 24-09-2026; visto el 16/12/2026). No se carga sola
            # —la fecha la decide el área—: va al PDF de Guido para que la ponga
            # al día o la cierre. Jonathan, 16/12/2026.
            logger.warning(msg_fecha_liberacion_vencida(
                row_index, col(cols.direccion), col(cols.aviso), fecha_liberacion_raw, estado,
                col(cols.arre), col(cols.arme)))
            continue
        if fecha_liberacion != referencia:
            continue

        direccion = col(cols.direccion)
        if not direccion:
            # Sin dirección no podemos cargar la orden (es el título).
            logger.warning(
                f"Fila {row_index}: estado='{estado}' y fecha matchea, pero "
                f"col Direccion está vacía — se omite"
            )
            continue

        avisos_celda = _parsear_avisos(col(cols.aviso))
        secundarios = avisos_celda[1:]
        if secundarios:
            logger.info(
                f"Fila {row_index} ({direccion or 'sin direccion'}): la col C trae "
                f"{len(avisos_celda)} avisos ({col(cols.aviso)!r}) — principal "
                f"{avisos_celda[0]}, a vincular en Objetos: {', '.join(secundarios)}"
            )

        fila = FilaPlantacion(
            row_index=row_index,
            direccion=direccion,
            aviso=avisos_celda[0] if avisos_celda else "",
            arre=col(cols.arre),
            arme=col(cols.arme),
            estado=estado,
            fecha_liberacion=fecha_liberacion_raw,
            clave_1=col(cols.clave_1),
            cant_1=col(cols.cant_1),
            clave_2=col(cols.clave_2),
            cant_2=col(cols.cant_2),
            avisos_secundarios=secundarios,
            col_arre_letra=col_arre_letra,
            col_arme_letra=col_arme_letra,
            col_estado_letra=col_estado_letra,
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
    necesita escribir ARME + estado).

    Las columnas de destino (ARRE/ARME/Estado) se toman de las letras resueltas
    por header en la lectura (`fila.col_*_letra`), NO de posiciones fijas.

    - numero_orden → col ARRE
    - numero_arme  → col ARME
    - estado_final → col Estado (default OPER)
    """
    col_arre = fila.col_arre_letra
    col_arme = fila.col_arme_letra
    col_estado = fila.col_estado_letra

    if dry_run:
        logger.info(
            f"[DRY-RUN] fila {fila.row_index}: "
            f"{col_arre}={numero_orden} | {col_arme}={numero_arme} | {col_estado}={estado_final}"
        )
        return

    if sheet is None:
        sheet = _get_sheet()

    updates = []
    bold_ranges = []
    row = fila.row_index

    if numero_orden is not None:
        updates.append({"range": f"{col_arre}{row}", "values": [[numero_orden]]})
        bold_ranges.append(f"{col_arre}{row}")
    if numero_arme is not None:
        updates.append({"range": f"{col_arme}{row}", "values": [[numero_arme]]})
        bold_ranges.append(f"{col_arme}{row}")
    if estado_final is not None:
        updates.append({"range": f"{col_estado}{row}", "values": [[estado_final]]})

    if not updates:
        logger.info(f"fila {fila.row_index}: nada para escribir")
        return

    sheet.batch_update(updates)

    fmt_bold = {"textFormat": {"bold": True}}
    for rng in bold_ranges:
        sheet.format(rng, fmt_bold)

    logger.info(
        f"Drive actualizado (fila {row}): {col_arre}={numero_orden} "
        f"{col_arme}={numero_arme} {col_estado}={estado_final}"
    )
