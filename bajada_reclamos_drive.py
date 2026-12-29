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


def destino_que_cubre(titulo: str) -> Optional[str]:
    """La solapa destino cuya prestación tiene la solapa `titulo` (incluye historiales).

    Regla de Alexis (29/12/2026): "en cada pestaña debería figurar el reclamo según la
    prestación que tiene". Un aviso sólo está repetido si ya figura en una solapa de SU
    prestación. RUBRO B es plantaciones (6.10) y PODA / EMERGENCIAS PODA son poda (6.06):
    si está ahí, no se agrega a PLANTACIONES ni a PUNTUALES. None: la solapa no es de
    ninguna prestación (SLA, RU, EEVV, RECLAMOS…) y no cuenta.
    """
    t = norm(titulo)
    if "intervencion" in t:
        return INTERVENCION
    if "extraccion" in t:
        return "EXTRACCIONES"
    if "corte de raiz" in t or t.startswith(("historial cr", "cdr")):
        return "CORTE DE RAIZ"
    if "plantaciones" in t or "rubro b" in t:
        return "PLANTACIONES"
    if "puntuales" in t or "poda" in t:
        return "PUNTUALES"
    return None


def fecha_de(medida, solapa: str) -> Optional[date]:
    """La fecha que se escribe en esa solapa."""
    if solapa in SOLAPAS_POR_MODIFICADO and medida.modificado:
        return medida.modificado
    return medida.fecha_aviso


def ultimo_movimiento(medida) -> Optional[date]:
    """La más nueva entre la fecha de aviso y "Modificado el": decide si es nuevo. Un
    reclamo viejo al que le cambian la prestación entra por la fecha de modificación."""
    return max((f for f in (medida.fecha_aviso, medida.modificado) if f), default=None)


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
    tambien_en: list[str] = field(default_factory=list)   # otras prestaciones donde ya figura
    cambio_de: list[str] = field(default_factory=list)    # de ésas, las que ya no tiene en SAP

    def ident(self) -> str:
        return f"{self.aviso} ({self.direccion or 'sin direccion'})"


@dataclass
class Seleccion:
    nuevos: list[Reclamo] = field(default_factory=list)
    ya_en_drive: int = 0
    con_orden: int = 0
    viejos: int = 0
    sin_solapa: dict[str, int] = field(default_factory=dict)


def seleccionar(medidas, desde: date, conocidos: dict[str, set[str]]) -> Seleccion:
    """Los reclamos nuevos, uno por aviso y solapa, en el orden de la lista.
    `conocidos`: por solapa destino, los avisos que ya figuran en su prestación."""
    sel = Seleccion()
    vistos: set[tuple[str, str]] = set()
    vigentes: dict[str, set[Optional[str]]] = {}
    for m in medidas:
        vigentes.setdefault(m.aviso.strip().upper(), set()).add(solapa_de(m.texto_codigo))
    for m in medidas:
        aviso = m.aviso.strip().upper()
        if not aviso:
            continue
        solapa = solapa_de(m.texto_codigo)
        if (aviso, solapa) in vistos:
            continue                  # un aviso con varias medidas sale varias veces
        if solapa is None:
            sel.sin_solapa[m.texto_codigo or "(sin texto)"] = sel.sin_solapa.get(
                m.texto_codigo or "(sin texto)", 0) + 1
            continue
        movimiento = ultimo_movimiento(m)
        if movimiento is None or movimiento < desde:
            sel.viejos += 1
            continue
        vistos.add((aviso, solapa))
        if aviso in conocidos.get(solapa, ()):
            sel.ya_en_drive += 1
            continue
        if m.orden:
            sel.con_orden += 1
            continue
        tambien_en = [s for s, av in conocidos.items() if aviso in av]
        sel.nuevos.append(Reclamo(aviso=aviso, solapa=solapa, direccion=m.descripcion.strip(),
                                  fecha=fecha_de(m, solapa), clase=m.clase,
                                  tambien_en=tambien_en,
                                  # Con las dos prestaciones abiertas a la vez no cambió: se sumó.
                                  cambio_de=[s for s in tambien_en if s not in vigentes[aviso]]))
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


def avisos_en_drive(ss) -> dict[str, set[str]]:
    """Los avisos que ya figuran en el Sheet, por solapa destino (`destino_que_cubre`).

    Anti-duplicado: si el aviso ya está en una solapa de su prestación (la activa o
    un HISTORIAL), no se baja. En otra prestación no cuenta: si se la cambiaron, va
    también a la nueva (Alexis, 29/12/2026). Los `S…/26` se buscan en cualquier
    celda; los numéricos (OF, RE) sólo en las columnas que se llaman "aviso",
    porque en otras hay números de orden.
    """
    avisos: dict[str, set[str]] = {solapa: set() for solapa in CAMPOS}
    titulos = [w.title for w in ss.worksheets() if destino_que_cubre(w.title)]
    rangos = [f"'{t}'" for t in titulos]
    resp = ss.values_batch_get(rangos)
    for titulo, vr in zip(titulos, resp.get("valueRanges", [])):
        destino = avisos[destino_que_cubre(titulo)]
        filas = vr.get("values", [])
        cols_aviso = set()
        for fila in filas[:3]:
            for i, h in enumerate(fila):
                if norm(h) == "aviso":
                    cols_aviso.add(i)
        for fila in filas:
            for i, celda in enumerate(fila):
                destino |= avisos_de_texto(celda, numericos=(i in cols_aviso))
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
# La fila de la prestación anterior
# ---------------------------------------------------------------------------

# Las solapas vivas donde puede estar la fila vieja (los historiales no se tocan).
SOLAPAS_ANOTABLES = (*CAMPOS, "RUBRO B", "PODA", "EMERGENCIAS PODA")
# En PLANTACIONES este texto EXACTO es lo que hace cargar la reposición
# (`reposiciones_client.OBSERVACION_REPOSICION`): agregarle algo la frenaría.
OBSERVACION_INTOCABLE = "reposicion realizada"


def nota_cambio(solapa: str) -> str:
    """Lo que se anota en Observaciones de la fila vieja (Jonathan, 29/12/2026).
    `drive_client.MARCA_CAMBIO_PRESTACION` la reconoce: no cambiar la redacción sola."""
    destino = "Problemas de intervención" if solapa == INTERVENCION else solapa
    return f"Cambiado de prestación a {destino}"


def anotar_cambio(ss, rec: Reclamo) -> list[str]:
    """Agrega `nota_cambio` al final de Observaciones en la fila del aviso de cada
    prestación que dejó de tener. No borra lo que haya ni toca otra columna. Con varias
    posiciones, sólo la primera fila. Devuelve qué hizo, para el log."""
    from _estructura import col_letra
    hecho = []
    nota = nota_cambio(rec.solapa)
    for solapa in SOLAPAS_ANOTABLES:
        if (destino_que_cubre(solapa) or solapa) not in rec.cambio_de:
            continue
        ws = ss.worksheet(titulo_real(ss, solapa))
        filas = ws.get_all_values()
        fh = next((n for n in FILAS_HEADER_POSIBLES if n <= len(filas)
                   and "observaciones" in [norm(h) for h in filas[n - 1]]), None)
        if fh is None:
            raise RuntimeError(f"{ws.title}: no encontré el header 'Observaciones' (filas 1 a 3)")
        header = [norm(h) for h in filas[fh - 1]]
        # Hay solapas con dos 'Observaciones': la del relevamiento es la primera.
        col = header.index("observaciones")
        cols_aviso = [i for i, h in enumerate(header) if h == "aviso"][:1]
        for n, r in enumerate(filas[fh:], start=fh + 1):
            celdas = [_celda(r, i) for i in cols_aviso] if cols_aviso else r
            avisos = set().union(*(avisos_de_texto(c, numericos=bool(cols_aviso)) for c in celdas))
            if rec.aviso not in avisos:
                continue
            actual = _celda(r, col)
            if norm(nota) in norm(actual):
                hecho.append(f"{ws.title} fila {n}: ya estaba anotado")
            elif norm(actual) == OBSERVACION_INTOCABLE:
                hecho.append(f"{ws.title} fila {n}: dice '{actual}', no se toca")
            else:
                texto = nota + (f" ({rec.aviso})" if len(avisos) > 1 else "")
                nuevo = f"{actual} - {texto}" if actual else texto
                ws.batch_update([{"range": f"{col_letra(col + 1)}{n}", "values": [[nuevo]]}],
                                value_input_option="RAW")
                releida = ws.row_values(n)
                if norm(nota) not in norm(_celda(releida, col)) or rec.aviso not in " ".join(releida).upper():
                    raise RuntimeError(f"{ws.title} fila {n}: escribí la nota y al releer no está")
                hecho.append(f"{ws.title} fila {n}: '{texto}'")
            break
    return hecho


# ---------------------------------------------------------------------------
# Memoria y estado
# ---------------------------------------------------------------------------

def leer_json(ruta: Path) -> dict:
    if not ruta.exists():
        return {}
    return json.loads(ruta.read_text(encoding="utf-8"))


def solapas_en_memoria(registro: dict) -> list[str]:
    """A qué solapas ya se copió ese aviso (`antes`: si cambió de prestación)."""
    return registro.get("antes", []) + [registro["solapa"]]


def sumar_memoria(conocidos: dict[str, set[str]], memoria: dict) -> dict[str, set[str]]:
    """Lo ya copiado no se vuelve a copiar a esa solapa aunque hayan borrado la fila."""
    for aviso, registro in memoria.items():
        for solapa in solapas_en_memoria(registro):
            conocidos.setdefault(solapa, set()).add(aviso)
    return conocidos


def recordar(memoria: dict, aviso: str, solapa: str, fila: int, ahora: datetime) -> None:
    antes = [s for s in solapas_en_memoria(memoria[aviso]) if s != solapa] if aviso in memoria else []
    memoria[aviso] = {"solapa": solapa, "fila": fila, "fecha": ahora.isoformat(timespec="seconds")}
    if antes:
        memoria[aviso]["antes"] = antes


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
