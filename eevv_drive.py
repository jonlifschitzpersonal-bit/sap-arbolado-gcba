"""
=============================================================================
FLUJO EEVV (Espacios Verdes ARBOLADO) — NO MEZCLAR CON OTROS FLUJOS
=============================================================================

Cliente del Drive para la solapa EEVV del sheet "Seguimiento Arbolado 2026".

Este módulo es exclusivo del flujo EEVV (presupuestos de Mantelectric sobre
arbolado dentro de espacios verdes). NO se usa para puntuales, plantaciones,
cancelación de denegados ni para el proyecto "espacios verdes" stand-alone.
Cuando el usuario pida "corrida de arbolado eevv" se usa este archivo +
`main_eevv.py`.

Estructura de la solapa EEVV (confirmada con get_all_values 07/06/2026):

  Fila 1: headers (FECHA DE CARGA / ESPACIO / REFERENCIA / INTERVENCION /
                   ESPECIE / ... / LINK PRESUPUESTO MANTELECTRIC / MONTO /
                   ok ale / aprobacion sharon / ESTADO / FECHA DE APROBACION /
                   ... / ORDEN SAP / Mes de Liquidacion / ...)
  Fila 2+: datos

Columnas usadas por el flujo:
  B  (idx 1)  ESPACIO                       — referencia legible (no se usa para SAP)
  K  (idx 10) PRESUPUESTO MANTELECTRIC      — nº de presupuesto (clave de agrupación)
  L  (idx 11) LINK PRESUPUESTO MANTELECTRIC — URL al PDF en Drive
  P  (idx 15) ESTADO                        — driver del filtro
  T  (idx 19) ORDEN SAP                     — destino del número (Y solo escribir si vacío)

Filtro de procesamiento:
  col P (ESTADO) normalizada ∈ {"pendiente de ejecucion", "realizado"}
  AND col T (ORDEN SAP) vacía
  AND col L (LINK PRESUPUESTO) no vacía

Agrupación (Guido 11/06/2026): las filas con el MISMO nº de presupuesto (col K)
son UNA sola orden — el presupuesto suele venir dividido en varias filas/ítems del
mismo PDF. `FilaEEVV.cluster_key()` agrupa por presupuesto (o por file_id del PDF
si la col K está vacía); `main_eevv.py` procesa una fila representante por grupo y
escribe el mismo nº de orden en todas las filas del grupo.
"""

from __future__ import annotations

import json
import os
import re
import logging
import unicodedata
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Optional

import gspread
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Registro local de órdenes por PDF — memoria propia, independiente del Sheet
# ---------------------------------------------------------------------------
# Hasta el 07/08/2026 la ÚNICA memoria de "este preciario ya se cargó" era el nº
# de orden escrito en la col T del Sheet. Ese Sheet es la hoja de respuestas de
# un Form: se reordena solo, pierde filas y lo edita gente todos los días. Que
# la celda desaparezca es esperable; que eso alcance para crear una orden de más
# en producción es un defecto nuestro.
#
# Pasó exactamente eso: la orden 4707449 se cargó el 30/07 y su nº quedó en las
# filas 83 y 85. El 04/08 vaciaron la col T de la 85, el 07/08 ya no estaba la
# 83, y sin ancla el flujo cargó de nuevo el mismo PDF como IW36 4709802.
# Verificado por IW33 el 08/08: las dos órdenes vivas, la original en ACEP.
#
# Este archivo es una memoria que no depende de que nadie mantenga una celda.
RUTA_REGISTRO_ORDENES = Path(__file__).resolve().parent / "eevv_ordenes_por_pdf.json"


def cargar_registro_ordenes(ruta: Path | None = None) -> dict:
    """Devuelve {file_id: {iw31, iw36, fecha, filas}}. {} si no existe o está roto.

    Nunca lanza: un registro ilegible no puede frenar la corrida, sólo deja al
    flujo sin esta memoria extra (que es lo que había antes de existir).
    """
    ruta = ruta or RUTA_REGISTRO_ORDENES
    try:
        if not ruta.exists():
            return {}
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        return datos if isinstance(datos, dict) else {}
    except Exception as e:
        logger.warning(f"No pude leer el registro de órdenes {ruta.name}: {e}")
        return {}


def msg_duplicado_registro(file_id: str, anotada: dict, row_index: int,
                           presupuesto: str) -> str:
    """Arma el WARNING de "este PDF ya tenía orden y el Sheet se olvidó".

    Vive en una función y no inline para que el test de clasificación de
    `_alertas` pueda pedir el texto EXACTO en vez de copiarlo a mano: si cambia
    la redacción, el patrón de `incidencias.py` tiene que seguir matcheando, y
    con una copia pegada eso se descubre recién en producción.

    El prefijo `DUPLICADO: el PDF` es el token que lo manda a Telegram y no al
    PDF de Guido — no tocarlo sin actualizar `PATRONES_TECNICOS`.
    """
    return (
        f"DUPLICADO: el PDF {file_id} ya tenia orden "
        f"{anotada.get('iw36', '?')} ({anotada.get('fecha', 'fecha ?')}, "
        f"filas {anotada.get('filas', [])}) segun el registro local, y la "
        f"fila {row_index} (ppto={presupuesto!r}) lo vuelve a traer — "
        f"NO se carga. En el Sheet ya no queda ninguna fila con ese nº. "
        f"Si la carga tiene que rehacerse igual (por ejemplo porque la "
        f"orden se anuló en SAP), destrabarlo con: "
        f"py _seed_eevv_ordenes.py --olvidar {file_id}"
    )


def fusionar_clusters_por_pdf(clusters):
    """Junta los grupos de filas que apuntan al MISMO PDF.

    `cluster_key()` agrupa por nº de presupuesto cuando la col K trae dígitos y
    por file_id cuando no. Dos filas del mismo preciario caen entonces en claves
    distintas si a una le pusieron texto de trámite en la col K, y el flujo las
    trata como dos órdenes.

    Pasó el 07/08/2026: la fila 4 (col K = 'PRESUPUESTANDO') quedó como
    `file:1ApD…` y la fila 78 (col K = '20,041') como `ppto:20,041`, siendo el
    mismo PDF. Se procesaron como dos presupuestos en la misma corrida; se
    crearon dos órdenes en vez de una porque la primera falló por un timeout de
    SAP — si no, salían las dos.

    La guarda del registro local NO cubre esto: dentro de una misma corrida
    todavía no hay ninguna orden anotada para ese PDF.

    Función pura: no toca el Sheet ni el disco.
    """
    from collections import OrderedDict

    por_pdf: dict[str, str] = {}      # file_id -> clave del cluster que lo tomó
    fusionados = OrderedDict()
    for key, grupo in clusters.items():
        fids = {f.file_id() for f in grupo if f.file_id()}
        destino = next((por_pdf[fid] for fid in sorted(fids) if fid in por_pdf), None)
        if destino is None:
            fusionados[key] = list(grupo)
            for fid in fids:
                por_pdf[fid] = key
            continue
        logger.warning(
            f"Los presupuestos {key!r} y {destino!r} apuntan al MISMO PDF "
            f"({sorted(fids)}): se fusionan en uno solo para no crear dos "
            f"órdenes del mismo preciario. Filas "
            f"{[f.row_index for f in fusionados[destino]]} + "
            f"{[f.row_index for f in grupo]}."
        )
        fusionados[destino].extend(grupo)
        for fid in fids:
            por_pdf.setdefault(fid, destino)
    return fusionados


def filtrar_ya_cargados(filas: list, orden_por_file_id: dict,
                        registro: dict) -> list:
    """Saca de `filas` las que traen un PDF que ya generó una orden.

    Función pura (no toca el Sheet ni el disco) para poder probar la decisión:
    es la única barrera entre "el Sheet perdió una celda" y "hay una orden de
    más facturable en SAP".

    Dos fuentes, y el mensaje que emite cada una NO es intercambiable:

    * `orden_por_file_id` — el Sheet todavía tiene el nº en otra fila. Es una
      fila trabada: la destraba Ale copiando el nº a col T. Va al PDF de Guido.
    * `registro` — el Sheet ya no tiene ninguna fila con ese nº y lo único que
      lo recuerda somos nosotros. Eso es falla nuestra: va por Telegram, con el
      prefijo `DUPLICADO: el PDF`.

    El Sheet tiene prioridad porque su dato es más rico (trae las filas reales
    de hoy, no las del día de la carga).
    """
    procesables = []
    for f in filas:
        fid = f.file_id()
        ya = orden_por_file_id.get(fid) if fid else None
        if ya:
            orden, filas_origen = ya
            logger.warning(
                f"Fila {f.row_index} (ppto={f.presupuesto!r}): su PDF ya fue "
                f"cargado como orden {orden} por la(s) fila(s) {filas_origen} — "
                f"se OMITE para no duplicar la orden en SAP. Revisar con "
                f"Guido/Ale si corresponde copiarle el nº a col T."
            )
            continue

        anotada = registro.get(fid) if fid else None
        if anotada:
            # El Sheet ya no lo dice, pero nosotros lo cargamos. Este es el caso
            # del 07/08/2026, el que creó la orden de más (IW36 4709802).
            logger.warning(
                msg_duplicado_registro(fid, anotada, f.row_index, f.presupuesto))
            continue

        procesables.append(f)
    return procesables


def registrar_orden(file_id: str, iw31: str, iw36: str, filas: list,
                    ruta: Path | None = None) -> bool:
    """Anota que `file_id` ya generó la orden `iw36`. True si quedó guardado.

    Se llama apenas la carga sale OK y ANTES de escribir al Drive, para que la
    memoria no dependa de que el Sheet responda. Nunca lanza: si falla, la
    corrida sigue (perder el registro es malo, abortar una carga ya hecha es
    peor) — pero deja un ERROR en el log, porque el próximo día esta ausencia
    es lo que permite un duplicado.
    """
    if not file_id:
        logger.warning(
            f"Orden IW36={iw36} sin file_id: no se puede registrar contra un PDF. "
            "La guarda anti-duplicado no la va a ver."
        )
        return False
    ruta = ruta or RUTA_REGISTRO_ORDENES
    try:
        registro = cargar_registro_ordenes(ruta)
        registro[file_id] = {
            "iw31": str(iw31 or ""),
            "iw36": str(iw36 or ""),
            "fecha": date.today().isoformat(),
            "filas": sorted({int(f) for f in filas}),
        }
        tmp = ruta.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(registro, indent=2, ensure_ascii=False),
                       encoding="utf-8")
        tmp.replace(ruta)          # atómico: nunca deja el registro a medio escribir
        logger.info(f"Registro local: PDF {file_id} -> IW36={iw36}")
        return True
    except Exception as e:
        logger.error(
            f"NO pude guardar el registro local de la orden {iw36} (PDF {file_id}): {e}. "
            "Ojo: sin este registro, si el Sheet pierde la celda de col T el PDF "
            "se puede volver a cargar y duplicar la orden.",
            exc_info=True,
        )
        return False

# ---------------------------------------------------------------------------
# Columnas de la solapa EEVV
# ---------------------------------------------------------------------------
#
# Los índices de acá abajo son los HISTÓRICOS: dónde vivía cada columna cuando
# se escribió el flujo. Ya NO se usan para leer, salvo como último recurso: las
# columnas se resuelven por NOMBRE de header en `resolver_columnas()`, así que
# si al Drive le reordenan columnas —que lo hacen sin avisar— el flujo sigue
# leyendo la que corresponde en vez de la de al lado.
#
# Se conservan porque `generar_reporte_historico.py` los importa y porque son
# el fallback de las columnas accesorias (ver `COLUMNAS`).

COL_B_ESPACIO       = 1
COL_K_PRESUPUESTO   = 10   # "PRESUPUESTO MANTELECTRIC" — nº de presupuesto (ej 20.013)
COL_L_LINK_PDF      = 11   # "LINK PRESUPUESTO MANTELECTRIC"
COL_P_ESTADO        = 15   # "ESTADO"
COL_T_ORDEN_SAP     = 19   # "ORDEN SAP"

FILA_HEADER = 1

# {campo: (índice histórico, header esperado, es_crítica)}
#
# CRÍTICAS son las tres que deciden qué se carga y dónde se graba el resultado:
# ESTADO y ORDEN SAP arman el filtro de pendientes, LINK PRESUPUESTO trae el
# PDF, y ORDEN SAP es además la celda donde se escribe el nº de orden. Si
# alguna no aparece por nombre, la corrida FRENA: leer la columna de al lado
# devuelve un "0 pendientes" falso, y escribir en la de al lado pisa datos del
# cliente.
#
# ACCESORIAS son ESPACIO y PRESUPUESTO: sólo identifican el caso en los logs y
# arman el título de la orden. Si su header no aparece se cae al índice
# histórico y se sigue, porque frenar la carga entera porque a una celda de la
# fila 1 le borraron el texto es peor que el problema. Es exactamente lo que
# pasó con PRESUPUESTO MANTELECTRIC el 18/09/2026, y el header sigue vacío a
# propósito (Jonathan, 22/09/2026).
COLUMNAS = {
    "espacio":     (COL_B_ESPACIO,     "ESPACIO",                       False),
    "presupuesto": (COL_K_PRESUPUESTO, "PRESUPUESTO MANTELECTRIC",      False),
    "link_pdf":    (COL_L_LINK_PDF,    "LINK PRESUPUESTO MANTELECTRIC", True),
    "estado":      (COL_P_ESTADO,      "ESTADO",                        True),
    "orden_sap":   (COL_T_ORDEN_SAP,   "ORDEN SAP",                     True),
}

# Se mantiene para los scripts y tests que lo importan.
HEADERS_ESPERADOS = {
    COL_K_PRESUPUESTO: "PRESUPUESTO MANTELECTRIC",
    COL_L_LINK_PDF:    "LINK PRESUPUESTO MANTELECTRIC",
    COL_P_ESTADO:      "ESTADO",
    COL_T_ORDEN_SAP:   "ORDEN SAP",
}


class ColumnasEEVVError(Exception):
    """Falta por nombre una columna crítica: no se puede leer la solapa."""


# ESTADO sin título: se reconoce la columna por lo que tiene adentro.
# El 28/10/2026 le borraron el texto a P1 y EEVV quedó frenado con ~30 casos
# pendientes, aunque los estados seguían todos en P (Jonathan, 29/10/2026).
# Sólo para ESTADO: es la única columna crítica que se puede reconocer por su
# contenido, porque todos sus valores salen de una lista cerrada.
# No es leer por posición: se acepta una columna sólo si casi todo lo que tiene
# es un estado conocido, y sólo si hay UNA así. Ninguna o dos ⇒ frena igual.
ESTADOS_CONOCIDOS_EEVV = {
    "pendiente de ejecucion", "realizado", "presupuesto entregado", "solicitado",
}
ESTADO_MIN_CELDAS = 20          # menos que esto no alcanza para reconocerla
ESTADO_MIN_PROPORCION = 0.9     # tolera algún estado nuevo o un typo

# Texto FIJO a propósito: el watcher avisa una vez por caso comparando el texto,
# y si cambiara en cada corrida (nº de celdas, %) avisaría en todas.
MSG_ESTADO_SIN_TITULO = (
    "Solapa EEVV: la celda {letra}1 no tiene el titulo 'ESTADO'. Reconoci la "
    "columna {letra} por su contenido (todos son estados como PENDIENTE DE "
    "EJECUCION o REALIZADO) y la carga sigue, pero hay que volver a escribir "
    "ESTADO en {letra}1.")


def _columna_estado_por_contenido(filas_datos: list[list[str]],
                                  ocupadas: set[int]) -> int | None:
    """Índice de la ÚNICA columna que es casi toda estados conocidos, o None."""
    ancho = max((len(f) for f in filas_datos), default=0)
    candidatas = []
    for i in range(ancho):
        if i in ocupadas:
            continue
        valores = [_normalizar(f[i]) for f in filas_datos if i < len(f)]
        valores = [v for v in valores if v]
        if len(valores) < ESTADO_MIN_CELDAS:
            continue
        conocidos = sum(v in ESTADOS_CONOCIDOS_EEVV for v in valores)
        if conocidos / len(valores) >= ESTADO_MIN_PROPORCION:
            candidatas.append(i)
    return candidatas[0] if len(candidatas) == 1 else None


def resolver_columnas(fila_header: list[str],
                      filas_datos: list[list[str]] | None = None,
                      avisar: bool = True) -> dict[str, int]:
    """
    Mapea cada campo a su índice REAL (base 0) buscando el header por nombre en
    la fila 1. Devuelve {campo: idx}.

    Las críticas que no aparecen levantan `ColumnasEEVVError` y la corrida
    frena. Las accesorias caen a su índice histórico dejando constancia.
    Excepción: ESTADO sin título se reconoce por contenido si vienen
    `filas_datos` (ver `_columna_estado_por_contenido`). `avisar=False` no deja
    el WARNING, para no repetirlo en la segunda lectura de la misma corrida.
    """
    import _estructura

    norm_a_idx: dict[str, int] = {}
    for i, h in enumerate(fila_header):
        norm = _estructura._norm(h)
        if norm:                             # los headers vacíos no compiten
            norm_a_idx.setdefault(norm, i)   # primera ocurrencia gana

    idx: dict[str, int] = {}
    faltan: list[str] = []
    for campo, (historico, header, critica) in COLUMNAS.items():
        real = norm_a_idx.get(_estructura._norm(header))
        if real is not None:
            idx[campo] = real
            if real != historico:
                logger.info(
                    f"Columna '{header}' resuelta por nombre en "
                    f"{_estructura.col_letra(real + 1)} "
                    f"(historicamente {_estructura.col_letra(historico + 1)})")
        elif critica:
            faltan.append(
                f"{header} (estaba en {_estructura.col_letra(historico + 1)})")
        else:
            idx[campo] = historico
            logger.info(
                f"El encabezado '{header}' no aparece en la fila 1: uso la "
                f"columna {_estructura.col_letra(historico + 1)}, que es donde "
                "estuvo siempre. No afecta el filtro de pendientes.")

    if "estado" not in idx and filas_datos:
        real = _columna_estado_por_contenido(filas_datos, set(idx.values()))
        if real is not None:
            idx["estado"] = real
            faltan = [f for f in faltan if not f.startswith("ESTADO ")]
            if avisar:
                logger.warning(MSG_ESTADO_SIN_TITULO.format(
                    letra=_estructura.col_letra(real + 1)))

    if faltan:
        raise ColumnasEEVVError(
            "No encontre por nombre estas columnas de la solapa EEVV: "
            + "; ".join(faltan)
            + ". Sin ellas no se puede saber que filas estan pendientes ni "
              "donde grabar la orden, asi que la corrida se detiene.")
    return idx


def verificar_estructura(sheet) -> list[str]:
    """
    Discrepancias de estructura ([] = la solapa se puede leer).

    Desde que `leer_pendientes()` resuelve las columnas por NOMBRE, que estén
    corridas de lugar dejó de romper nada y ya no es una discrepancia: por eso
    esto no compara posiciones. Lo único que importa es que las críticas
    aparezcan — y si faltara alguna, leer ya habría frenado antes.
    """
    try:
        filas = sheet.get_all_values()
        resolver_columnas(filas[0] if filas else [], filas[1:], avisar=False)
    except ColumnasEEVVError as e:
        return [str(e)]
    return []

# Estados procesables (normalizados: sin tildes / lower / espacios colapsados).
# Guido (25/06/2026) confirmó que el filtro debe tomar SIEMPRE estos dos:
# "pendiente de ejecucion" y "realizado" (las órdenes que faltaban cargar
# estaban en estado "realizado"). NO incluye "presupuesto entregado" (etapa
# previa) ni "solicitado".
ESTADOS_PROCESABLES = {"pendiente de ejecucion", "realizado"}

SHEET_NAME_EEVV = os.getenv("SHEET_NAME_EEVV", "EEVV")

# Regex para extraer file_id de URLs típicas de Drive:
#   https://drive.google.com/file/d/<ID>/view?usp=...
#   https://drive.google.com/open?id=<ID>
_RE_FILE_ID_PATH = re.compile(r"/file/d/([A-Za-z0-9_-]+)")
_RE_FILE_ID_QS   = re.compile(r"[?&]id=([A-Za-z0-9_-]+)")


# ---------------------------------------------------------------------------
# Tipos
# ---------------------------------------------------------------------------

@dataclass
class FilaEEVV:
    row_index: int     # fila real en la hoja (base 1)
    espacio: str       # col B — texto legible (logging)
    estado: str        # col P — estado crudo (para logging)
    presupuesto: str   # col K — nº de presupuesto (clave de agrupación)
    link_pdf: str      # col L — URL al PDF en Drive
    orden_sap: str     # col T — vacío al filtrar; ya cargado si no
    # Índice (base 0) de la columna ORDEN SAP con la que se LEYÓ esta fila.
    # Viaja con la fila para que `escribir_orden_sap` grabe en la misma columna
    # de la que se leyó, aunque al Sheet le hayan movido la ORDEN SAP de lugar.
    # El default es el histórico, para los scripts que arman FilaEEVV a mano.
    col_orden_sap: int = COL_T_ORDEN_SAP

    def file_id(self) -> Optional[str]:
        """Extrae el file_id del PDF de la URL en col L. None si no matchea."""
        return extraer_file_id(self.link_pdf)

    def cluster_key(self) -> str:
        """Clave de agrupación: filas con el MISMO nº de presupuesto son UNA sola
        orden (Guido 11/06/2026 — el presupuesto suele venir dividido en varias
        filas/ítems del mismo PDF). Se usa el nº de presupuesto (col K); si está
        vacío, se cae al file_id del PDF (mismo PDF = mismo presupuesto); último
        recurso, la propia fila (nunca fusionar filas desconocidas).

        La col K sirve como clave SOLO si trae un nº de presupuesto de verdad.
        A veces viene con texto de trámite (ej. `PRESUPUESTANDO`), y ese texto
        no identifica nada: la fila se quedaba sola en su propio cluster y se
        cargaba como una orden nueva aunque su PDF ya estuviera cargado por
        otras filas. Caso real 30/07/2026: fila 4 = `PRESUPUESTANDO` con el
        mismo file_id que las filas 83/85, ya cargadas como IW36 4707449 —
        reintentarla habría creado una orden duplicada."""
        ppto = _normalizar(self.presupuesto)
        if ppto and any(c.isdigit() for c in ppto):
            return f"ppto:{ppto}"
        fid = self.file_id()
        return f"file:{fid}" if fid else f"row:{self.row_index}"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _normalizar(texto: str) -> str:
    """Quita tildes, lower, colapsa espacios — para comparar estados sin sufrir."""
    if not texto:
        return ""
    nfkd = unicodedata.normalize("NFKD", texto)
    sin_tildes = "".join(c for c in nfkd if not unicodedata.combining(c))
    return " ".join(sin_tildes.lower().split())


def extraer_file_id(url: str) -> Optional[str]:
    """Devuelve el file_id de Drive a partir de una URL como las que pega Guido."""
    if not url:
        return None
    m = _RE_FILE_ID_PATH.search(url)
    if m:
        return m.group(1)
    m = _RE_FILE_ID_QS.search(url)
    if m:
        return m.group(1)
    return None


def _get_sheet() -> gspread.Worksheet:
    creds_file = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
    spreadsheet_name = os.getenv("SPREADSHEET_NAME", "Seguimiento Arbolado 2026")
    client = gspread.service_account(filename=creds_file)
    return client.open(spreadsheet_name).worksheet(SHEET_NAME_EEVV)


def _leer_uris_col_L(sheet: gspread.Worksheet) -> dict[int, str]:
    """Devuelve {row_index (base 1): uri} para las celdas de col L cuyo enlace
    real (Drive) vive en la metadata de la celda y NO en el texto visible:
    smart-chips (chipRuns) y texto con hipervínculo (textFormatRuns / hyperlink).
    Una sola llamada a la Sheets API sobre toda la columna L.
    """
    import requests
    from google.oauth2.service_account import Credentials
    from google.auth.transport.requests import Request

    creds_file = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
    creds = Credentials.from_service_account_file(
        creds_file,
        scopes=["https://www.googleapis.com/auth/spreadsheets.readonly"],
    )
    creds.refresh(Request())
    ssid = sheet.spreadsheet.id
    rng = f"'{SHEET_NAME_EEVV}'!L1:L"
    url = f"https://sheets.googleapis.com/v4/spreadsheets/{ssid}"
    params = {
        "ranges": rng,
        "includeGridData": "true",
        "fields": (
            "sheets/data/rowData/values("
            "hyperlink,"
            "chipRuns/chip/richLinkProperties/uri,"
            "textFormatRuns/format/link/uri)"
        ),
    }
    r = requests.get(
        url, params=params, headers={"Authorization": f"Bearer {creds.token}"}
    )
    r.raise_for_status()
    out: dict[int, str] = {}
    sheets = r.json().get("sheets", [])
    if not sheets:
        return out
    data = (sheets[0].get("data") or [{}])[0]
    for i, rowdata in enumerate(data.get("rowData", [])):
        vals = rowdata.get("values") or []
        if not vals:
            continue
        cell = vals[0]
        uri = cell.get("hyperlink")
        if not uri:
            for cr in cell.get("chipRuns", []) or []:
                uri = (cr.get("chip", {})
                         .get("richLinkProperties", {})
                         .get("uri"))
                if uri:
                    break
        if not uri:
            for tr in cell.get("textFormatRuns", []) or []:
                uri = tr.get("format", {}).get("link", {}).get("uri")
                if uri:
                    break
        if uri:
            out[i + 1] = uri
    return out


def get_sheet_instance() -> gspread.Worksheet:
    return _get_sheet()


# ---------------------------------------------------------------------------
# Lectura
# ---------------------------------------------------------------------------

def leer_pendientes(dry_run: bool = False) -> list[FilaEEVV]:
    """
    Devuelve las filas a procesar:
        col P (ESTADO) normalizada ∈ {"pendiente de ejecucion", "realizado"}
        AND col T (ORDEN SAP) vacía
        AND col L (LINK PRESUPUESTO) no vacía
    """
    sheet = _get_sheet()
    all_rows = sheet.get_all_values()

    # Las columnas se resuelven por NOMBRE, con la fila de headers que ya vino
    # en esta misma lectura (no gasta otra llamada a la API, que tiene cuota).
    # Si al Sheet le movieron columnas, los índices salen corridos y el filtro
    # sigue leyendo la columna que corresponde.
    cols = resolver_columnas(all_rows[0] if all_rows else [], all_rows[1:])
    c_espacio = cols["espacio"]
    c_ppto    = cols["presupuesto"]
    c_link    = cols["link_pdf"]
    c_estado  = cols["estado"]
    c_orden   = cols["orden_sap"]

    # Fila 1 = headers; datos desde fila 2.
    data_rows = all_rows[1:]
    resultado: list[FilaEEVV] = []
    # {row_index: (link_pdf, orden_sap)} de las filas que YA tienen orden. Se usa
    # más abajo para no volver a cargar un PDF ya cargado (ver _RE del duplicado).
    ya_cargadas: dict[int, tuple[str, str]] = {}

    for i, row in enumerate(data_rows):
        row_index = i + 2

        def col(idx: int) -> str:
            return row[idx].strip() if idx < len(row) else ""

        estado_raw = col(c_estado)
        if _normalizar(estado_raw) not in ESTADOS_PROCESABLES:
            continue
        orden_sap = col(c_orden)
        if orden_sap:
            # Ya tiene número cargado → no procesar.
            link_ya = col(c_link)
            ya_cargadas[row_index] = (link_ya, orden_sap)
            continue
        link_pdf = col(c_link)
        if not link_pdf:
            # El nº de fila solo no alcanza: al Sheet (hoja de respuestas de un
            # Form) le insertan y le borran filas, así que para cuando Ale abre
            # el informe semanal apunta a otra cosa. Se agregan el espacio verde
            # y el ppto, que son con lo que se busca la fila. Ver sesión 43.
            detalle = ", ".join(p for p in (
                col(c_espacio).strip(),
                f"ppto {col(c_ppto).strip()}" if col(c_ppto).strip() else "",
            ) if p) or "sin espacio ni ppto"
            logger.info(
                f"Fila {row_index} ({detalle}): estado='{estado_raw}' y T vacía "
                "pero col L sin link de PDF — se omite (sin PDF no hay carga)"
            )
            continue

        fila = FilaEEVV(
            row_index=row_index,
            espacio=col(c_espacio),
            estado=estado_raw,
            presupuesto=col(c_ppto),
            link_pdf=link_pdf,
            orden_sap=orden_sap,
            col_orden_sap=c_orden,
        )
        resultado.append(fila)

    # Fallback smart-chip / hyperlink: si el texto visible de col L no trae una
    # URL de Drive (caso típico cuando el PDF se pega como "chip" de Drive en vez
    # de como URL de texto), la URL real vive en la metadata de la celda y
    # get_all_values() no la ve. Se rescata con UNA llamada a la Sheets API.
    faltan_link = [f for f in resultado if not f.file_id()]
    cargadas_sin_id = [r for r, (link, _) in ya_cargadas.items()
                       if not extraer_file_id(link)]
    if faltan_link or cargadas_sin_id:
        try:
            uris = _leer_uris_col_L(sheet)
        except Exception as e:
            logger.warning(f"No pude leer URIs de smart-chip de col L: {e}")
            uris = {}
        for f in faltan_link:
            uri = uris.get(f.row_index)
            if uri:
                f.link_pdf = uri
                logger.info(
                    f"Fila {f.row_index}: link de col L tomado del smart-chip/"
                    f"hyperlink -> {uri[:80]}"
                )
        for r in cargadas_sin_id:
            uri = uris.get(r)
            if uri:
                ya_cargadas[r] = (uri, ya_cargadas[r][1])

    # Guarda anti-duplicado: si el PDF de una fila pendiente YA fue cargado por
    # otra fila (mismo file_id con nº de orden en col T), procesarla crearía una
    # orden duplicada en SAP. El clustering por sí solo no alcanza: las filas ya
    # cargadas se descartan antes de agrupar, así que la pendiente queda sola en
    # su grupo. Caso real 30/07/2026: fila 4 (col K = 'PRESUPUESTANDO') comparte
    # el PDF de las filas 83/85, cargadas como IW36 4707449.
    orden_por_file_id: dict[str, tuple[str, list[int]]] = {}
    for r, (link, orden) in sorted(ya_cargadas.items()):
        fid = extraer_file_id(link)
        if not fid:
            continue
        if fid in orden_por_file_id:
            orden_por_file_id[fid][1].append(r)
        else:
            orden_por_file_id[fid] = (orden, [r])

    # Segunda fuente: el registro local. El Sheet sólo sabe lo que hoy tiene
    # escrito en col T; el registro sabe lo que este flujo cargó alguna vez,
    # aunque después hayan borrado la fila.
    resultado = filtrar_ya_cargados(
        resultado, orden_por_file_id, cargar_registro_ordenes())

    logger.info(f"EEVV: {len(resultado)} fila(s) pendiente(s) para procesar")
    if dry_run:
        for f in resultado:
            file_id = f.file_id() or "(no se pudo extraer file_id)"
            logger.info(
                f"  fila {f.row_index} | ppto={f.presupuesto!r} | "
                f"espacio='{f.espacio[:50]}' | file_id={file_id}"
            )
    return resultado


# ---------------------------------------------------------------------------
# Escritura
# ---------------------------------------------------------------------------

def escribir_orden_sap(
    sheet: Optional[gspread.Worksheet],
    fila: FilaEEVV,
    numero_orden: str,
    dry_run: bool = False,
) -> None:
    """Escribe el nº de orden SAP (con negrita) en la fila indicada.

    La columna sale del índice con el que se LEYÓ la fila, no de una "T" fija:
    si al Sheet le movieron la ORDEN SAP de lugar, grabar en T escribiría el
    número encima de otra columna y pisaría un dato del cliente.
    """
    import _estructura
    letra = _estructura.col_letra(fila.col_orden_sap + 1)

    if dry_run:
        logger.info(f"[DRY-RUN] fila {fila.row_index}: {letra}={numero_orden}")
        return

    if sheet is None:
        sheet = _get_sheet()

    rng = f"{letra}{fila.row_index}"
    sheet.batch_update([{"range": rng, "values": [[numero_orden]]}])
    sheet.format(rng, {"textFormat": {"bold": True}})
    logger.info(
        f"Drive actualizado (fila {fila.row_index}): {letra}={numero_orden}")
