"""
=============================================================================
FLUJO ACEPTAR PLANTACIONES — NO MEZCLAR CON PLANTACIONES, PUNTUALES NI CAMPAÑA
=============================================================================

Cliente del Drive para el flujo "ACEPTAR PLANTACIONES" sobre la solapa
PLANTACIONES del Sheet "Seguimiento Arbolado 2026".

OJO: es un flujo SEPARADO del de plantaciones "normal" (`plantaciones_client.py`
+ `main_plantaciones.py`). Comparten la misma solapa del Drive, pero acá:
  - el filtro es por col K (Mes de Liquidación) = mes en curso, NO por col L (hoy);
  - se entra a la pantalla Ampliación (ARB-DG, especie de col T);
  - el ARME se ACEPTA (status hasta ACEP) y el grupo plan del ARME es AR3;
  - el estado final que se escribe en col F es REOK (no OPER).

Cuando el usuario pida "corrida de aceptar plantaciones" se usa este archivo
y `main_aceptar_plantaciones.py`. Confirmado con Guido 24/06/2026
(ver `docs/flujo-aceptar-plantaciones.md`).

Estructura de la solapa PLANTACIONES:

  Fila 1: banner azul (descartable)
  Fila 2: headers (n | Direccion | Aviso | ARRE | ARME | Estado SAP | ... |
                   Mes de Liquidación | Fecha de liberacion de orden | ...)
  Fila 3: banner intermedio "DIRECCIONES LIQUIDADAS PARA REMPLAZAR" (descartable)
  Fila 4+: datos

Columnas usadas por el flujo:
  B  (1)  Direccion          — título de la orden (en IW31 se le agrega " PLAN")
  C  (2)  Aviso              — nº de aviso (puede estar vacío). Formato SXXXXXXXX/YY
  D  (3)  ARRE               — nº de orden ARRE (vacío si no fue creada)
  E  (4)  ARME               — nº de ARME (vacío si no fue creado)
  F  (5)  Estado SAP         — todo lo que no sea REOK/CANC se procesa
                               (INIC / PROG / vacío / OPER / OPER S/VISUALIZACION)
  K (10)  Mes de Liquidación — DRIVER del filtro (nombre de mes, ej "junio")
  T (19)  Especie            — para la Ampliación (ARB-DG → USR00)
  V (21)  Clave Modelo 1     — 1ª clave de Oper (lleva la ampliación). Duración 1.
  W (22)  Clave Modelo 2     — 2ª clave de Oper. Duración 1.

Sub-casos (resueltos dentro del flujo, no en el filtro de lectura):
  Caso A — col C vacía + col D vacía → IW31 (crear orden) + IW36 (ARME aceptado)
  Caso B — col C llena + col D vacía → IW22 (crear orden desde aviso) + IW36
  Caso C — col D llena + col E vacía → solo IW36
  Caso D — col D y col E llenas     → solo IW32: aceptar el ARME que ya existe
                                      (lo dejó "agrandar plantera" en EJEC)

Al terminar: col D = orden ARRE, col E = ARME, col F = "REOK".
"""

import os
import re
import logging
import unicodedata
from dataclasses import dataclass
from datetime import date
from typing import Optional

import gspread
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Índices de columna (base 0) — solapa PLANTACIONES
# ---------------------------------------------------------------------------

COL_B_DIRECCION         = 1   # dirección (título de la orden)
COL_C_AVISO             = 2   # nº de aviso (puede venir vacío)
COL_D_ARRE              = 3   # nº orden ARRE
COL_E_ARME              = 4   # nº ARME
COL_F_ESTADO            = 5   # Estado SAP
COL_K_MES_LIQUIDACION   = 10  # Mes de Liquidación — driver del filtro
COL_T_ESPECIE           = 19  # Especie — para la Ampliación
COL_V_CLAVE_1           = 21  # 1ª clave modelo (Oper) — lleva la ampliación
COL_W_CLAVE_2           = 22  # 2ª clave modelo (Oper)

# Verificacion de estructura (SOLO cuando una corrida da 0 pendientes). Headers
# en fila 2. Si estas columnas clave (sobre todo Estado y Mes de Liquidacion, que
# son el filtro) no estan, el "0 pendientes" no es confiable.
FILA_HEADER = 2
HEADERS_ESPERADOS = {
    COL_B_DIRECCION:       "Direccion",
    COL_C_AVISO:           "Aviso",
    COL_F_ESTADO:          "Estado SAP",
    COL_K_MES_LIQUIDACION: "Mes de Liquidacion",
    COL_T_ESPECIE:         "Especie",
}


def verificar_estructura(sheet) -> list[str]:
    """Devuelve discrepancias de headers ([] = estructura OK). Ver _estructura."""
    import _estructura
    return _estructura.verificar_headers(sheet, HEADERS_ESPERADOS, FILA_HEADER)


# Estados de col F TERMINALES: la fila ya está cerrada y NO se vuelve a tocar.
# Todo lo demás se procesa. Guido 27/07/2026: "se acepta todo lo que tenga mes de
# liquidación en curso" — por eso el criterio pasó de lista blanca (INIC/PROG/vacío)
# a lista negra: así entran también `OPER` y `OPER S/VISUALIZACION`, que son filas
# ya cargadas por "agrandar plantera" a las que solo les falta ACEPTAR el ARME
# (Caso D), y cualquier estado nuevo que aparezca no se saltea en silencio.
ESTADOS_TERMINALES = {"reok", "canc", "anul"}


def _es_procesable(estado: str) -> bool:
    """True si la fila todavía hay que trabajarla (col F no es un estado final)."""
    return _normalizar(estado) not in ESTADOS_TERMINALES

# Estado final que se escribe a col F al terminar la fila (orden aceptada).
# El Sheet real usa "REOK" (384 filas ya aceptadas); el "reoc" de la
# transcripción del 24/06/2026 era una mala transcripción de "REOK".
ESTADO_FINAL_REOK = "REOK"

# Duración fija de cada operación (Guido 24/06/2026: "duración es uno, siempre").
DURACION_OPER = "1"

# Solapa
SHEET_NAME_PLANTACIONES = os.getenv("SHEET_NAME_PLANTACIONES", "PLANTACIONES")

# Fila desde la que arrancan los datos (1-based). Filas 1/2/3 = banner/headers/banner.
FILA_PRIMER_DATO = 4

MESES_ES = [
    "",
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]


# ---------------------------------------------------------------------------
# Tipos de fila
# ---------------------------------------------------------------------------

def ident_caso(row_index: int, direccion: str = "", aviso: str = "",
               arre: str = "", arme: str = "") -> str:
    """'Fila 326 (SAN BENITO DE PALERMO 1569, orden 408216550)' para los logs.

    El nº de fila solo NO identifica el caso: al Sheet le insertan y le reordenan
    filas, y para cuando alguien lee el informe esa fila ya es otra. Todo mensaje
    que después vaya a mirar una persona tiene que traer el dato distintivo acá
    mismo — el informe del 18/08/2026 le mandó a Guido "Fila 326: col T (Especie)
    vacía" y no había con qué saber de qué caso hablaba.

    Se elige UN número, el más de negocio de los que haya (aviso > ARRE > ARME):
    los tres juntos hacen un renglón ilegible. **La prioridad tiene que coincidir
    con la de `ANCLAS_CASO` en `..\\_alertas\\incidencias.py`**, que arma el mismo
    ident leyendo el encabezado del caso; si divergen, un mismo caso sale en dos
    renglones distintos del informe.

    Se toma sueltos y no una `FilaAceptarPlantacion` porque los filtros de
    `leer_pendientes` loguean ANTES de construirla.
    """
    partes = []
    if direccion.strip():
        # Las direcciones del Sheet traen tabs adentro.
        partes.append(" ".join(direccion.replace("\t", " ").split()))
    if aviso.strip():
        partes.append(f"aviso {aviso.strip()}")
    elif arre.strip():
        partes.append(f"orden {arre.strip()}")
    elif arme.strip():
        partes.append(f"ARME {arme.strip()}")
    return f"Fila {row_index} ({', '.join(partes)})" if partes else f"Fila {row_index}"


@dataclass
class FilaAceptarPlantacion:
    """Una fila procesable de ACEPTAR PLANTACIONES (solapa PLANTACIONES)."""
    row_index: int          # fila real en la hoja (base 1)
    direccion: str          # col B — título de la orden
    aviso: str              # col C — nº de aviso (puede ser "")
    arre: str               # col D — nº de orden (puede ser "")
    arme: str               # col E — nº de ARME (puede ser "")
    estado: str             # col F — INIC / PROG / vacío
    mes_liquidacion: str    # col K — nombre del mes (crudo, para logging)
    especie: str            # col T — para la Ampliación (USR00)
    clave_1: str            # col V — 1ª clave de Oper
    clave_2: str            # col W — 2ª clave de Oper

    def ident(self) -> str:
        """Cómo se nombra esta fila en cualquier mensaje que lea una persona."""
        return ident_caso(self.row_index, self.direccion, self.aviso,
                          self.arre, self.arme)

    def caso(self) -> str:
        """Devuelve 'A' | 'B' | 'C' | 'D' | 'INDEFINIDO' según las cols C/D/E."""
        tiene_aviso = bool(self.aviso.strip())
        tiene_arre = bool(self.arre.strip())
        tiene_arme = bool(self.arme.strip())
        # D primero: la fila ya tiene TODO creado (la cargó "agrandar plantera",
        # que deja el ARME en EJEC). No hay nada que crear, solo aceptar el ARME.
        if tiene_arre and tiene_arme:
            return "D"
        # ARME sin ARRE = dato inconsistente. NO cae en A/B (crearían una orden
        # nueva duplicando una que ya existe): se deja para revisar a mano.
        if tiene_arme:
            return "INDEFINIDO"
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
    """Quita tildes, lower, colapsa espacios — para comparar."""
    if not texto:
        return ""
    nfkd = unicodedata.normalize("NFKD", texto)
    sin_tildes = "".join(c for c in nfkd if not unicodedata.combining(c))
    return " ".join(sin_tildes.lower().split())


def _mes_actual_nombre() -> str:
    return MESES_ES[date.today().month]


def _clave_valida(clave: str) -> bool:
    """False si la clave está vacía o es un error de fórmula (#N/A, #REF!, etc.)."""
    c = clave.strip()
    return bool(c) and not c.startswith("#")


# Patrón de nº de aviso: SXXXXXXXX/YY (ej. S00386034/26).
_AVISO_RE = re.compile(r"S\d{6,}/\d{2}", re.IGNORECASE)


def _primer_aviso(texto: str) -> str:
    """
    Col C puede traer VARIOS avisos separados por espacio (ej. una manzana con
    dos avisos: 'S00386034/26 S00386019/26'). En IW22 va UNO solo y Guido
    confirmó (24/07/2026) que da igual cuál -> tomamos el primero. '' si no hay.
    """
    if not texto:
        return ""
    encontrados = _AVISO_RE.findall(texto)
    if encontrados:
        return encontrados[0]
    tokens = texto.split()          # fallback si el formato no matchea el patrón
    return tokens[0] if tokens else ""


def _es_mes_liquidacion_actual(col_k_valor: str, mes_objetivo: str) -> bool:
    """True si col K contiene el nombre del mes objetivo (normalizado)."""
    norm = _normalizar(col_k_valor)
    if not norm:
        return False
    return mes_objetivo in norm


# Meses hacia atrás que cuentan como liquidación VENCIDA (los posteriores son a
# futuro y no se avisan). Mismo criterio que extracciones y corte de raíz.
MESES_VENCIDOS = 6


def mes_liquidacion_vencido(col_k_valor: str, mes_objetivo: str) -> str:
    """El mes de la col K si es uno de los MESES_VENCIDOS anteriores al objetivo ('' si no)."""
    norm = _normalizar(col_k_valor)
    if not norm or mes_objetivo not in MESES_ES:
        return ""
    actual = MESES_ES.index(mes_objetivo)
    for k in range(1, MESES_VENCIDOS + 1):
        mes = MESES_ES[(actual - k - 1) % 12 + 1]
        if mes in norm:
            return mes
    return ""


def msg_mes_liquidacion_vencido(row_index: int, direccion: str, aviso: str, mes: str,
                                estado: str, mes_objetivo: str) -> str:
    """Renglón del PDF de Guido: mes de liquidación que ya pasó y la fila sin aceptar.
    Antes se descartaba callada: el filtro sólo mira el mes en curso, así que una
    fila que no se aceptó en su mes quedaba afuera para siempre. Jonathan,
    16/12/2026: lo que no se carga por un dato va siempre al PDF."""
    partes = [p for p in (" ".join(direccion.split()), " ".join(aviso.split())) if p]
    ident = f"Fila {row_index} ({' / '.join(partes)})" if partes else f"Fila {row_index}"
    return (f"{ident}: el mes de liquidación es {mes} y nunca se aceptó (Estado SAP "
            f"'{estado or 'vacío'}') — el robot sólo acepta las del mes en curso. Si todavía "
            f"va, poner {mes_objetivo} en 'Mes de Liquidación'; si ya se aceptó a mano, "
            f"anotar REOK")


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
    mes: Optional[str] = None,
) -> list[FilaAceptarPlantacion]:
    """
    Lee la solapa PLANTACIONES y devuelve las filas a ACEPTAR según:

        col K (Mes de Liquidación) contiene el mes objetivo (default = mes actual)
        AND col F (estado) NO es terminal (todo salvo REOK/CANC)

    El routing entre Caso A/B/C/D se hace después (ver `FilaAceptarPlantacion.caso()`).
    """
    mes_objetivo = _normalizar(mes) if mes else _mes_actual_nombre()

    sheet = _get_sheet()
    all_rows = sheet.get_all_values()

    # Datos desde fila FILA_PRIMER_DATO (1-based): all_rows[FILA_PRIMER_DATO-1] = primera fila.
    data_rows = all_rows[FILA_PRIMER_DATO - 1:]

    resultado: list[FilaAceptarPlantacion] = []
    logger.info(f"ACEPTAR PLANTACIONES: filtrando mes de liquidación = '{mes_objetivo}'")

    for i, row in enumerate(data_rows):
        row_index = FILA_PRIMER_DATO + i

        def col(idx: int) -> str:
            return row[idx].strip() if idx < len(row) else ""

        estado = col(COL_F_ESTADO)

        # Filtro #1: estado no terminal (REOK/CANC ya están cerradas)
        if not _es_procesable(estado):
            continue

        # Filtro #2: mes de liquidación (col K) == mes objetivo
        if not _es_mes_liquidacion_actual(col(COL_K_MES_LIQUIDACION), mes_objetivo):
            vencido = mes_liquidacion_vencido(col(COL_K_MES_LIQUIDACION), mes_objetivo)
            if vencido and (col(COL_B_DIRECCION) or col(COL_C_AVISO)):
                logger.warning(msg_mes_liquidacion_vencido(
                    row_index, col(COL_B_DIRECCION), col(COL_C_AVISO), vencido, estado,
                    mes_objetivo))
            continue

        direccion = col(COL_B_DIRECCION)
        if not direccion:
            logger.warning(
                f"{ident_caso(row_index, aviso=col(COL_C_AVISO), arre=col(COL_D_ARRE), arme=col(COL_E_ARME))}: "
                f"estado='{estado}' y mes matchea, pero col B (Direccion) está "
                f"vacía — se omite"
            )
            continue

        # Col C puede traer varios avisos: en IW22 va uno solo (Guido 24/07/2026:
        # cualquiera sirve) -> tomamos el primero y lo dejamos asentado acá.
        aviso_raw = col(COL_C_AVISO)
        aviso = _primer_aviso(aviso_raw)
        if aviso and aviso != aviso_raw.strip():
            logger.info(
                f"{ident_caso(row_index, direccion=direccion)}: col C trae varios avisos ('{aviso_raw}') -> "
                f"uso el primero '{aviso}' (Guido 24/07/2026: cualquiera sirve)"
            )

        fila = FilaAceptarPlantacion(
            row_index=row_index,
            direccion=direccion,
            aviso=aviso,
            arre=col(COL_D_ARRE),
            arme=col(COL_E_ARME),
            estado=estado,
            mes_liquidacion=col(COL_K_MES_LIQUIDACION),
            especie=col(COL_T_ESPECIE),
            clave_1=col(COL_V_CLAVE_1),
            clave_2=col(COL_W_CLAVE_2),
        )

        # Filtro #3: en Caso A/B (que crean la orden y cargan claves de Oper)
        # la 1ª clave (col V) tiene que ser válida. Las filas con la fórmula
        # rota (#N/A / #REF!) o sin clave se saltean para no romper en SAP —
        # Guido/Ale deben completarlas. En Caso C la col V no se usa (solo IW36).
        if fila.caso() in ("A", "B") and not _clave_valida(fila.clave_1):
            logger.warning(
                # El sub-caso va en el MOTIVO: el patrón de `incidencias.py` lee un
                # solo "(dato)" pegado a los dos puntos, y con dos paréntesis la línea
                # cae en la red de seguridad como "sin identificar".
                f"{fila.ident()}: caso {fila.caso()} - clave_1 (col V) inválida "
                f"('{fila.clave_1}') — se omite (completar en el Drive)"
            )
            continue

        resultado.append(fila)

    logger.info(
        f"ACEPTAR PLANTACIONES: {len(resultado)} fila(s) pendiente(s) para mes '{mes_objetivo}'"
    )

    if dry_run:
        for f in resultado:
            logger.info(
                f"  fila {f.row_index} | caso {f.caso()} | direccion='{f.direccion}' | "
                f"aviso='{f.aviso}' | ARRE='{f.arre}' | ARME='{f.arme}' | "
                f"especie='{f.especie}' | clave1={f.clave_1} | clave2={f.clave_2}"
            )
    return resultado


# ---------------------------------------------------------------------------
# Escritura (defensiva — ver [[feedback_escritura_drive_defensiva]], sesión 18)
# ---------------------------------------------------------------------------

def _localizar_fila_para_escribir(
    sheet: gspread.Worksheet, fila: FilaAceptarPlantacion
) -> Optional[int]:
    """
    Defensa contra desfase de filas: si alguien edita el Sheet (inserta/borra
    filas) mientras corre el agente, el `row_index` leído al inicio queda viejo
    y la escritura por nº de fila cae en una fila vecina equivocada.

    A diferencia de extracciones (que reubica por nº de aviso, único por fila),
    acá la identidad estable de una fila es su DIRECCIÓN (col B), porque muchas
    filas no tienen aviso (Caso A) y un mismo aviso/orden puede compartir varias
    filas (clusters). Estrategia:
      - Camino rápido: si la col B del `row_index` cacheado sigue coincidiendo
        con la dirección esperada, usa ese índice.
      - Desfase: reubica por (col B == dirección  AND  col F ∈ procesables). Si
        hay exactamente una candidata, la usa.
      - Ambigüedad (0 o >1 candidatas): devuelve None → el caller NO escribe y
        reporta (mejor dejar una fila sin marcar + alerta que pisar una vecina).
    """
    all_rows = sheet.get_all_values()
    idx0 = fila.row_index - 1
    objetivo = _normalizar(fila.direccion)

    # Camino rápido: la col B del row_index cacheado sigue siendo la dirección esperada.
    if 0 <= idx0 < len(all_rows) and COL_B_DIRECCION < len(all_rows[idx0]):
        if _normalizar(all_rows[idx0][COL_B_DIRECCION]) == objetivo:
            return fila.row_index

    # Desfase detectado → reubicar por dirección + estado aún sin procesar.
    logger.warning(
        f"Desfase de filas detectado para '{fila.direccion}': la col B del "
        f"row_index cacheado ({fila.row_index}) no coincide. Reubicando por "
        f"dirección + estado procesable."
    )
    candidatas = [
        i + 1
        for i, r in enumerate(all_rows)
        if (_normalizar(r[COL_B_DIRECCION]) if COL_B_DIRECCION < len(r) else "") == objetivo
        and _es_procesable(r[COL_F_ESTADO] if COL_F_ESTADO < len(r) else "")
    ]
    if len(candidatas) == 1:
        logger.warning(f"'{fila.direccion}': reubicado a fila {candidatas[0]}.")
        return candidatas[0]

    logger.error(
        f"'{fila.direccion}': NO se pudo reubicar con seguridad "
        f"(encontró {len(candidatas)} fila(s) procesables con esa dirección). "
        f"NO se escribe en el Sheet para no corromper filas vecinas — revisar a mano."
    )
    return None


def escribir_resultado(
    sheet: Optional[gspread.Worksheet],
    fila: FilaAceptarPlantacion,
    numero_orden: Optional[str] = None,
    numero_arme: Optional[str] = None,
    estado_final: str = ESTADO_FINAL_REOK,
    dry_run: bool = False,
) -> None:
    """
    Actualiza la fila con los nuevos valores. Solo escribe las columnas cuyos
    valores se le pasaron (los None se ignoran — útil para Caso C que solo
    necesita escribir col E + col F).

    - numero_orden → col D
    - numero_arme  → col E
    - estado_final → col F (default REOK)

    Antes de escribir, reubica la fila con `_localizar_fila_para_escribir` para
    no pisar una fila vecina si el Sheet se editó durante la corrida.
    """
    if dry_run:
        logger.info(
            f"[DRY-RUN] fila {fila.row_index}: "
            f"D={numero_orden} | E={numero_arme} | F={estado_final}"
        )
        return

    if sheet is None:
        sheet = _get_sheet()

    row = _localizar_fila_para_escribir(sheet, fila)
    if row is None:
        raise RuntimeError(
            f"No se pudo ubicar con seguridad la fila de '{fila.direccion}' "
            f"(row_index cacheado {fila.row_index}). orden={numero_orden} / "
            f"ARME={numero_arme} se crearon en SAP pero NO se anotaron en el "
            f"Drive — escribir a mano."
        )

    updates = []
    bold_ranges = []

    if numero_orden is not None:
        updates.append({"range": f"D{row}", "values": [[numero_orden]]})
        bold_ranges.append(f"D{row}")
    if numero_arme is not None:
        updates.append({"range": f"E{row}", "values": [[numero_arme]]})
        bold_ranges.append(f"E{row}")
    if estado_final is not None:
        updates.append({"range": f"F{row}", "values": [[estado_final]]})

    if not updates:
        logger.info(f"fila {row}: nada para escribir")
        return

    sheet.batch_update(updates)

    fmt_bold = {"textFormat": {"bold": True}}
    for rng in bold_ranges:
        try:
            sheet.format(rng, fmt_bold)
        except Exception as e:
            logger.warning(f"No se pudo aplicar formato bold en {rng}: {e}")

    logger.info(
        f"Drive actualizado (fila {row}): D={numero_orden} E={numero_arme} F={estado_final}"
    )
