"""
=============================================================================
BAJADA DIARIA DE RECLAMOS — reglas y Drive
=============================================================================

Qué reclamo va a qué solapa, cuál es nuevo y cómo se escribe. Reglas de Alexis
(videollamada + WhatsApp del 14/12/2026) y de Jonathan (14/12/2026); fuente:
`docs/transcripcion-videollamada-guido.md`, videollamada 4.

Lo que NO se hace a propósito:
  - No se baja una prestación que no está en el mapeo de Alexis (Veredas,
    Cordón, cualquier código nuevo): se cuenta en el log y nada más.
  - No se baja un aviso que ya tiene orden: ya lo está trabajando alguien.
  - No se escribe la fecha límite (es fórmula en todas las solapas), ni nombre
    ni teléfono del vecino (no están en SAP).
  - No se pisa una fila que tiene algo en dirección o aviso.
"""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

INTERVENCION = "INTERVENCION"     # la solapa real se ubica por prefijo (título cortado)
PREFIJO_INTERVENCION = "problemas de intervencion"

# WhatsApp de Alexis, 14/12/2026 10:51. Clave: "Texto código medidas" normalizado.
MAPEO: dict[str, str] = {
    "arbol: poda de ramas integral y despejes": "PUNTUALES",
    "arbol: solicitud de extraccion": "EXTRACCIONES",
    "arbol: corte de raices que producen rotu": "CORTE DE RAIZ",
    "problemas con intervencion de arbolado": INTERVENCION,
    "ramas y troncos: solicitud de retiro de": INTERVENCION,
    "arbol: solicitud de plantaciones": "PLANTACIONES",
    "arbol: enfermedades": INTERVENCION,
}

# Columnas de cada solapa, por header normalizado. `estado`: se escribe INIC sólo
# si la celda está vacía (en EXTRACCIONES, CORTE DE RAIZ y PLANTACIONES las filas
# vacías ya vienen con INIC). Intervención no lleva estado: Alexis deja vacía la
# `estado en sap` (la escribe el robot de intervención al derivar o cancelar).
CAMPOS: dict[str, dict[str, str]] = {
    "PUNTUALES": {"direccion": "direccion", "aviso": "aviso", "fecha": "fecha de aviso",
                  "comentario": "comentario vecino", "estado": "estado sap"},
    "EXTRACCIONES": {"direccion": "direccion", "aviso": "aviso", "fecha": "fecha de aviso",
                     "comentario": "comentario de suaci", "estado": "estado sap"},
    "CORTE DE RAIZ": {"direccion": "direccion", "aviso": "aviso", "fecha": "fecha de aviso",
                      "comentario": "comentario", "estado": "estado sap"},
    "PLANTACIONES": {"direccion": "direccion", "aviso": "aviso", "fecha": "fecha",
                     "comentario": "comentario", "estado": "estado sap"},
    INTERVENCION: {"direccion": "direccion", "aviso": "aviso", "fecha": "fecha de ingreso sap",
                   "comentario": "comentario del vecino"},
}
ESTADO_INICIAL = "INIC"
FILAS_HEADER_POSIBLES = (1, 2, 3)

# Corte de raíz: la fecha que importa es "Modificado el" (les derivan reclamos
# viejos). Alexis, 14/12; Jonathan eligió escribirla también (14/12).
SOLAPAS_POR_MODIFICADO = ("CORTE DE RAIZ",)

# Avisos: S + 8 dígitos / año (SUACI) o numéricos de 8 a 12 dígitos (OF, RE).
RE_AVISO_S = re.compile(r"S\d{8}/\d{2}", re.IGNORECASE)
RE_AVISO_NUM = re.compile(r"(?<![\d/])\d{8,12}(?![\d/])")

MEMORIA = Path("bajada_reclamos_cargados.json")
ESTADO = Path("bajada_reclamos_estado.json")


def norm(s) -> str:
    s = unicodedata.normalize("NFKD", str(s or ""))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " ".join(s.lower().split())


# ---------------------------------------------------------------------------
# Reglas
# ---------------------------------------------------------------------------

def solapa_de(texto_codigo: str) -> Optional[str]:
    return MAPEO.get(norm(texto_codigo))


def fecha_de(medida, solapa: str) -> Optional[date]:
    """La fecha del reclamo para esa solapa: decide si es nuevo y es la que se escribe."""
    if solapa in SOLAPAS_POR_MODIFICADO and medida.modificado:
        return medida.modificado
    return medida.fecha_aviso


def ultimo_dia_habil(hoy: date) -> date:
    d = hoy - timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def inicio_ventana(estado: dict, hoy: date) -> date:
    """Desde qué fecha un reclamo es "nuevo".

    El día de la última bajada que terminó bien, menos un día de margen (un
    aviso cargado a las 23:59 entra con la fecha de ese día). Sin bajada previa:
    el último día hábil, que es lo que mira Alexis ("me fijo los reclamos que
    entraron ayer, el sábado y el viernes").
    """
    ultima = estado.get("ultima_ok")
    if ultima:
        return datetime.fromisoformat(ultima).date() - timedelta(days=1)
    return ultimo_dia_habil(hoy)


def avisos_de_texto(texto: str, numericos: bool = False) -> set[str]:
    s = (texto or "").upper()
    out = {m.upper() for m in RE_AVISO_S.findall(s)}
    if numericos:
        out |= set(RE_AVISO_NUM.findall(s))
    return out


@dataclass
class Reclamo:
    aviso: str
    solapa: str
    direccion: str
    fecha: Optional[date]
    clase: str
    comentario: str = ""

    def ident(self) -> str:
        return f"{self.aviso} ({self.direccion or 'sin direccion'})"


@dataclass
class Seleccion:
    nuevos: list[Reclamo] = field(default_factory=list)
    ya_en_drive: int = 0
    con_orden: int = 0
    viejos: int = 0
    sin_solapa: dict[str, int] = field(default_factory=dict)


def seleccionar(medidas, desde: date, conocidos: set[str]) -> Seleccion:
    """Los reclamos nuevos, uno por aviso, en el orden de la lista."""
    sel = Seleccion()
    vistos: set[str] = set()
    for m in medidas:
        aviso = m.aviso.strip().upper()
        if not aviso or aviso in vistos:
            continue                  # un aviso con varias medidas sale varias veces
        solapa = solapa_de(m.texto_codigo)
        if solapa is None:
            sel.sin_solapa[m.texto_codigo or "(sin texto)"] = sel.sin_solapa.get(
                m.texto_codigo or "(sin texto)", 0) + 1
            continue
        f = fecha_de(m, solapa)
        if f is None or f < desde:
            sel.viejos += 1
            continue
        vistos.add(aviso)
        if aviso in conocidos:
            sel.ya_en_drive += 1
            continue
        if m.orden:
            sel.con_orden += 1
            continue
        sel.nuevos.append(Reclamo(aviso=aviso, solapa=solapa, direccion=m.descripcion.strip(),
                                  fecha=f, clase=m.clase))
    return sel


# ---------------------------------------------------------------------------
# Drive
# ---------------------------------------------------------------------------

def get_spreadsheet():
    # El de puntuales: carga el .env (nombre real del Sheet y credenciales).
    from drive_client import _get_spreadsheet
    return _get_spreadsheet()


def titulo_real(ss, solapa: str) -> str:
    if solapa != INTERVENCION:
        return solapa
    hojas = [w.title for w in ss.worksheets()
             if norm(w.title).startswith(PREFIJO_INTERVENCION)]
    if len(hojas) != 1:
        raise RuntimeError(f"esperaba una sola solapa que empiece con 'Problemas de "
                           f"intervención' y hay {len(hojas)}: {hojas}")
    return hojas[0]


def avisos_en_drive(ss) -> set[str]:
    """Todos los avisos que aparecen en el Sheet, en cualquier solapa.

    Anti-duplicado: si el aviso ya está en cualquier lado (la solapa activa, un
    HISTORIAL, otra prestación porque se derivó), no se baja. Los `S…/26` se
    buscan en cualquier celda; los numéricos (OF, RE) sólo en las columnas que
    se llaman "aviso", porque en otras hay números de orden.
    """
    titulos = [w.title for w in ss.worksheets()]
    rangos = [f"'{t}'" for t in titulos]
    resp = ss.values_batch_get(rangos)
    avisos: set[str] = set()
    for vr in resp.get("valueRanges", []):
        filas = vr.get("values", [])
        cols_aviso = set()
        for fila in filas[:3]:
            for i, h in enumerate(fila):
                if norm(h) == "aviso":
                    cols_aviso.add(i)
        for fila in filas:
            for i, celda in enumerate(fila):
                avisos |= avisos_de_texto(celda, numericos=(i in cols_aviso))
    return avisos


@dataclass
class Layout:
    fila_header: int          # 1-based
    cols: dict[str, int]      # campo -> índice 0-based


def resolver_layout(solapa: str, filas: list[list[str]]) -> tuple[Optional[Layout], str]:
    """Ubica la fila de headers (la que tiene 'Aviso') y cada campo por nombre."""
    pedidos = CAMPOS[solapa]
    for fh in FILAS_HEADER_POSIBLES:
        if fh > len(filas):
            break
        fila = [norm(h) for h in filas[fh - 1]]
        if fila.count("aviso") != 1:
            continue
        cols = {}
        for campo, header in pedidos.items():
            if fila.count(header) != 1:
                return None, (f"{solapa}: el header '{header}' aparece {fila.count(header)} "
                              f"veces en la fila {fh}")
            cols[campo] = fila.index(header)
        return Layout(fh, cols), ""
    return None, f"{solapa}: no encontré la fila de headers con 'Aviso' (filas 1 a 3)"


def _celda(r: list[str], i: int) -> str:
    return r[i].strip() if i < len(r) else ""


def proxima_fila_libre(filas: list[list[str]], layout: Layout) -> int:
    """La fila siguiente a la última con dirección o aviso.

    Sólo esas dos: varias solapas traen filas vacías preparadas (INIC, el nº de
    PLANTACIONES, el Oficio de CORTE DE RAIZ, la fórmula de la fecha límite) y
    eso no cuenta como fila usada.
    """
    ultima = layout.fila_header
    usadas = (layout.cols["direccion"], layout.cols["aviso"])
    for n, r in enumerate(filas[layout.fila_header:], start=layout.fila_header + 1):
        if any(_celda(r, i) for i in usadas):
            ultima = n
    return ultima + 1


PREFIJO_FECHA_LIMITE = "fecha limite"
RE_REF_CELDA = re.compile(r"(\$?[A-Z]{1,3})(\$?)(\d+)\b")


def col_fecha_limite(filas: list[list[str]], layout: Layout) -> Optional[int]:
    """La 'Fecha limite' que se calcula de la fecha de aviso: en las cinco
    solapas es la columna JUSTO a la derecha de la fecha (CORTE DE RAIZ tiene
    además 'Fecha limite de ejecución', más lejos: buscar por prefijo solo no
    alcanza). Si a la derecha no dice 'Fecha limite…', None: no se toca nada."""
    c = layout.cols.get("fecha")
    if c is None or layout.fila_header > len(filas):
        return None
    hs = filas[layout.fila_header - 1]
    return c + 1 if c + 1 < len(hs) and norm(hs[c + 1]).startswith(PREFIJO_FECHA_LIMITE) else None


def ajustar_formula(formula: str, de: int, a: int) -> str:
    """La fórmula de la fila `de` llevada a la fila `a`, como al copiarla para
    abajo en el Sheet: cambian las referencias relativas a la fila `de` (`E387`),
    no las absolutas (`E$2`) ni las de otras filas."""
    def cambio(m: re.Match) -> str:
        col, abs_fila, n = m.group(1), m.group(2), int(m.group(3))
        return f"{col}{abs_fila}{a}" if not abs_fila and n == de else m.group(0)
    return RE_REF_CELDA.sub(cambio, formula)


FILAS_BUSCAR_FORMULA = 10


def _completar_fecha_limite(ws, filas, layout: Layout, fila: int) -> None:
    """En CORTE DE RAIZ y EXTRACCIONES la fórmula de la fecha límite (`=E{n}+35`,
    `=F{n}+20`) la copia Alexis fila por fila: en las filas vacías no está
    (14/12/2026). Si la celda está vacía, se copia la fórmula de la fila más
    cercana de arriba que la tenga (hasta `FILAS_BUSCAR_FORMULA`: una fila cargada
    a mano sin fórmula, como CARCANO Y NOBLE en EXTRACCIONES, no corta la cadena),
    ajustada a la fila nueva. Nunca se pisa ni se inventa un valor."""
    from _estructura import col_letra
    c = col_fecha_limite(filas, layout)
    if c is None or fila - 1 <= layout.fila_header:
        return
    letra = col_letra(c + 1)
    desde = max(layout.fila_header + 1, fila - FILAS_BUSCAR_FORMULA)
    celdas = ws.get(f"{letra}{desde}:{letra}{fila}", value_render_option="FORMULA")
    valores = [str(r[0]).strip() if r else "" for r in celdas]
    valores += [""] * (fila - desde + 1 - len(valores))
    if valores[-1]:
        return
    for n in range(fila - 1, desde - 1, -1):
        formula = valores[n - desde]
        if formula.startswith("="):
            ws.update(range_name=f"{letra}{fila}", values=[[ajustar_formula(formula, n, fila)]],
                      value_input_option="USER_ENTERED")
            return


def escribir_reclamo(ss, rec: Reclamo) -> int:
    """Agrega el reclamo al final de su solapa. Devuelve la fila. Relee antes y después."""
    from _estructura import col_letra
    ws = ss.worksheet(titulo_real(ss, rec.solapa))
    filas = ws.get_all_values()
    layout, error = resolver_layout(rec.solapa, filas)
    if layout is None:
        raise RuntimeError(error)
    # Releído justo antes: si alguien lo cargó mientras tanto, no se duplica.
    col_aviso = layout.cols["aviso"]
    for n, r in enumerate(filas[layout.fila_header:], start=layout.fila_header + 1):
        if rec.aviso in avisos_de_texto(_celda(r, col_aviso), numericos=True):
            logger.info(f"{rec.ident()}: ya estaba en {ws.title} (fila {n}), no se copia")
            return n
    fila = proxima_fila_libre(filas, layout)
    if fila > ws.row_count:
        ws.add_rows(fila - ws.row_count)
    actual = filas[fila - 1] if fila - 1 < len(filas) else []
    for campo in ("direccion", "aviso", "comentario"):
        if _celda(actual, layout.cols[campo]):
            raise RuntimeError(f"{rec.ident()}: la fila {fila} de {ws.title} tiene algo en "
                               f"'{campo}' — no la piso")

    def rango(campo: str) -> str:
        return f"{col_letra(layout.cols[campo] + 1)}{fila}"

    textos = [{"range": rango("direccion"), "values": [[rec.direccion]]},
              {"range": rango("aviso"), "values": [[rec.aviso]]}]
    if rec.comentario:
        textos.append({"range": rango("comentario"), "values": [[rec.comentario]]})
    if "estado" in layout.cols and not _celda(actual, layout.cols["estado"]):
        textos.append({"range": rango("estado"), "values": [[ESTADO_INICIAL]]})
    # Textos tal cual (RAW): un comentario que empieza con '=' o '+' no es fórmula.
    ws.batch_update(textos, value_input_option="RAW")
    if rec.fecha:
        # La fecha como la tipea Alexis (USER_ENTERED, locale es_AR): queda fecha
        # y la fórmula de la fecha límite la toma.
        ws.batch_update([{"range": rango("fecha"),
                          "values": [[rec.fecha.strftime("%d/%m/%Y")]]}],
                        value_input_option="USER_ENTERED")
    _completar_fecha_limite(ws, filas, layout, fila)
    # Verificar releyendo: el OK de la API no es evidencia.
    r = ws.row_values(fila)
    if _celda(r, col_aviso).upper() != rec.aviso:
        raise RuntimeError(f"{rec.ident()}: lo escribí en {ws.title} fila {fila} pero al "
                           f"releer el aviso dice '{_celda(r, col_aviso)}'")
    return fila


# ---------------------------------------------------------------------------
# Memoria y estado
# ---------------------------------------------------------------------------

def leer_json(ruta: Path) -> dict:
    if not ruta.exists():
        return {}
    return json.loads(ruta.read_text(encoding="utf-8"))


def guardar_json(ruta: Path, datos: dict) -> None:
    tmp = ruta.with_suffix(".tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(ruta)


# ---------------------------------------------------------------------------
# Estructura (la usa `..\_alertas\verificar_sheet.py` antes de entrar a SAP)
# ---------------------------------------------------------------------------

def get_sheet_instance():
    """El Spreadsheet entero: la bajada escribe en cinco solapas."""
    return get_spreadsheet()


def verificar_estructura(ss) -> list[str]:
    """Problemas de headers en las cinco solapas destino ([] = OK)."""
    problemas = []
    for solapa in CAMPOS:
        try:
            ws = ss.worksheet(titulo_real(ss, solapa))
            layout, error = resolver_layout(solapa, ws.get_values("A1:AZ3"))
        except Exception as e:
            problemas.append(f"{solapa}: {e}")
            continue
        if layout is None:
            problemas.append(error)
    return problemas
