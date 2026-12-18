"""
=============================================================================
PROBLEMAS DE INTERVENCIÓN DE ARBOLADO — cliente de Drive. NO MEZCLAR CON OTROS
=============================================================================

Solapa `Problemas de intervención de arbolado` del Sheet `seguimiento arbolado
2026` (el título real viene cortado: 'Problemas de intervención de ar'). Alexis la
carga con la bajada diaria: todos los avisos de prestación 6.13. El inspector
marca en la col `Estado` (desplegable) qué hacer con cada uno, y el robot:

  - lo deriva en SAP (cambia la prestación) y copia aviso + dirección a la solapa
    destino, con `estado en sap` = DERIVADO; o
  - lo cancela en SAP, con `estado en sap` = CANC.

Reglas: videollamada 3 (11/12/2026) en `docs/transcripcion-videollamada-guido.md`.
Spec: `docs/flujo-intervencion.md`.

Columnas SIEMPRE por nombre de header (regla de los tres proyectos): en la solapa
origen y en cada destino. Si falta uno, el flujo frena antes de tocar SAP.
"""

from __future__ import annotations

import logging
import os
import re
import unicodedata
from dataclasses import dataclass
from typing import Optional

from dotenv import load_dotenv

# Como drive_client: el .env dice qué Sheet abrir. Sin esto, quien importe el
# módulo sin pasar por main_intervencion (verificar_sheet, estado_sheet) abre el
# nombre por default y no lo encuentra (14/12/2026).
load_dotenv()

logger = logging.getLogger(__name__)

FLUJO = "PROBLEMAS DE INTERVENCION"

PREFIJO_SOLAPA = "problemas de intervencion"   # el título real viene cortado
FILA_HEADER_ORIGEN = 1

H_DIRECCION = "direccion"
H_AVISO = "aviso"
H_ESTADO_SAP = "estado en sap"    # col E: la escribe el robot (DERIVADO / CANC)
H_ESTADO = "estado"               # col G: la decide el inspector (desplegable)

# col E: qué valores dejan la fila pendiente. El desplegable ofrece INIC además de
# vacío; los dos quieren decir "nadie la tocó todavía".
ESTADOS_SAP_PENDIENTES = ("", "INIC")
DERIVADO = "DERIVADO"
CANCELADO = "CANC"

PRESTACION_ORIGEN = "6.13"   # PROBLEMAS CON INTERVENCION DE ARBOLADO

TEXTO_MANTENIMIENTO = "El ejemplar no requiere intervención."

RE_AVISO = re.compile(r"^S\d{8}/\d{2}$")


@dataclass(frozen=True)
class Destino:
    """Qué se hace con un valor de la col Estado."""
    accion: str                         # "derivar" | "cancelar"
    prestacion: str = ""                # código destino (derivar)
    grupo_planif: str = ""              # sólo poda lineal lo pide explícito (AR1)
    solapa: str = ""                    # solapa del Sheet a la que se copia (derivar)
    texto: str = ""                     # texto largo al cancelar (sólo mantenimiento)

    @property
    def estado_final(self) -> str:
        return DERIVADO if self.accion == "derivar" else CANCELADO


# Clave = valor del desplegable normalizado (sin tildes, minúsculas).
# Guido y Alexis, 11/12/2026.
DESTINOS: dict[str, Destino] = {
    "cancelado":     Destino("cancelar"),
    "realizado":     Destino("cancelar"),   # el inspector ya lo hizo: no admite orden
    "mantenimiento": Destino("cancelar", texto=TEXTO_MANTENIMIENTO),
    "puntual":       Destino("derivar", "6.06", solapa="PUNTUALES"),
    "corte de raiz": Destino("derivar", "6.09", solapa="CORTE DE RAIZ"),
    "extraccion":    Destino("derivar", "6.11", solapa="EXTRACCIONES"),
    "plantaciones":  Destino("derivar", "6.10", solapa="PLANTACIONES"),
    "rubro b":       Destino("derivar", "6.10", solapa="RUBRO B"),
    "poda lineal":   Destino("derivar", "6.06", grupo_planif="AR1", solapa="PODA"),
}


def norm(s) -> str:
    s = unicodedata.normalize("NFKD", str(s or ""))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " ".join(s.lower().split())


# ---------------------------------------------------------------------------
# Casos
# ---------------------------------------------------------------------------

@dataclass
class Caso:
    row_index: int        # 1-based; ayuda, nunca identificación (se relocaliza por aviso)
    aviso: str
    direccion: str
    estado_raw: str       # col Estado tal cual
    destino: Optional[Destino]

    def ident(self) -> str:
        """Cómo se nombra el caso en logs y alertas: dato del caso + fila como ayuda."""
        return f"{self.aviso}: {self.direccion or '(sin dirección)'} (fila {self.row_index})"


@dataclass
class Lectura:
    casos: list[Caso]          # listos para procesar
    incidencias: list[str]     # filas que no se procesan por un dato (→ PDF de Guido)
    problemas: list[str]       # estructura rota (→ frena todo)


def _idx_headers(fila: list[str], requeridos: tuple[str, ...]) -> tuple[dict[str, int], list[str]]:
    normalizados = [norm(h) for h in fila]
    idx, faltan = {}, []
    for h in requeridos:
        if normalizados.count(h) == 1:
            idx[h] = normalizados.index(h)
        elif normalizados.count(h) == 0:
            faltan.append(f"falta el header '{h}'")
        else:
            faltan.append(f"el header '{h}' aparece {normalizados.count(h)} veces")
    return idx, faltan


def msg_estado_desconocido(aviso: str, direccion: str, estado: str) -> str:
    return (f"{aviso}: {direccion} — la columna Estado dice '{estado}', que no es una de "
            f"las opciones que el robot sabe resolver. No se tocó: elegir una opción del "
            f"desplegable (Cancelado, Puntual, Corte de raiz, Extraccion, Plantaciones, "
            f"Rubro B, Poda lineal, Mantenimiento, Realizado).")


def msg_aviso_invalido(row: int, direccion: str, aviso: str) -> str:
    return (f"Problemas de intervención: {direccion or '(sin dirección)'} (fila {row}) — "
            f"el número de reclamo '{aviso}' no tiene el formato S00000000/26. No se tocó.")


def leer_casos(filas: list[list[str]], reprocesar: frozenset[str] = frozenset()) -> Lectura:
    """Pendientes = aviso + `estado en sap` vacía/INIC + `Estado` con valor.

    `Estado` vacía es lo normal (el inspector todavía no relevó): no se avisa.

    `reprocesar`: avisos que se toman aunque `estado en sap` ya tenga valor, para el
    caso "el Sheet dice que se hizo pero en SAP no" (MALABIA 2062, 14/12/2026). Sólo
    si ese valor es el mismo que dejaría el robot: una col E que contradice al Estado
    no se resuelve sola.
    """
    if not filas:
        return Lectura([], [], ["la solapa está vacía (no tiene ni headers)"])
    idx, faltan = _idx_headers(filas[FILA_HEADER_ORIGEN - 1],
                               (H_DIRECCION, H_AVISO, H_ESTADO_SAP, H_ESTADO))
    if faltan:
        return Lectura([], [], faltan)

    def col(r, h):
        i = idx[h]
        return (r[i] if i < len(r) else "").strip()

    casos, incidencias = [], []
    for n, r in enumerate(filas[FILA_HEADER_ORIGEN:], start=FILA_HEADER_ORIGEN + 1):
        aviso, direccion = col(r, H_AVISO), col(r, H_DIRECCION)
        estado_sap, estado = col(r, H_ESTADO_SAP).upper(), col(r, H_ESTADO)
        reproceso = aviso.upper() in reprocesar
        if not aviso or not estado or (estado_sap not in ESTADOS_SAP_PENDIENTES and not reproceso):
            continue
        aviso = aviso.upper()
        if not RE_AVISO.match(aviso):
            incidencias.append(msg_aviso_invalido(n, direccion, aviso))
            continue
        destino = DESTINOS.get(norm(estado))
        if destino is None:
            incidencias.append(msg_estado_desconocido(aviso, direccion, estado))
            continue
        if reproceso and estado_sap not in ESTADOS_SAP_PENDIENTES                 and estado_sap != destino.estado_final:
            incidencias.append(
                f"{aviso}: {direccion} — la columna Estado dice '{estado}' pero 'estado en sap' "
                f"dice '{estado_sap}'. No se tocó: corregir una de las dos.")
            continue
        casos.append(Caso(n, aviso, direccion, estado, destino))
    return Lectura(casos, incidencias, [])


def opciones_nuevas(opciones: list[str]) -> list[str]:
    """Opciones del desplegable de `Estado` que el flujo no conoce."""
    return [o for o in opciones if norm(o) and norm(o) not in DESTINOS]


# ---------------------------------------------------------------------------
# Dirección → calle + chapa (solapa PODA)
# ---------------------------------------------------------------------------

_RE_CALLE_CHAPA = re.compile(r"^(.+?)\s+(\d{1,5})$")


def partir_direccion(direccion: str) -> tuple[str, str]:
    """'3 DE FEBRERO 1246' → ('3 DE FEBRERO', '1246'). Si no termina en un número
    limpio (esquinas, 'LA1', etc.) va entera en calle y la chapa vacía: Jonathan,
    11/12/2026."""
    d = " ".join((direccion or "").split())
    m = _RE_CALLE_CHAPA.match(d)
    if not m:
        return d, ""
    return m.group(1).rstrip(" ,"), m.group(2)


# ---------------------------------------------------------------------------
# Solapas destino
# ---------------------------------------------------------------------------

# Headers de cada destino. La dirección de RUBRO B no tiene título: es la columna
# en blanco pegada a la izquierda de 'Aviso' (así está el Sheet desde siempre).
SIN_TITULO = ""
HEADERS_DESTINO: dict[str, dict[str, str]] = {
    # solapa: {campo: header}
    # `estado`: se deja en INIC. En EXTRACCIONES, CORTE DE RAIZ y PLANTACIONES las filas
    # vacías ya vienen con INIC; en PUNTUALES no, y sin él la fila no se carga nunca
    # (MAURE 2258, 16/12/2026).
    "PUNTUALES":     {"aviso": "aviso", "direccion": "direccion", "estado": "estado sap"},
    "CORTE DE RAIZ": {"aviso": "aviso", "direccion": "direccion"},
    "EXTRACCIONES":  {"aviso": "aviso", "direccion": "direccion"},
    "PLANTACIONES":  {"aviso": "aviso", "direccion": "direccion"},
    "RUBRO B":       {"aviso": "aviso", "direccion": SIN_TITULO},
    "PODA":          {"aviso": "aviso", "calle": "calle", "chapa": "chapa"},
}
ESTADO_INICIAL = "INIC"
FILAS_HEADER_POSIBLES = (1, 2, 3)


@dataclass
class LayoutDestino:
    fila_header: int          # 1-based
    cols: dict[str, int]      # campo -> índice 0-based


def resolver_layout(solapa: str, filas: list[list[str]]) -> tuple[Optional[LayoutDestino], str]:
    """Ubica la fila de headers (la que tiene 'Aviso') y las columnas por nombre."""
    pedidos = HEADERS_DESTINO[solapa]
    for fh in FILAS_HEADER_POSIBLES:
        if fh > len(filas):
            break
        fila = [norm(h) for h in filas[fh - 1]]
        if fila.count("aviso") != 1:
            continue
        cols = {}
        for campo, header in pedidos.items():
            if header == SIN_TITULO:
                i = fila.index("aviso") - 1
                if i < 0 or fila[i]:
                    return None, (f"{solapa}: esperaba la dirección en la columna sin título "
                                  f"a la izquierda de 'Aviso' (fila {fh}) y no está")
                cols[campo] = i
            elif fila.count(header) == 1:
                cols[campo] = fila.index(header)
            else:
                return None, (f"{solapa}: el header '{header}' aparece {fila.count(header)} "
                              f"veces en la fila {fh}")
        return LayoutDestino(fh, cols), ""
    return None, f"{solapa}: no encontré la fila de headers con 'Aviso' (filas 1 a 3)"


def _avisos_de_celda(valor: str) -> set[str]:
    return set(re.findall(r"S\d{8}/\d{2}", (valor or "").upper()))


def aviso_ya_copiado(filas: list[list[str]], layout: LayoutDestino, aviso: str) -> Optional[int]:
    """Fila (1-based) donde el aviso ya está en la solapa destino, o None."""
    i = layout.cols["aviso"]
    for n, r in enumerate(filas[layout.fila_header:], start=layout.fila_header + 1):
        if i < len(r) and aviso.upper() in _avisos_de_celda(r[i]):
            return n
    return None


def proxima_fila_libre(filas: list[list[str]], layout: LayoutDestino) -> int:
    """La fila siguiente a la última que tiene algo en las columnas que copiamos.

    Sólo esas columnas: PLANTACIONES trae el nº de la col A precargado en filas
    vacías, y eso no cuenta como fila usada. Un INIC precargado tampoco.
    """
    usadas = [i for campo, i in layout.cols.items() if campo != "estado"]
    ultima = layout.fila_header
    for n, r in enumerate(filas[layout.fila_header:], start=layout.fila_header + 1):
        if any(i < len(r) and r[i].strip() for i in usadas):
            ultima = n
    return ultima + 1


def valores_a_copiar(solapa: str, aviso: str, direccion: str) -> dict[str, str]:
    if solapa == "PODA":
        calle, chapa = partir_direccion(direccion)
        return {"aviso": aviso, "calle": calle, "chapa": chapa}
    return {"aviso": aviso, "direccion": direccion}


# ---------------------------------------------------------------------------
# Acceso al Sheet (gspread)
# ---------------------------------------------------------------------------

def get_spreadsheet():
    import gspread
    creds_file = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
    nombre = os.getenv("SPREADSHEET_NAME", "seguimiento arbolado 2026")
    return gspread.service_account(filename=creds_file).open(nombre)


def hoja_origen(ss):
    hojas = [w for w in ss.worksheets() if norm(w.title).startswith(PREFIJO_SOLAPA)]
    if len(hojas) != 1:
        raise RuntimeError(f"esperaba una sola solapa que empiece con 'Problemas de "
                           f"intervención' y hay {len(hojas)}: {[w.title for w in hojas]}")
    return hojas[0]


def leer_opciones_estado(ss, ws, col_idx0: int) -> list[str]:
    """Opciones del desplegable de la col `Estado` (en la primera fila de datos)."""
    from _estructura import col_letra
    letra = col_letra(col_idx0 + 1)
    rango = f"'{ws.title}'!{letra}{FILA_HEADER_ORIGEN + 1}:{letra}{FILA_HEADER_ORIGEN + 5}"
    meta = ss.fetch_sheet_metadata(params={
        "includeGridData": "true", "ranges": rango,
        "fields": "sheets(data(rowData(values(dataValidation))))"})
    for row in meta["sheets"][0]["data"][0].get("rowData", []):
        for c in row.get("values", []):
            cond = (c.get("dataValidation") or {}).get("condition") or {}
            if cond.get("type") == "ONE_OF_LIST":
                return [v.get("userEnteredValue", "") for v in cond.get("values", [])]
    return []


def copiar_a_destino(ss, solapa: str, aviso: str, direccion: str) -> str:
    """Copia aviso + dirección a la solapa destino (y INIC en PUNTUALES). Devuelve qué hizo.

    Anti-duplicado: si el aviso ya está en la solapa (Alexis lo copió a mano, o una
    corrida anterior se cortó después de copiar), no se vuelve a copiar.
    """
    ws = ss.worksheet(solapa)
    filas = ws.get_all_values()
    layout, error = resolver_layout(solapa, filas)
    if layout is None:
        raise RuntimeError(f"no se pudo copiar a la solapa {error}")
    ya = aviso_ya_copiado(filas, layout, aviso)
    if ya:
        return f"ya estaba en {solapa} (fila {ya})"
    fila = proxima_fila_libre(filas, layout)
    if fila > ws.row_count:
        ws.add_rows(fila - ws.row_count)
    from _estructura import col_letra
    valores = valores_a_copiar(solapa, aviso, direccion)
    if "estado" in layout.cols:
        actual = filas[fila - 1] if fila - 1 < len(filas) else []
        i = layout.cols["estado"]
        if not (actual[i].strip() if i < len(actual) else ""):
            valores["estado"] = ESTADO_INICIAL
    ws.batch_update([{"range": f"{col_letra(layout.cols[campo] + 1)}{fila}", "values": [[v]]}
                     for campo, v in valores.items() if v],
                    value_input_option="USER_ENTERED")
    # Verificar releyendo: el "OK" de la API no es evidencia.
    r = ws.row_values(fila)
    leido = r[layout.cols["aviso"]].strip().upper() if layout.cols["aviso"] < len(r) else ""
    if leido != aviso.upper():
        raise RuntimeError(f"copié {aviso} a {solapa} fila {fila} pero al releer dice '{leido}'")
    return f"copiado a {solapa} fila {fila}"


def escribir_estado_sap(ws, aviso: str, valor: str) -> int:
    """Escribe `estado en sap` en la fila del aviso, ubicándola por contenido.

    Relee la solapa justo antes: si la editaron durante la corrida, el nº de fila
    del principio ya no sirve. Exige exactamente una fila con ese aviso y que la
    col siga pendiente; si no, no escribe.
    """
    filas = ws.get_all_values()
    idx, faltan = _idx_headers(filas[FILA_HEADER_ORIGEN - 1], (H_AVISO, H_ESTADO_SAP))
    if faltan:
        raise RuntimeError(f"no se pudo escribir '{valor}': {'; '.join(faltan)}")
    ia, ie = idx[H_AVISO], idx[H_ESTADO_SAP]
    hits = [n for n, r in enumerate(filas[FILA_HEADER_ORIGEN:], start=FILA_HEADER_ORIGEN + 1)
            if ia < len(r) and r[ia].strip().upper() == aviso.upper()]
    if len(hits) != 1:
        raise RuntimeError(f"no se escribió '{valor}': el aviso aparece en {len(hits)} filas "
                           f"de la solapa ({hits})")
    n = hits[0]
    actual = (filas[n - 1][ie] if ie < len(filas[n - 1]) else "").strip().upper()
    if actual == valor:
        return n
    if actual not in ESTADOS_SAP_PENDIENTES:
        raise RuntimeError(f"no se escribió '{valor}': la col 'estado en sap' ya dice '{actual}'")
    from _estructura import col_letra
    ws.update_acell(f"{col_letra(ie + 1)}{n}", valor)
    releido = (ws.acell(f"{col_letra(ie + 1)}{n}").value or "").strip().upper()
    if releido != valor:
        raise RuntimeError(f"escribí '{valor}' en la fila {n} pero al releer dice '{releido}'")
    return n


# ---------------------------------------------------------------------------
# Interfaz que usan `_alertas\verificar_sheet.py` y compañía
# ---------------------------------------------------------------------------

def get_sheet_instance():
    return hoja_origen(get_spreadsheet())


def verificar_estructura(ws) -> list[str]:
    """Problemas de estructura de la solapa origen y de las seis solapas destino."""
    problemas = leer_casos(ws.get_all_values()[:1]).problemas
    ss = getattr(ws, "spreadsheet", None)
    if ss is None:
        return problemas
    for solapa in HEADERS_DESTINO:
        try:
            filas = ss.worksheet(solapa).get_values(f"A1:Z{max(FILAS_HEADER_POSIBLES)}")
        except Exception as e:
            problemas.append(f"{solapa}: no se pudo leer ({e})")
            continue
        layout, error = resolver_layout(solapa, filas)
        if layout is None:
            problemas.append(error)
    return problemas
