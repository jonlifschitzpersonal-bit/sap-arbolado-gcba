"""
Lee la planilla de Drive, filtra filas a procesar y escribe resultados.
"""

import os
import logging
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Optional
import gspread
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

# Índices de columna (base 0)
COL_A = 0   # Dirección (sólo para identificar el caso en logs y reportes)
COL_B = 1   # Número de aviso
COL_C = 2   # Número de orden ARRE
COL_D = 3   # Número de ARME
COL_E = 4   # Estado (INIC / PROG)
COL_O = 14  # Condición del relevamiento
COL_Q = 16  # Especie
COL_R = 17  # Altura
COL_U = 20  # Clave operación poda
COL_V = 21  # Clave retiro de poda

# Verificacion de estructura (se usa SOLO cuando una corrida da 0 pendientes, para
# confirmar que el "0 pendientes" no es por columnas movidas). Headers en fila 2.
FILA_HEADER = 2
HEADERS_ESPERADOS = {
    COL_A: "Direccion",
    COL_B: "Aviso",
    # La col C entra acá porque de ella depende la guarda anti-duplicado
    # (`_avisos_que_ya_tienen_orden`): si se moviera, la guarda dejaría de ver la
    # orden ya cargada y el flujo podría crear una segunda. Ver sesión del 18/08/2026.
    COL_C: "ARRE",
    COL_E: "Estado SAP",
    COL_O: "Observaciones",
    COL_Q: "Especie",
}


def verificar_estructura(sheet) -> list[str]:
    """Devuelve discrepancias de headers ([] = estructura OK). Ver _estructura."""
    import _estructura
    return _estructura.verificar_headers(sheet, HEADERS_ESPERADOS, FILA_HEADER)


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


_PATRON_AVISO = re.compile(r"S\d{6,}/\d{2,}", re.IGNORECASE)


def _parsear_avisos_col_b(texto: str) -> list[str]:
    """
    TODOS los avisos de la col B, en el orden en que aparecen.

    Una celda puede traer dos (a veces tres) avisos separados por espacio o por
    salto de línea. El primero es el PRINCIPAL —el que entra a IW22 y agrupa las
    posiciones— y el resto se VINCULAN en la pestaña Objetos de la orden
    (Guido 21/08/2026). Antes la celda entera se usaba como nº de aviso y SAP
    rechazaba el QMNUM.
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
    return [crudo.split()[0]] if crudo else []


def _primer_aviso(valor_col_b: str) -> str:
    """La col B a veces trae más de un aviso ('S00.. S00..'); tomamos el primero
    como identificador de la fila."""
    avisos = _parsear_avisos_col_b(valor_col_b)
    return avisos[0] if avisos else ""


def localizar_filas_para_escribir(
    all_rows: list[list[str]], posiciones: list["Posicion"]
) -> tuple[list[int], bool]:
    """
    Defensa contra desfase de filas (sesión 18, 10/06/2026): si alguien edita el
    Sheet (inserta/borra filas) mientras corre el agente, los `row_index` que se
    leyeron al inicio quedan viejos y las escrituras por nº de fila caen en filas
    vecinas equivocadas — corrompiendo avisos que no se tocaron.

    Esta función recibe un snapshot FRESCO del Sheet (`all_rows`, base 0) y las
    posiciones a escribir (todas del mismo aviso) y devuelve `(filas, ok)`:
      - Camino rápido: si la col B de cada `row_index` cacheado sigue coincidiendo
        con el aviso esperado, devuelve esos mismos row_index.
      - Si hay desfase: reubica por (col B == aviso  AND  col E == INIC). Si el nº
        de filas reubicadas coincide con el nº de posiciones, las devuelve.
      - Si no se puede reubicar con seguridad (cantidad distinta / no encontrado),
        devuelve `([], False)` para que el caller NO escriba y lo reporte.
    """
    if not posiciones:
        return [], False
    aviso = posiciones[0].aviso

    # Camino rápido: validar que cada row_index cacheado siga apuntando al aviso.
    cacheadas: list[int] = []
    coincide = True
    for p in posiciones:
        idx = p.row_index - 1
        if 0 <= idx < len(all_rows) and COL_B < len(all_rows[idx]):
            b = _primer_aviso(all_rows[idx][COL_B])
        else:
            b = ""
        if b == p.aviso:
            cacheadas.append(p.row_index)
        else:
            coincide = False
            break
    if coincide:
        return cacheadas, True

    # Desfase detectado → reubicar por nº de aviso + estado INIC (sin procesar).
    logger.warning(
        f"Desfase de filas detectado para aviso {aviso}: la col B del row_index "
        f"cacheado no coincide. Reubicando por nº de aviso + estado INIC."
    )
    relocal: list[int] = []
    for i, r in enumerate(all_rows):
        b = _primer_aviso(r[COL_B]) if COL_B < len(r) else ""
        e = (r[COL_E].strip() if COL_E < len(r) else "")
        if b == aviso and e == "INIC":
            relocal.append(i + 1)

    if relocal and len(relocal) == len(posiciones):
        logger.warning(f"Aviso {aviso}: reubicado a fila(s) {relocal}.")
        return relocal, True

    logger.error(
        f"Aviso {aviso}: NO se pudo reubicar con seguridad "
        f"(esperaba {len(posiciones)} fila(s) INIC, encontró {len(relocal)}). "
        f"NO se escribe en el Sheet para no corromper filas vecinas — revisar a mano."
    )
    return [], False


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
    direccion: str = ""  # col A — para identificar el caso ante una persona


@dataclass
class Aviso:
    """Agrupa todas las posiciones de un mismo número de aviso."""
    numero: str
    posiciones: list[Posicion] = field(default_factory=list)
    # Avisos extra que venían en la misma celda de col B: no entran a IW22, se
    # VINCULAN a la orden en la pestaña Objetos (Guido 21/08/2026).
    avisos_secundarios: list[str] = field(default_factory=list)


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


def _avisos_que_ya_tienen_orden(data_rows: list[list[str]]) -> dict[str, tuple[int, str, str]]:
    """
    Avisos que en alguna de sus filas ya traen orden en la col C.

    Existe por el caso del 18/08/2026: Ale creó la orden a mano en SAP y la
    escribió en la col C, pero dejó la col E en INIC. El filtro de pendientes
    mira sólo la col E, así que el flujo fue a IW22 a crearle una SEGUNDA orden
    al mismo aviso. Esa vez zafamos porque SAP no mostró el popup y la corrida
    se cortó sola; una orden de más se liquida y se paga.

    Se mira TODA la solapa, sin filtrar por estado ni por condición: un aviso a
    medio cargar (unas filas en PROG y otras en INIC) es exactamente el caso
    peligroso. Devuelve {aviso: (fila, dirección, orden)} con el primer hallazgo.
    """
    encontrados: dict[str, tuple[int, str, str]] = {}
    for i, row in enumerate(data_rows):
        aviso_num = _primer_aviso(row[COL_B] if COL_B < len(row) else "")
        if not aviso_num or aviso_num in encontrados:
            continue
        orden = (row[COL_C].strip() if COL_C < len(row) else "")
        if not orden:
            continue
        direccion = (row[COL_A].strip() if COL_A < len(row) else "")
        encontrados[aviso_num] = (i + 2, direccion, orden)
    return encontrados


def msg_orden_ya_cargada(
    fila: int, direccion: str, aviso: str, orden: str, filas_pendientes: list[int]
) -> str:
    """Texto del salteo por orden ya cargada. Va al PDF de Guido (motivo operativo):
    lo destraba él o Ale marcando la col E, no es una falla nuestra."""
    return (
        f"Fila {fila} ({direccion or 'sin direccion'} / {aviso}): la col C ya tiene la "
        f"orden {orden} — se OMITE el caso completo (filas {filas_pendientes}) para no "
        "duplicar la orden en SAP. Revisar con Guido/Ale si corresponde marcar la col E."
    )


def filtrar_ya_cargados(avisos: list[Aviso], data_rows: list[list[str]]) -> list[Aviso]:
    """Saca los avisos que ya tienen orden en la col C. Frena, no avisa y sigue."""
    ya_cargados = _avisos_que_ya_tienen_orden(data_rows)
    quedan = []
    for av in avisos:
        if av.numero in ya_cargados:
            fila, direccion, orden = ya_cargados[av.numero]
            filas_pendientes = sorted(p.row_index for p in av.posiciones)
            logger.warning(msg_orden_ya_cargada(
                fila, direccion, av.numero, orden, filas_pendientes))
            continue
        quedan.append(av)
    return quedan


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

        # La col B puede traer 2 o 3 avisos en la misma celda. El primero es el
        # PRINCIPAL (entra a IW22 y agrupa las posiciones); los demás se vinculan
        # después en la pestaña Objetos de la orden (Guido 21/08/2026). Antes se
        # usaba la celda entera como nº de aviso y SAP rechazaba el QMNUM.
        avisos_celda = _parsear_avisos_col_b(get_col(COL_B))
        aviso_num = avisos_celda[0] if avisos_celda else ""
        secundarios_celda = avisos_celda[1:]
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
            direccion=get_col(COL_A),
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
        # Varias filas pueden compartir el aviso principal: los secundarios se
        # acumulan sin repetir, porque se vinculan UNA vez a la orden del aviso.
        for extra in secundarios_celda:
            if extra not in avisos[aviso_num].avisos_secundarios:
                avisos[aviso_num].avisos_secundarios.append(extra)
                logger.info(
                    f"Fila {row_index} ({get_col(COL_A) or 'sin direccion'}, aviso "
                    f"{aviso_num}): la col B trae además el aviso {extra} — se va a "
                    f"vincular en la pestaña Objetos de la orden"
                )

    # Guarda anti-duplicado: un aviso que ya tiene orden NO se vuelve a cargar,
    # aunque su col E siga en INIC.
    result = filtrar_ya_cargados(list(avisos.values()), data_rows)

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

    if not posiciones:
        return

    if sheet is None:
        sheet = _get_sheet()

    # Defensa contra desfase de filas: releer el Sheet y verificar/reubicar antes
    # de escribir (ver localizar_filas_para_escribir).
    all_rows = sheet.get_all_values()
    filas, ok = localizar_filas_para_escribir(all_rows, posiciones)
    if not ok:
        raise RuntimeError(
            f"Aviso {posiciones[0].aviso}: la orden {numero_orden} (+ARME {numero_arme}) "
            f"se creó en SAP pero NO se pudo ubicar la fila en el Sheet sin riesgo de "
            f"corromper filas vecinas. Cargar a mano: C={numero_orden} D={numero_arme} E=PROG."
        )

    updates = []
    bold_ranges = []
    for row in filas:
        updates.append({"range": f"C{row}", "values": [[numero_orden]]})
        updates.append({"range": f"D{row}", "values": [[numero_arme]]})
        updates.append({"range": f"E{row}", "values": [["PROG"]]})
        bold_ranges.append(f"C{row}:D{row}")

    sheet.batch_update(updates)

    # Aplicar negrita en cols C y D para que los números destaquen
    fmt_bold = {"textFormat": {"bold": True}}
    for rng in bold_ranges:
        sheet.format(rng, fmt_bold)

    logger.info(f"Drive actualizado: orden={numero_orden} ARME={numero_arme} en fila(s) {filas}")


def get_sheet_instance() -> gspread.Worksheet:
    return _get_sheet()
