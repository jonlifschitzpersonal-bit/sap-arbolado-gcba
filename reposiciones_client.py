"""
=============================================================================
FLUJO REPOSICIONES — NO MEZCLAR CON PLANTACIONES NI CON ACEPTAR PLANTACIONES
=============================================================================

Cliente del Drive para el flujo "REPOSICIONES" sobre la solapa PLANTACIONES del
Sheet "Seguimiento Arbolado 2026".

Es el TERCER flujo que lee esa misma solapa, y es SEPARADO de los otros dos:

  - `plantaciones_client.py`         ("Agrandar plantera") filtra por col L = hoy
  - `aceptar_plantaciones_client.py` ("Plantaciones")      filtra por col K = mes en curso
  - este                             ("Reposiciones")      filtra por col P = "reposicion realizada"

Es una CORRIDA ÚNICA: Guido (10/08/2026) pidió cargar el lote acumulado de
reposiciones ya ejecutadas a campo que nunca se pasaron a SAP — "es para hacerlo
una vez sola nada más, ya esto no se hace más". No tiene tarea programada.

Estructura de la solapa PLANTACIONES:

  Fila 1: banner azul (descartable)
  Fila 2: headers
  Fila 3: banner intermedio "DIRECCIONES LIQUIDADAS PARA REMPLAZAR" (descartable)
  Fila 4+: datos

Columnas usadas (SIEMPRE resueltas por nombre de header, nunca por posición):

  Direccion     — título de la orden
  Aviso         — sólo para logging y para el skip; el flujo no lo usa. El
                  camino es siempre IW31, nunca IW22, tenga aviso o no: la orden
                  de una reposición no nace del aviso, así que tampoco se
                  vinculan los avisos múltiples de una celda (01/09/2026)
  ARRE          — se LEE para la guarda anti-duplicado y es donde se ESCRIBE el
                  nº de ARME al terminar (ver la nota de abajo)
  ARME          — se LEE para la guarda anti-duplicado. NO se escribe.
  Estado SAP    — filtro (== INIC) y estado final (REOK)
  Observaciones — DRIVER del filtro (== "reposicion realizada")
  Especie       — para la Ampliación (ARB-DG → USR00)
  Clave modelo  — clave de la operación (AR-PEC1 / AR-PEC2 / AR-PEC3)

OJO con la columna donde se escribe: Guido pidió explícitamente que el nº de
ARME vaya a la col D ("este número lo pegamos en el Excel, en la columna D"),
aunque el header de esa columna diga `ARRE` y las 302 reposiciones ya cargadas a
mano tengan la ARRE en D y el ARME en E. Se le mostró esa evidencia el
10/08/2026 y ratificó la decisión. El nº de ARRE queda registrado en el log y en
el historial JSON de la corrida, que es su única constancia.

Al terminar OK: col D = nº de ARME, col F = "REOK".
"""

import os
import json
import logging
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

import gspread
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Estructura de la solapa
# ---------------------------------------------------------------------------

SHEET_NAME_PLANTACIONES = os.getenv("SHEET_NAME_PLANTACIONES", "PLANTACIONES")

FILA_HEADER = 2
FILA_PRIMER_DATO = 4

# Valor de la col Observaciones que marca una fila de este flujo. Se compara por
# IGUALDAD (normalizada), no por "contiene": la col tiene texto libre escrito por
# una persona y hay observaciones que hablan de reposiciones que NO hay que
# cargar ("ya fue realizado y liquidado", "realizada y marcado con otro ARME").
# Las filas que se le parecen pero no matchean se loguean para revisión manual.
OBSERVACION_REPOSICION = "REPOSICION REALIZADA"

# Observación que menciona una reposición para NEGARLA ("NO ES REPOSICION", "no
# es reposicion/ Sacar unos buxus..."): no se carga ni se lista para revisar.
NEGACION_REPOSICION = "NO ES REPOSICION"

# Col 'Estado' (la del relevamiento, no 'Estado SAP'): 'Planificado' quiere decir
# que el trabajo todavía no se hizo, así que no hay nada que corregir y no va al
# informe de Guido (Jonathan, 28/12/2026: eran 12 de los 64 casos). Sólo afecta al
# AVISO de las observaciones parecidas; lo que se carga no cambia. Es OPCIONAL,
# como la col A: sin ese encabezado se avisa todo, igual que antes.
HEADER_ESTADO_TRABAJO = "ESTADO"
TRABAJO_SIN_HACER = "PLANIFICADO"

# Estado de la col F que se procesa. Al 10/08/2026: 178 filas en INIC (el lote
# pendiente) y 358 ya en REOK (las que se cargaron a mano).
ESTADO_PROCESABLE = "INIC"

# Estado final que se escribe en col F al terminar. REOK es terminal para los
# TRES flujos que leen esta solapa, así que la fila no la vuelve a levantar ni
# una segunda corrida de reposiciones ni la corrida de las 16:15.
ESTADO_FINAL_REOK = "REOK"

# Col A (header 'n'): el número correlativo de la fila. La carga NO lo usa: sólo
# identifica en el log la fila que se saltea por no tener dirección, que va al PDF
# de Guido y no puede ir con el nº de fila solo (se corre cuando reordenan el
# Sheet). Es OPCIONAL a propósito: si el header no está, la corrida sigue igual y
# el aviso sale sin él — no es motivo para frenar una carga.
HEADER_NUMERO = "N"

# Duración fija de la operación (Guido 10/08/2026: "en duración va uno").
DURACION_OPER = "1"

# Memoria propia de órdenes ya creadas. Mismo patrón que `eevv_ordenes_por_pdf.json`
# (ver la regla de EEVV en CLAUDE.md), y hace falta por la misma razón: el Sheet
# solo NO alcanza como barrera anti-duplicado.
#
# El agujero concreto: si la ARRE se crea en SAP pero después falla el IW36, no
# se escribe nada en el Drive (escribir un ARME que no existe sería peor). La
# fila queda en INIC con la col D vacía, o sea idéntica a una sin procesar, y la
# corrida siguiente la volvería a cargar creando una ARRE duplicada — que se
# liquida y se paga. Este registro se escribe apenas SAP devuelve el nº de ARRE,
# antes de tocar el Drive, y el filtro de lectura lo consulta.
REGISTRO_ORDENES = Path("reposiciones_ordenes.json")


class ColumnasError(Exception):
    """La solapa PLANTACIONES no tiene las columnas esperadas (cambió la estructura)."""


@dataclass
class ColsRepo:
    """Índices 0-based de cada campo lógico, resueltos por header."""
    direccion: int
    aviso: int
    arre: int
    arme: int
    estado: int
    observaciones: int
    especie: int
    clave: int


# ---------------------------------------------------------------------------
# Resolución de columnas POR HEADER
#
# Regla del proyecto: al Drive le insertan y reordenan columnas sin avisar. Leer
# por posición fija costó 24 fallos de 24 en plantaciones (17/07/2026). El
# mecanismo es el de `plantaciones_client.resolver_columnas`, con dos reglas de
# desambiguación propias porque en esta solapa hay headers REPETIDOS.
# ---------------------------------------------------------------------------

def _norm_header(s) -> str:
    """Normaliza un header: sin tildes/grados, MAYÚS, colapsa espacios y '\\n'."""
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace("°", "").replace("º", "")
    return " ".join(s.upper().split())


def col_letra(idx0: int) -> str:
    """0 -> 'A', 3 -> 'D', 27 -> 'AB'."""
    s, n = "", idx0 + 1
    while n > 0:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


# Headers únicos en la solapa: match directo de nombre normalizado -> campo.
_HEADERS_DIRECTOS = {
    "DIRECCION":  "direccion",
    "AVISO":      "aviso",
    "ARRE":       "arre",
    "ARME":       "arme",
    "ESTADO SAP": "estado",   # el header real trae '\n': 'Estado \nSAP'
    "ESPECIE":    "especie",
}

# Headers de cantidad que "posean" una Clave Modelo a su derecha. La clave que
# busca este flujo es justamente la que NO pertenece a ninguno de estos pares.
_HEADERS_CANTIDAD = {"CANT", "CANTIDAD"}


def _resolver_observaciones(header: list[str], idx_especie: int) -> int:
    """
    'Observaciones' aparece DOS veces en la solapa (al 10/08/2026: col P y col
    AI). La que le importa a este flujo es la de la zona de gestión —a la
    izquierda de 'Especie'—; la otra vive al final, en el bloque del formulario
    de campo (FOTO PLANILLA / IMAGEN / realizado / Observaciones / ...).

    Se elige por posición RELATIVA a 'Especie', no por número de columna, así que
    sigue funcionando si insertan columnas en el medio.
    """
    candidatas = [i for i, h in enumerate(header) if _norm_header(h) == "OBSERVACIONES"]
    if not candidatas:
        raise ColumnasError("no encontré ninguna columna 'Observaciones'")

    a_la_izquierda = [i for i in candidatas if i < idx_especie]
    if len(a_la_izquierda) == 1:
        return a_la_izquierda[0]

    if not a_la_izquierda:
        raise ColumnasError(
            "las {} columna(s) 'Observaciones' ({}) están todas a la derecha de "
            "'Especie' ({}) — se esperaba una a la izquierda".format(
                len(candidatas),
                ", ".join(col_letra(i) for i in candidatas),
                col_letra(idx_especie),
            )
        )

    raise ColumnasError(
        "hay {} columnas 'Observaciones' a la izquierda de 'Especie' ({}) y no "
        "puedo decidir cuál es la buena".format(
            len(a_la_izquierda), ", ".join(col_letra(i) for i in a_la_izquierda)
        )
    )


def _resolver_clave(header: list[str]) -> int:
    """
    'Clave Modelo' aparece TRES veces en la solapa (al 10/08/2026: col V, Z y
    AC). Dos de ellas son la pareja de una cantidad ('Cant' → Z, 'Cantidad' →
    AC) y las usa el flujo de agrandar plantera. La de este flujo es la suelta,
    la que NO tiene una cantidad inmediatamente a su izquierda — la que Guido
    llamó "la columna ve corta".
    """
    candidatas = [i for i, h in enumerate(header) if _norm_header(h) == "CLAVE MODELO"]
    if not candidatas:
        raise ColumnasError("no encontré ninguna columna 'Clave Modelo'")

    sueltas = [
        i for i in candidatas
        if not (i > 0 and _norm_header(header[i - 1]) in _HEADERS_CANTIDAD)
    ]
    if len(sueltas) == 1:
        return sueltas[0]

    if not sueltas:
        raise ColumnasError(
            "las {} columnas 'Clave Modelo' ({}) tienen todas una cantidad a la "
            "izquierda — ninguna es la clave suelta de reposiciones".format(
                len(candidatas), ", ".join(col_letra(i) for i in candidatas)
            )
        )

    raise ColumnasError(
        "hay {} columnas 'Clave Modelo' sin cantidad a la izquierda ({}) y no "
        "puedo decidir cuál es la buena".format(
            len(sueltas), ", ".join(col_letra(i) for i in sueltas)
        )
    )


def resolver_columnas(header: list[str]) -> ColsRepo:
    """
    Mapea los headers de la fila `FILA_HEADER` a los índices lógicos (0-based).
    Revienta con ColumnasError si falta alguno o si no se puede desambiguar un
    header repetido. NUNCA adivina por posición.
    """
    norm_a_idx: dict[str, int] = {}
    for i, h in enumerate(header):
        norm_a_idx.setdefault(_norm_header(h), i)   # primera ocurrencia gana

    idx: dict[str, int] = {}
    faltan: list[str] = []

    for hnorm, campo in _HEADERS_DIRECTOS.items():
        col = norm_a_idx.get(hnorm)
        if col is None:
            faltan.append(f"{campo} (header esperado: '{hnorm}')")
        else:
            idx[campo] = col

    # Las dos repetidas necesitan a 'Especie' ya resuelta como punto de anclaje.
    if "especie" in idx:
        for campo, resolver in (
            ("observaciones", lambda: _resolver_observaciones(header, idx["especie"])),
            ("clave", lambda: _resolver_clave(header)),
        ):
            try:
                idx[campo] = resolver()
            except ColumnasError as e:
                faltan.append(f"{campo}: {e}")

    if faltan:
        raise ColumnasError(
            "No pude resolver estas columnas en la solapa PLANTACIONES "
            "(¿cambió la estructura del Sheet?): " + "; ".join(faltan)
        )
    return ColsRepo(**idx)


def verificar_estructura(sheet) -> list[str]:
    """Devuelve discrepancias de headers ([] = estructura OK). Ver _estructura."""
    header = sheet.row_values(FILA_HEADER)
    try:
        resolver_columnas(header)
        return []
    except ColumnasError as e:
        return [str(e)]


# ---------------------------------------------------------------------------
# Tipo de fila
# ---------------------------------------------------------------------------

@dataclass
class FilaReposicion:
    """Una fila procesable del flujo REPOSICIONES (solapa PLANTACIONES)."""
    row_index: int          # fila real en la hoja (base 1)
    direccion: str          # título de la orden
    aviso: str              # sólo informativo: el camino es IW31, no IW22
    especie: str            # para la Ampliación (USR00)
    clave: str              # clave de la operación (AR-PEC1/2/3)
    observaciones: str      # crudo, para logging
    col_destino_letra: str  # letra donde se escribe el nº de ARME (col de 'ARRE')
    col_estado_letra: str   # letra de 'Estado SAP'

    def etiqueta(self) -> str:
        """
        Identidad legible del caso. Va en TODO mensaje que lea una persona: para
        cuando alguien abra el log, esa fila puede ser otra (regla del proyecto).
        """
        return f"'{self.direccion}' (fila {self.row_index})"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _normalizar(texto: str) -> str:
    """Quita tildes, MAYÚS, colapsa espacios — para comparar valores de celda."""
    if not texto:
        return ""
    nfkd = unicodedata.normalize("NFKD", texto)
    sin_tildes = "".join(c for c in nfkd if not unicodedata.combining(c))
    return " ".join(sin_tildes.upper().split())


def _es_reposicion(observaciones: str) -> bool:
    return _normalizar(observaciones) == OBSERVACION_REPOSICION


def _es_procesable(estado: str) -> bool:
    return _normalizar(estado) == ESTADO_PROCESABLE


def _clave_valida(clave: str) -> bool:
    """False si la clave está vacía o es un error de fórmula (#N/A, #REF!...)."""
    c = clave.strip()
    return bool(c) and not c.startswith("#")


# ---------------------------------------------------------------------------
# Memoria propia de órdenes ya creadas (barrera anti-duplicado)
# ---------------------------------------------------------------------------

def cargar_registro() -> dict:
    """Devuelve el registro local {direccion_normalizada: {...}}. {} si no existe."""
    if not REGISTRO_ORDENES.exists():
        return {}
    try:
        with open(REGISTRO_ORDENES, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        # Un registro ilegible NO puede pasar por "no hay nada cargado": eso
        # habilitaría justo el duplicado que este archivo existe para evitar.
        raise RuntimeError(
            f"No se pudo leer {REGISTRO_ORDENES} ({e}). Es la barrera "
            f"anti-duplicado del flujo: arreglarlo antes de correr nada."
        ) from e


def registrar_orden(fila: "FilaReposicion", arre: str = "", arme: str = "") -> None:
    """
    Anota (o completa) la orden de una fila en el registro local. Se llama
    APENAS SAP devuelve el nº de ARRE, antes de tocar el Drive.
    """
    registro = cargar_registro()
    clave = _normalizar(fila.direccion)
    entrada = registro.get(clave, {})
    if arre and entrada.get("arre") and entrada["arre"] != arre:
        # Reposición nueva sobre una dirección que ya tuvo una: la orden vieja se
        # archiva entera. Mezclar la ARRE nueva con el ARME viejo haría parecer
        # completa una orden a la que todavía le falta el IW36.
        anteriores = entrada.pop("anteriores", [])
        anteriores.append({k: entrada[k] for k in ("fila", "actualizado", "arre", "arme") if k in entrada})
        entrada = {"anteriores": anteriores}
    entrada.update({
        "direccion": fila.direccion,
        "fila": fila.row_index,
        "actualizado": datetime.now().isoformat(timespec="seconds"),
    })
    if arre:
        entrada["arre"] = arre
    if arme:
        entrada["arme"] = arme
    registro[clave] = entrada
    with open(REGISTRO_ORDENES, "w", encoding="utf-8") as f:
        json.dump(registro, f, ensure_ascii=False, indent=2)
    logger.info(
        f"Registro local actualizado — {fila.etiqueta()}: "
        f"ARRE={entrada.get('arre', '')} ARME={entrada.get('arme', '')}"
    )


def _get_sheet() -> gspread.Worksheet:
    creds_file = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
    spreadsheet_name = os.getenv("SPREADSHEET_NAME", "Seguimiento Arbolado 2026")
    client = gspread.service_account(filename=creds_file)
    spreadsheet = client.open(spreadsheet_name)
    return spreadsheet.worksheet(SHEET_NAME_PLANTACIONES)


def get_sheet_instance() -> gspread.Worksheet:
    return _get_sheet()


# ---------------------------------------------------------------------------
# Lectura
# ---------------------------------------------------------------------------

def leer_filas_pendientes(dry_run: bool = False) -> list[FilaReposicion]:
    """
    Lee la solapa PLANTACIONES y devuelve las filas a cargar:

        col Observaciones == "reposicion realizada"  (normalizado, igualdad)
        AND col Estado SAP == "INIC"
        AND col Direccion no vacía
        AND col ARRE y col ARME vacías          <-- guarda anti-duplicado (Sheet)
        AND la dirección no está en el registro <-- guarda anti-duplicado (local)
            (salvo que esa orden, completa, ya esté anotada en OTRA fila: es
             una reposición nueva en la misma dirección y se carga)
        AND col Clave modelo válida

    Todo lo que se descarta por las últimas cuatro condiciones se LOGUEA con la
    dirección: son filas que alguien tiene que mirar, no ruido.
    """
    registro = cargar_registro()

    sheet = _get_sheet()
    all_rows = sheet.get_all_values()

    header = all_rows[FILA_HEADER - 1] if len(all_rows) >= FILA_HEADER else []
    cols = resolver_columnas(header)

    logger.info(
        "REPOSICIONES columnas resueltas: direccion={} aviso={} ARRE(destino)={} "
        "ARME={} estado={} observaciones={} especie={} clave={}".format(
            col_letra(cols.direccion), col_letra(cols.aviso), col_letra(cols.arre),
            col_letra(cols.arme), col_letra(cols.estado),
            col_letra(cols.observaciones), col_letra(cols.especie),
            col_letra(cols.clave),
        )
    )

    data_rows = all_rows[FILA_PRIMER_DATO - 1:]
    idx_numero = next(
        (i for i, h in enumerate(header) if _norm_header(h) == HEADER_NUMERO), None)
    idx_trabajo = next(
        (i for i, h in enumerate(header) if _norm_header(h) == HEADER_ESTADO_TRABAJO), None)

    # Nº de orden anotado (col ARRE o ARME) -> filas donde aparece.
    filas_por_orden: dict[str, set[int]] = {}
    for i, row in enumerate(data_rows):
        for idx in (cols.arre, cols.arme):
            nro = row[idx].strip() if idx < len(row) else ""
            if nro:
                filas_por_orden.setdefault(nro, set()).add(FILA_PRIMER_DATO + i)

    def _orden_anotada_en_otra_fila(previa: dict, row_index: int) -> Optional[int]:
        """Fila (≠ row_index) donde ya figura la orden COMPLETA del registro, o None."""
        arre = str(previa.get("arre", "")).strip()
        arme = str(previa.get("arme", "")).strip()
        if not (arre and arme):
            # Sin ARME el IW36 falló: es justo el agujero que cubre el registro.
            return None
        otras = (filas_por_orden.get(arre, set()) | filas_por_orden.get(arme, set())) - {row_index}
        return min(otras) if otras else None

    resultado: list[FilaReposicion] = []
    con_orden: list[str] = []
    ya_cargadas: list[str] = []
    nuevas_de_direccion_repetida: list[str] = []
    sin_clave: list[str] = []
    parecidas: list[str] = []

    for i, row in enumerate(data_rows):
        row_index = FILA_PRIMER_DATO + i

        def col(idx: int) -> str:
            return row[idx].strip() if idx < len(row) else ""

        estado = col(cols.estado)
        observaciones = col(cols.observaciones)
        direccion = col(cols.direccion)

        if not _es_procesable(estado):
            continue

        if not _es_reposicion(observaciones):
            # Filas que hablan de una reposición pero no son el valor exacto: NO
            # se cargan solas. Van al PDF de Guido para que diga si la reposición
            # ya se hizo (Jonathan, 04/12/2026): hasta entonces eran INFO y no
            # las veía nadie. Sin dirección se identifican por el nº de la col A.
            # "NO ES REPOSICION" ya es la respuesta de Ale: no se pregunta (5
            # filas así el 04/12/2026, que si no iban al PDF todas las semanas).
            obs_norm = _normalizar(observaciones)
            if "REPOSICION" in obs_norm and NEGACION_REPOSICION not in obs_norm:
                nro = col(idx_numero) if idx_numero is not None else ""
                extra = f", nro {nro}" if not direccion and nro else ""
                obs = " ".join(observaciones.split())
                trabajo = _normalizar(col(idx_trabajo)) if idx_trabajo is not None else ""
                if trabajo == TRABAJO_SIN_HACER or col(cols.arre) or col(cols.arme):
                    # Sin hacer, o ya con orden (Nicaragua 5117, cargada por
                    # puntuales): no falta corregir nada.
                    logger.info(f"Reposición que no se informa — '{direccion}' (fila "
                                f"{row_index}{extra}): Estado '{col(idx_trabajo) if idx_trabajo is not None else ''}', "
                                f"ARRE '{col(cols.arre)}', ARME '{col(cols.arme)}'")
                    continue
                parecidas.append(f"'{direccion}' (fila {row_index}{extra}): '{obs}'")
            continue

        if not direccion:
            # Sin dirección no hay con qué identificar el caso: se suma el nº de
            # la col A y el aviso, si los tiene ("nro" en ASCII: los logs del
            # .bat rompen la °). `incidencias.py` lo traduce para el PDF.
            datos = []
            if idx_numero is not None and col(idx_numero):
                datos.append(f"nro {col(idx_numero)}")
            if col(cols.aviso):
                datos.append(f"aviso {' '.join(col(cols.aviso).split())}")
            quien = f" ({', '.join(datos)})" if datos else ""
            logger.warning(
                f"Fila {row_index}{quien}: matchea el filtro de reposiciones pero la "
                f"columna Direccion está vacía — se omite"
            )
            continue

        # Guarda anti-duplicado: si ya hay una orden anotada, esta fila NO se
        # vuelve a cargar. Una orden de más se liquida y se paga.
        arre_actual = col(cols.arre)
        arme_actual = col(cols.arme)
        if arre_actual or arme_actual:
            con_orden.append(
                f"'{direccion}' (fila {row_index}): ARRE='{arre_actual}' ARME='{arme_actual}'"
            )
            continue

        # Segunda barrera: el Sheet puede no tener nada anotado porque la corrida
        # anterior creó la orden y se cayó antes de escribir. El registro local
        # sí se acuerda.
        #
        # Excepción: la misma dirección vuelve a entrar como reposición NUEVA
        # (otro árbol, otra fecha de plantación) en otra fila. Se reconoce porque
        # la orden del registro está completa (ARRE + ARME) y ya está anotada en
        # OTRA fila del Sheet: esa orden es de aquella fila, no de ésta, y a ésta
        # le corresponden ARRE y ARME propios. Caso que lo originó: Darwin 1601
        # LA1/LA4 y Céspedes 2280 (órdenes del 10/08, recargadas en ago/sep 2026).
        previa = registro.get(_normalizar(direccion))
        fila_de_la_previa = _orden_anotada_en_otra_fila(previa, row_index) if previa else None
        if fila_de_la_previa:
            nuevas_de_direccion_repetida.append(
                f"'{direccion}' (fila {row_index}): la orden anterior "
                f"(ARRE={previa['arre']} ARME={previa['arme']}) ya está anotada "
                f"en la fila {fila_de_la_previa}"
            )
            previa = None
        if previa:
            ya_cargadas.append(
                f"'{direccion}' (fila {row_index}): ya se le creó "
                f"ARRE={previa.get('arre', '?')} ARME={previa.get('arme', '(no llegó a crearse)')} "
                f"el {previa.get('actualizado', '?')}"
            )
            continue

        clave = col(cols.clave)
        if not _clave_valida(clave):
            sin_clave.append(f"'{direccion}' (fila {row_index}): clave='{clave}'")
            continue

        resultado.append(
            FilaReposicion(
                row_index=row_index,
                direccion=direccion,
                aviso=col(cols.aviso),
                especie=col(cols.especie),
                clave=clave,
                observaciones=observaciones,
                col_destino_letra=col_letra(cols.arre),
                col_estado_letra=col_letra(cols.estado),
            )
        )

    if con_orden:
        logger.warning(
            f"{len(con_orden)} fila(s) de reposición ya tienen orden anotada — "
            f"NO se cargan (evita duplicar una orden que se liquida y se paga):"
        )
        for txt in con_orden:
            logger.warning(f"  {txt}")

    if ya_cargadas:
        logger.warning(
            f"{len(ya_cargadas)} fila(s) ya tienen orden creada según el registro "
            f"local ({REGISTRO_ORDENES}) aunque el Sheet esté vacío — NO se "
            f"vuelven a cargar. Hay que completarlas a mano en el Drive:"
        )
        for txt in ya_cargadas:
            logger.warning(f"  {txt}")

    if nuevas_de_direccion_repetida:
        logger.info(
            f"{len(nuevas_de_direccion_repetida)} fila(s) repiten una dirección que "
            f"ya tuvo reposición, pero esa orden está anotada en otra fila — se "
            f"cargan como reposición nueva (ARRE y ARME propios):"
        )
        for txt in nuevas_de_direccion_repetida:
            logger.info(f"  {txt}")

    if sin_clave:
        logger.warning(
            f"{len(sin_clave)} fila(s) de reposición sin clave modelo válida — "
            f"se omiten (completar en el Drive):"
        )
        for txt in sin_clave:
            logger.warning(f"  {txt}")

    if parecidas:
        # WARNING y no INFO: es lo que lleva cada renglón al PDF de Guido
        # (`incidencias.py` lo traduce; el título está en su LISTA_BLANCA).
        logger.warning(
            f"{len(parecidas)} fila(s) en INIC mencionan una reposición pero la "
            f"observación no es exactamente '{OBSERVACION_REPOSICION}' — quedan "
            f"fuera del lote, revisar a mano:"
        )
        for txt in parecidas:
            logger.warning(f"  {txt}")

    logger.info(f"REPOSICIONES: {len(resultado)} fila(s) pendiente(s) para cargar")

    if dry_run:
        for f in resultado:
            logger.info(
                f"  {f.etiqueta()} | clave={f.clave} | especie='{f.especie}' | "
                f"aviso='{f.aviso}'"
            )
    return resultado


# ---------------------------------------------------------------------------
# Escritura (defensiva — por contenido, nunca por nº de fila a ciegas)
# ---------------------------------------------------------------------------

def _localizar_fila_para_escribir(
    sheet: gspread.Worksheet, fila: FilaReposicion
) -> tuple[Optional[int], Optional[ColsRepo]]:
    """
    Defensa contra desfase de filas: si alguien edita el Sheet mientras corre el
    agente, el `row_index` leído al inicio queda viejo y escribir por número de
    fila cae en una fila vecina equivocada.

    La identidad estable acá es la DIRECCIÓN (ninguna de las 178 filas del lote
    la repite, verificado 10/08/2026). Estrategia:
      - Camino rápido: si la dirección del `row_index` cacheado sigue siendo la
        esperada, se usa ese índice.
      - Desfase: reubica por (dirección == esperada AND estado INIC AND
        observaciones == reposición realizada). Si hay exactamente una, la usa.
      - Ambigüedad (0 o >1): devuelve (None, ...) → el caller NO escribe y avisa.

    Devuelve también las columnas RECIÉN resueltas: si además de mover filas
    movieron columnas, las letras que se calcularon al leer ya no sirven y hay
    que escribir con éstas.
    """
    all_rows = sheet.get_all_values()
    header = all_rows[FILA_HEADER - 1] if len(all_rows) >= FILA_HEADER else []
    cols = resolver_columnas(header)

    idx0 = fila.row_index - 1
    objetivo = _normalizar(fila.direccion)

    def celda(row: list[str], idx: int) -> str:
        return row[idx].strip() if idx < len(row) else ""

    if 0 <= idx0 < len(all_rows):
        if _normalizar(celda(all_rows[idx0], cols.direccion)) == objetivo:
            return fila.row_index, cols

    logger.warning(
        f"Desfase de filas detectado para {fila.etiqueta()}: la dirección del "
        f"row_index cacheado no coincide. Reubicando por dirección + estado + "
        f"observaciones."
    )
    candidatas = [
        i + 1
        for i, r in enumerate(all_rows)
        if _normalizar(celda(r, cols.direccion)) == objetivo
        and _es_procesable(celda(r, cols.estado))
        and _es_reposicion(celda(r, cols.observaciones))
    ]
    if len(candidatas) == 1:
        logger.warning(f"{fila.etiqueta()}: reubicado a fila {candidatas[0]}.")
        return candidatas[0], cols

    logger.error(
        f"{fila.etiqueta()}: NO se pudo reubicar con seguridad (encontré "
        f"{len(candidatas)} fila(s) candidatas). NO se escribe en el Sheet para "
        f"no corromper filas vecinas — revisar a mano."
    )
    return None, cols


def escribir_resultado(
    sheet: Optional[gspread.Worksheet],
    fila: FilaReposicion,
    numero_arme: str,
    estado_final: str = ESTADO_FINAL_REOK,
    dry_run: bool = False,
) -> None:
    """
    Anota el resultado de la fila:

      - `numero_arme` → columna 'ARRE' (col D)   [decisión de Guido 10/08/2026;
        ver la nota del docstring del módulo: el header dice ARRE pero lo que va
        ahí es el nº de ARME, y la col 'ARME' queda vacía a propósito]
      - `estado_final` → columna 'Estado SAP' (col F), REOK

    Antes de escribir reubica la fila por contenido para no pisar una vecina.
    """
    if dry_run:
        logger.info(
            f"[DRY-RUN] {fila.etiqueta()}: "
            f"{fila.col_destino_letra}={numero_arme} | {fila.col_estado_letra}={estado_final}"
        )
        return

    if sheet is None:
        sheet = _get_sheet()

    row, cols = _localizar_fila_para_escribir(sheet, fila)
    if row is None:
        raise RuntimeError(
            f"No se pudo ubicar con seguridad la fila de {fila.etiqueta()}. "
            f"El ARME {numero_arme} se creó en SAP pero NO se anotó en el Drive "
            f"— escribirlo a mano."
        )

    # Letras recién resueltas, no las que se calcularon al leer: si movieron
    # columnas durante la corrida, aquéllas apuntan a otro lado.
    destino_letra = col_letra(cols.arre)
    estado_letra = col_letra(cols.estado)
    if (destino_letra, estado_letra) != (fila.col_destino_letra, fila.col_estado_letra):
        logger.warning(
            f"{fila.etiqueta()}: las columnas se movieron durante la corrida "
            f"(destino {fila.col_destino_letra}->{destino_letra}, "
            f"estado {fila.col_estado_letra}->{estado_letra}). Se escribe en las nuevas."
        )

    destino = f"{destino_letra}{row}"
    updates = [
        {"range": destino, "values": [[numero_arme]]},
        {"range": f"{estado_letra}{row}", "values": [[estado_final]]},
    ]
    sheet.batch_update(updates)

    try:
        sheet.format(destino, {"textFormat": {"bold": True}})
    except Exception as e:
        logger.warning(f"No se pudo aplicar formato bold en {destino}: {e}")

    logger.info(
        f"Drive actualizado — {fila.etiqueta()}: {destino}={numero_arme} "
        f"{estado_letra}{row}={estado_final}"
    )
