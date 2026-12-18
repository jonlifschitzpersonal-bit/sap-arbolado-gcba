"""
=============================================================================
FLUJO PUNTUALES SIN AVISO (fenómeno del Niño) — NO MEZCLAR CON PUNTUALES
=============================================================================

Lee la solapa PUNTUALES del Drive y arma las órdenes que se crean SIN aviso:
reclamos del fenómeno del Niño, que nunca van a tener nº de aviso (Guido,
24/11/2026). El flujo de puntuales normal (`main.py` + `drive_client.py`) los
descarta en silencio porque agrupa todo por aviso.

Reglas de Guido (24/11/2026):
  - Se carga la fila que NO tiene aviso (col B) y cuyo mes de liquidación
    (col T) es el mes en curso **o el anterior** (Jonathan, 04/12/2026: Ale
    marca filas del mes anterior cuando ese mes ya cerró — el 02/12 aparecieron
    204 filas de noviembre que el flujo ignoró en silencio).
  - La orden lleva el mes DE LA FILA (fechas 01–fin de mes y campo de
    clasificación MM/AAAA), no el de hoy (Jonathan, 04/12/2026): `periodo_de`.
  - Una orden tiene como máximo TRES posiciones: la fila ACEPTADO abre la orden
    y las de SEGUNDA / TERCERA POSICION que vienen justo abajo se le suman.

Lo que NO se hace a propósito:
  - Una fila de 2ª/3ª posición nunca abre una orden por su cuenta: si no tiene
    un ACEPTADO arriba en el mismo bloque, se avisa y no se carga (es el mismo
    criterio que `drive_client.agrupar_pendientes`).
  - La col T se reconoce por su TÍTULO ('MES DE LIQUIDACION'). Hasta diciembre de
    2026 no tenía: si se lo borran, se valida por CONTENIDO y, si tampoco trae
    nombres de mes, el flujo frena (`verificar_estructura`).
  - Una fila lista (INIC + aceptado / 2ª / 3ª) sin un mes que se entienda en la
    col T no se carga, pero se avisa: no se descarta callada.

Escritura al Drive: col C = ARRE, col D = ARME, col E = estado final. Por
contenido (col A + col B vacía), nunca por nº de fila solo.
"""

from __future__ import annotations

import logging
import os
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from typing import Optional

import gspread

from drive_client import (
    COL_A, COL_B, COL_C, COL_D, COL_E, COL_O, COL_Q, COL_R, COL_U, COL_V, COL_T,
    HEADERS_ESPERADOS as HEADERS_PUNTUALES,
    FILA_HEADER,
    Aviso,
    Posicion,
    _parsear_avisos_col_b,
    condicion_canonica,
    _normalizar as _normalizar_condicion,
    completar_claves,
)

logger = logging.getLogger(__name__)

SHEET_NAME = "PUNTUALES"

# Mes de liquidación: sin título hasta diciembre de 2026; al 11/12/2026,
# 'MES DE LIQUIDACION'. Desde el 14/12/2026 es la col U (se insertó ESTADO en la
# O): el índice viene de drive_client (`COL_T`, nombre histórico).

# La 1ª fila de datos: fila 1 = banner, fila 2 = headers.
FILA_PRIMER_DATO = 3

# Condiciones (ya canonizadas con `condicion_canonica`).
COND_ABRE = {"aceptado"}
COND_SUMA = {"segunda posicion", "tercera posicion", "tercer posicion",
             "2da posicion", "3ra posicion"}
MAX_POSICIONES = 3

ESTADO_INIC = "INIC"
# Col E de una fila de 2ª/3ª posición: INIC o vacía (Ale marca INIC a veces sólo
# en la principal). Cualquier otro valor (PROG, REOK, CANC...) ya se resolvió.
ESTADOS_SUMA = {"INIC", ""}

# Estado final en la col E. Guido no lo dijo: el ARME queda aceptado (ACEP),
# igual que en "Plantaciones", que termina en REOK (verde en el Sheet). Se
# confirma con la orden de prueba; es un valor del Drive, se corrige fácil.
ESTADO_FINAL = "REOK"

MESES_ES = ["", "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
            "agosto", "septiembre", "octubre", "noviembre", "diciembre"]

# Headers que se verifican por nombre (fila 2). Los mismos de puntuales más las
# columnas que este flujo lee y puntuales no chequea.
HEADERS_ESPERADOS = dict(HEADERS_PUNTUALES)
# El mes de liquidación se valida acá aparte (`verificar_estructura`): por título
# y, si se lo borran, por contenido. No se pide estricto.
HEADERS_ESPERADOS.pop(COL_T, None)
HEADERS_ESPERADOS.update({
    COL_D: "ARME",
    COL_R: "Altura",
    COL_U: "Clave Modelo",
    COL_V: "Clave RP",
})

# Para reconocer la col T por contenido (sólo si no tiene título): al menos esta
# fracción de sus valores no vacíos tiene que ser un nombre de mes. Los reclamos
# cancelados llevan 'Cancelado' en vez del mes y no cuentan: son una parte chica
# del Sheet lleno, pero el 11/12/2026, con noviembre recién archivado, eran 18 de 85.
UMBRAL_MESES_COL_T = 0.9
COL_T_SIN_MES = {"cancelado", "cancelada"}


def _normalizar(texto: str) -> str:
    if not texto:
        return ""
    nfkd = unicodedata.normalize("NFKD", texto)
    sin_tildes = "".join(c for c in nfkd if not unicodedata.combining(c))
    return " ".join(sin_tildes.lower().replace("\t", " ").split())


def mes_actual() -> str:
    return MESES_ES[date.today().month]


def meses_a_cargar(hoy: Optional[date] = None) -> list[str]:
    """[mes anterior, mes en curso]: los dos meses de liquidación que se cargan."""
    hoy = hoy or date.today()
    return [MESES_ES[12 if hoy.month == 1 else hoy.month - 1], MESES_ES[hoy.month]]


def periodo_de(mes: str, hoy: Optional[date] = None) -> tuple[str, str, str]:
    """(fecha_ini 'DD.MM.AAAA', fecha_fin, 'MM/AAAA') del mes de liquidación de la fila.

    Un mes posterior al de hoy es del año pasado (en enero, 'diciembre' es el
    diciembre anterior). Un mes que no se reconoce levanta: no se adivina.
    """
    import calendar
    hoy = hoy or date.today()
    nombre = _normalizar(mes)
    if nombre not in MESES_ES[1:]:
        raise ValueError(f"mes de liquidación no reconocido: '{mes}'")
    m = MESES_ES.index(nombre)
    anio = hoy.year if m <= hoy.month else hoy.year - 1
    ultimo = calendar.monthrange(anio, m)[1]
    return f"01.{m:02d}.{anio}", f"{ultimo:02d}.{m:02d}.{anio}", f"{m:02d}/{anio}"


def ident_caso(row_index: int, direccion: str = "", orden: str = "") -> str:
    """'Fila 297 (Gorostiaga 2250 Exacta)' — siempre con el dato del caso.

    El nº de fila solo no identifica nada: para cuando alguien lee el informe,
    esa fila ya es otra. Sin la palabra que sigue a 'aviso' en minúscula
    (`RE_AVISO_INVALIDO` la leería como campo mal cargado).
    """
    partes = []
    if direccion.strip():
        partes.append(" ".join(direccion.split()))
    if orden.strip():
        partes.append(f"orden {orden.strip()}")
    return f"Fila {row_index} ({', '.join(partes)})" if partes else f"Fila {row_index}"


@dataclass
class FilaSinAviso:
    row_index: int
    direccion: str
    estado: str
    condicion: str        # canonizada
    condicion_raw: str
    especie: str
    altura: str
    clave_poda: str       # col U (vacía: sólo la 1ª se completa, ver `completar_claves`)
    clave_retiro: str     # col V (vacía: no se completa nunca)
    mes: str

    def ident(self) -> str:
        return ident_caso(self.row_index, self.direccion)


@dataclass
class GrupoSinAviso:
    """Una orden a crear: la fila ACEPTADO + hasta dos de 2ª/3ª posición."""
    filas: list[FilaSinAviso] = field(default_factory=list)

    @property
    def principal(self) -> FilaSinAviso:
        return self.filas[0]

    def ident(self) -> str:
        return self.principal.ident()

    def periodo(self) -> tuple[str, str, str]:
        """Fechas y MM/AAAA que lleva la orden: los del mes de la fila principal."""
        return periodo_de(self.principal.mes)

    def clave_registro(self) -> str:
        """Identidad estable del grupo para la memoria anti-duplicado."""
        dirs = " | ".join(_normalizar(f.direccion) for f in self.filas)
        return f"{_normalizar(self.principal.mes)} :: {dirs}"

    def como_aviso(self) -> Aviso:
        """El grupo en la forma que entiende el motor de puntuales (`sap_client`)."""
        posiciones = []
        for f in self.filas:
            # La U de la 1ª se completa (Guido, 26/11/2026). Puntuales dejó de hacerlo el
            # 18/12/2026; acá sigue hasta que lo definan para el Niño. `agrupar` ya descartó
            # los grupos con claves que siguen vacías.
            clave_poda, clave_retiro, _ = completar_claves(
                f.condicion, f.clave_poda, f.clave_retiro, completar_primera=True)
            if clave_poda and not f.clave_poda:
                logger.info(f"{f.ident()}: col U vacía -> {clave_poda} (1ª posición)")
            posiciones.append(Posicion(
                row_index=f.row_index, aviso="", direccion=f.direccion,
                especie=f.especie, altura=f.altura,
                clave_poda=clave_poda, clave_retiro=clave_retiro,
                condicion=f.condicion_raw, estado=f.estado,
            ))
        return Aviso(numero="", posiciones=posiciones)


# ---------------------------------------------------------------------------
# Sheet
# ---------------------------------------------------------------------------

def get_sheet() -> gspread.Worksheet:
    creds_file = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
    spreadsheet_name = os.getenv("SPREADSHEET_NAME", "seguimiento arbolado 2026")
    client = gspread.service_account(filename=creds_file)
    return client.open(spreadsheet_name).worksheet(SHEET_NAME)


def verificar_estructura(sheet=None, all_rows=None) -> list[str]:
    """Discrepancias de estructura ([] = OK). Se corre SIEMPRE, no sólo con 0 pendientes:
    sin la col T bien ubicada no se sabe qué filas son de este mes.

    Con su título en la fila 2 la col T está identificada y no se mira cuántos meses
    trae (recién archivado un mes puede venir casi vacía). Sin título, por contenido."""
    import _estructura
    sheet = sheet or get_sheet()
    problemas = list(_estructura.verificar_headers(sheet, HEADERS_ESPERADOS, FILA_HEADER))
    if all_rows is None:
        all_rows = sheet.get_all_values()
    header_t = all_rows[FILA_HEADER - 1][COL_T].strip() if len(all_rows) >= FILA_HEADER and COL_T < len(all_rows[FILA_HEADER - 1]) else ""
    titulo = _normalizar(header_t)
    if "mes" in titulo and "liquid" in titulo:
        return problemas
    if header_t and "liquid" not in titulo and "mes" not in titulo:
        problemas.append(
            f"col T: el título es '{header_t}' y este flujo la lee como MES DE "
            f"LIQUIDACIÓN — ¿se movió una columna?")
    valores = [r[COL_T].strip() for r in all_rows[FILA_PRIMER_DATO - 1:]
               if COL_T < len(r) and r[COL_T].strip()
               and _normalizar(r[COL_T]) not in COL_T_SIN_MES]
    if not valores:
        problemas.append("col T (mes de liquidación) vacía en todo el Sheet")
    else:
        meses = set(MESES_ES[1:])
        n_meses = sum(1 for v in valores if _normalizar(v) in meses)
        if n_meses / len(valores) < UMBRAL_MESES_COL_T:
            problemas.append(
                f"col T: sólo {n_meses} de {len(valores)} valores son nombres de mes — "
                f"no parece el mes de liquidación. ¿Se movió una columna?")
    return problemas


# ---------------------------------------------------------------------------
# Lectura y agrupado
# ---------------------------------------------------------------------------

def _fila_de(row: list[str], row_index: int) -> FilaSinAviso:
    def col(i: int) -> str:
        return row[i].strip() if i < len(row) else ""
    raw = col(COL_O)
    return FilaSinAviso(
        row_index=row_index,
        direccion=" ".join(col(COL_A).split()),
        estado=col(COL_E).upper(),
        condicion=condicion_canonica(_normalizar_condicion(raw)),
        condicion_raw=raw,
        especie=col(COL_Q),
        altura=col(COL_R),
        clave_poda=col(COL_U),
        clave_retiro=col(COL_V),
        mes=col(COL_T),
    )


def _candidata(row: list[str], meses: set[str]) -> bool:
    """Fila sin aviso, sin orden y de uno de los meses de liquidación objetivo."""
    def col(i: int) -> str:
        return row[i].strip() if i < len(row) else ""
    return (bool(col(COL_A))
            and not _parsear_avisos_col_b(col(COL_B))
            and not col(COL_C) and not col(COL_D)
            and _normalizar(col(COL_T)) in meses)


def _msg_mes_faltante(row: list[str], row_index: int) -> Optional[str]:
    """Aviso de la fila que está lista para cargar salvo por el mes (col T), o None.

    Sin esto quedaba afuera en silencio: las dos de 11 de Septiembre de 1888 1306
    estaban en INIC y aceptadas, sin mes, en todos los backups del 09 al 11/12/2026.
    """
    f = _fila_de(row, row_index)
    mes = _normalizar(f.mes)
    if mes in MESES_ES[1:] or mes in COL_T_SIN_MES:
        return None
    if not _candidata(row, {mes}):      # con aviso, con orden o sin dirección
        return None
    if f.estado != ESTADO_INIC or f.condicion not in COND_ABRE | COND_SUMA:
        return None
    que = (f"dice \"{f.mes}\", que no es un mes" if f.mes else "está vacía")
    from drive_client import letra
    return (f"{f.ident()}: la col {letra(COL_T)} (mes de liquidación) {que} — no se sabe en qué "
            f"mes va la orden, no se carga hasta que se complete")


def agrupar(all_rows: list[list[str]], meses) -> tuple[list[GrupoSinAviso], list[str]]:
    """Grupos a cargar + avisos para el informe (filas que no se pueden cargar).

    `meses`: un mes o varios (por defecto el flujo pasa el anterior y el en curso).
    Sin separar de la lectura para poder testearla sin tocar el Drive.
    """
    meses = {_normalizar(m) for m in ([meses] if isinstance(meses, str) else meses)}
    grupos: list[GrupoSinAviso] = []
    avisos: list[str] = []
    actual: Optional[GrupoSinAviso] = None

    for i in range(FILA_PRIMER_DATO - 1, len(all_rows)):
        row_index = i + 1
        row = all_rows[i]
        if not _candidata(row, meses):
            actual = None              # el bloque se corta en cualquier otra fila
            falta_mes = _msg_mes_faltante(row, row_index)
            if falta_mes:
                avisos.append(falta_mes)
            continue
        f = _fila_de(row, row_index)
        if actual is not None and _normalizar(f.mes) != _normalizar(actual.principal.mes):
            actual = None              # y en un cambio de mes: una orden lleva un solo mes

        if f.condicion in COND_ABRE:
            if f.estado != ESTADO_INIC:
                avisos.append(f"{f.ident()}: col O dice ACEPTADO pero la col E está en "
                              f"'{f.estado or 'vacía'}', no en INIC — no se carga")
                actual = None
                continue
            actual = GrupoSinAviso(filas=[f])
            grupos.append(actual)
            continue

        if f.condicion in COND_SUMA:
            if actual is None:
                avisos.append(
                    f"{f.ident()}: es {f.condicion_raw.lower()} pero no tiene una fila "
                    f"ACEPTADO sin cargar justo arriba — no se sabe a qué orden va, no se carga")
                continue
            if len(actual.filas) >= MAX_POSICIONES:
                avisos.append(
                    f"{f.ident()}: sería la 4ª posición de la orden de "
                    f"{actual.principal.direccion} y el máximo es 3 — no se carga")
                continue
            if f.estado not in ESTADOS_SUMA:
                avisos.append(f"{f.ident()}: col E en '{f.estado}' — no se suma a la orden")
                continue
            actual.filas.append(f)
            continue

        # Col O vacía o con otra redacción: corta el bloque, y las dos van al
        # informe de Guido. La vacía también (Jonathan, 04/12/2026: un dato que
        # falta se avisa solo, no se descarta callado — filas 667-670).
        if f.condicion_raw:
            avisos.append(f"{f.ident()}: la col O dice \"{f.condicion_raw}\", que no es "
                          f"aceptado ni segunda/tercera posición — no se carga")
        else:
            avisos.append(f"{f.ident()}: la col O (condición) está vacía — no se sabe si "
                          f"está aceptada o es 2ª/3ª posición, no se carga hasta que se complete")
        actual = None

    return _sin_claves_faltantes(grupos, avisos), avisos


def msg_claves_faltantes(f: FilaSinAviso, faltan: list[str], filas_caso: list[int]) -> str:
    """Texto del grupo que no se carga por una clave U/V vacía. Va al PDF de Guido:
    las claves las carga Ale, y desde el 26/11/2026 el robot no las inventa."""
    cols = " y ".join(f"col {c}" for c in faltan)
    varias = len(faltan) > 1
    que = "las claves" if varias else "la clave"
    vacia = "están vacías" if varias else "está vacía"
    return (f"{f.ident()}: {que} de la {cols} {vacia} ({f.condicion_raw or 'sin condición'}) "
            f"— no se carga la orden (filas {filas_caso}) hasta que se completen. "
            f"Hay que completar {que} en el Drive.")


def _sin_claves_faltantes(grupos: list[GrupoSinAviso], avisos: list[str]) -> list[GrupoSinAviso]:
    """Saca los grupos con alguna posición sin U o sin V (Guido, 26/11/2026).

    El grupo entero, igual que puntuales: la orden lleva todas las posiciones, y
    con la tabla vieja la 2ª/3ª salían con 'poda primer árbol' y la V por
    condición cuando va por altura.
    """
    quedan = []
    for g in grupos:
        malas = [(f, completar_claves(f.condicion, f.clave_poda, f.clave_retiro,
                                      completar_primera=True)[2])
                 for f in g.filas]
        malas = [(f, faltan) for f, faltan in malas if faltan]
        if not malas:
            quedan.append(g)
            continue
        filas_caso = [f.row_index for f in g.filas]
        for f, faltan in malas:
            avisos.append(msg_claves_faltantes(f, faltan, filas_caso))
    return quedan


def leer_grupos(mes: Optional[str] = None) -> tuple[list[GrupoSinAviso], list[str], list[str]]:
    """(grupos, avisos, problemas_de_estructura). Con problemas, grupos viene vacío."""
    meses = [_normalizar(mes)] if mes else meses_a_cargar()
    sheet = get_sheet()
    all_rows = sheet.get_all_values()
    problemas = verificar_estructura(sheet, all_rows)
    if problemas:
        return [], [], problemas
    logger.info(f"PUNTUALES SIN AVISO: mes de liquidación (col T) = {' y '.join(repr(m) for m in meses)}")
    grupos, avisos = agrupar(all_rows, meses)
    return grupos, avisos, []


# ---------------------------------------------------------------------------
# Escritura (por contenido)
# ---------------------------------------------------------------------------

def _localizar(all_rows: list[list[str]], f: FilaSinAviso, orden: str) -> Optional[int]:
    """Fila donde escribir: col A == dirección, col B sin aviso, col C vacía o ya con
    `orden`. Camino rápido por el row_index leído; si no, una sola candidata o nada."""
    objetivo = _normalizar(f.direccion)

    def encaja(r: list[str]) -> bool:
        def col(i: int) -> str:
            return r[i].strip() if i < len(r) else ""
        return (_normalizar(col(COL_A)) == objetivo
                and not _parsear_avisos_col_b(col(COL_B))
                and col(COL_C) in ("", orden))

    idx0 = f.row_index - 1
    if 0 <= idx0 < len(all_rows) and encaja(all_rows[idx0]):
        return f.row_index
    candidatas = [i + 1 for i, r in enumerate(all_rows) if encaja(r)]
    if len(candidatas) == 1:
        logger.warning(f"{f.ident()}: la fila se movió -> reubicada en la {candidatas[0]}")
        return candidatas[0]
    logger.error(f"{f.ident()}: no se pudo ubicar la fila con seguridad "
                 f"({len(candidatas)} candidatas) — NO se escribe")
    return None


def escribir(sheet: gspread.Worksheet, grupo: GrupoSinAviso, orden: str,
             arme: Optional[str], estado: Optional[str]) -> list[str]:
    """Escribe col C (+ col D y col E si vienen) en las filas del grupo. Relee para
    verificar. Devuelve las filas que NO quedaron escritas (para avisar)."""
    all_rows = sheet.get_all_values()
    fallidas = []
    for f in grupo.filas:
        row = _localizar(all_rows, f, orden)
        if row is None:
            fallidas.append(f.ident())
            continue
        updates = [{"range": f"C{row}", "values": [[orden]]}]
        if arme:
            updates.append({"range": f"D{row}", "values": [[arme]]})
        if estado:
            updates.append({"range": f"E{row}", "values": [[estado]]})
        sheet.batch_update(updates)
        logger.info(f"Drive (fila {row}, {f.direccion}): C={orden} D={arme or '-'} E={estado or '-'}")

    # Verificar releyendo: el OK del batch_update no es evidencia.
    releido = sheet.get_all_values()
    for f in grupo.filas:
        if f.ident() in fallidas:
            continue
        row = _localizar(releido, f, orden)
        r = releido[row - 1] if row else []
        ok = (row is not None and r[COL_C].strip() == orden
              and (not arme or (COL_D < len(r) and r[COL_D].strip() == arme)))
        if not ok:
            fallidas.append(f.ident())
            logger.error(f"{f.ident()}: al releer el Drive, la orden {orden} no quedó escrita")
    return fallidas
