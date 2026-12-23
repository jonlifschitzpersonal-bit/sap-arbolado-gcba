"""
=============================================================================
FLUJO PODA LINEAL — NO MEZCLAR CON PUNTUALES NI CON PUNTUALES SIN AVISO
=============================================================================

Lee la solapa PODA del Drive y arma las órdenes de poda lineal (podas
planificadas por corredor). Paso a paso de Guido en la videollamada del
11/12/2026 (`docs/transcripcion-videollamada-guido.md`, "Poda lineal"):

  - Una fila = un árbol. Se carga cuando tiene el MES DE LIQUIDACIÓN (col Z):
    "cuando esté con el mes de liquidación de la columna Z" (Guido). Cualquier
    mes: Alexis filtra por mes al liquidar.
  - Una orden = una CALLE + CUADRA (centena de la chapa). Guido no lo dijo: es
    como están armadas las órdenes manuales de la solapa (90 de 96 al 13/12/2026;
    las otras 6 son celdas sucias). Se confirma con Guido.
  - Operaciones: todas las claves de la col AE (poda) y después las de la AF
    (retiro de poda), en el orden de las filas.

Lo que NO se carga y va al informe de Guido (con el dato del caso):
  - fila con mes y sin clave de poda (AE vacía) o sin clave de retiro (AF);
  - chapa que no es un número (no se sabe de qué cuadra es);
  - mes que no se entiende;
  - fila con aviso en la col A (~10 %, "el proceso es igual" según Guido, pero la
    rama con aviso no está calibrada todavía);
  - cuadra que ya tiene una orden de ese mes en la col E (una orden de más se
    liquida y se paga).
La clave de poda '-' es el valor que deja la fórmula de Ale cuando el árbol no
se poda: esa fila no es candidata y no se avisa.

Las columnas se leen por NOMBRE de header (fila 2), nunca por posición. Si falta
un header o está repetido, el flujo frena (`resolver_columnas`).

Escritura al Drive: col ARRE, col ARME y col Estado SAP (REOK), por contenido
(calle + chapa + clave AE), con el nº de fila sólo como atajo.

ÓRDENES QUE YA EXISTEN (`agrupar_existentes`, Alexis 22/12/2026): la carga de
órdenes (`main_carga_poda_lineal.py`) deja la cuadra con ARRE + ARME en OPER y
sin mes. Cuando Alexis le pone el mes de liquidación, se acepta ese ARME en IW32
con lo ejecutado ("todos estos hay que aceptarlos, nada más que en este caso ya
la orden la tiene generada"). Se agrupa por ARME: la ARRE muchas veces está sólo
en la primera fila de la cuadra. Un árbol con mes y sin nº va en la orden de su
cuadra (`ordenes_de_su_cuadra`): poda lineal es por cuadra.
"""

from __future__ import annotations

import calendar
import json
import logging
import os
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Optional

import gspread
from dotenv import load_dotenv
from gspread.utils import rowcol_to_a1

load_dotenv()   # SPREADSHEET_NAME y credenciales, igual que drive_client

logger = logging.getLogger(__name__)

SHEET_NAME = "PODA"
FILA_HEADER = 2
FILA_PRIMER_DATO = 3

# Estado final de la col "Estado SAP": el ARME queda aceptado, igual que las
# órdenes manuales de la solapa (REOK).
ESTADO_FINAL = "REOK"

# Clave de poda que deja la fórmula del Drive cuando el árbol no lleva poda.
SIN_CLAVE = "-"

# Estado SAP de una orden creada y sin aceptar (la deja la carga de órdenes).
ESTADO_ABIERTA = "OPER"

# Columnas que usa el flujo -> header esperado (se compara normalizado).
HEADERS = {
    "aviso": "aviso",
    "calle": "Calle",
    "chapa": "Chapa",
    "arre": "ARRE",
    "arme": "ARME",
    "estado": "Estado SAP",
    "mes": "Mes de Liquidación",
    "clave_poda": "clave modelo",
    "clave_retiro": "Clave modelo RP",
}

MESES_ES = ["", "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
            "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def _normalizar(texto: str) -> str:
    if not texto:
        return ""
    nfkd = unicodedata.normalize("NFKD", str(texto))
    sin_tildes = "".join(c for c in nfkd if not unicodedata.combining(c))
    return " ".join(sin_tildes.lower().replace("\n", " ").split())


def calle_normalizada(calle: str) -> str:
    """Para agrupar: sin tildes, minúsculas, sin 'av.'/'avenida' ni puntuación."""
    s = _normalizar(calle)
    s = re.sub(r"\b(av|avda|avenida)\b\.?", " ", s)
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    return " ".join(s.split())


def chapa_numero(chapa: str) -> Optional[int]:
    """La chapa como número, o None si no es un número limpio ('3131', ' 3131 ')."""
    s = (chapa or "").strip()
    return int(s) if s.isdigit() else None


def periodo_de(mes: str, hoy: Optional[date] = None) -> tuple[str, str, str]:
    """(fecha_ini 'DD.MM.AAAA', fecha_fin, 'MM/AAAA') del mes de liquidación.

    Un mes posterior al de hoy es del año pasado (en enero, 'diciembre' es el
    diciembre anterior). Un mes que no se reconoce levanta: no se adivina.
    """
    hoy = hoy or date.today()
    nombre = _normalizar(mes)
    if nombre not in MESES_ES[1:]:
        raise ValueError(f"mes de liquidación no reconocido: '{mes}'")
    m = MESES_ES.index(nombre)
    anio = hoy.year if m <= hoy.month else hoy.year - 1
    ultimo = calendar.monthrange(anio, m)[1]
    return f"01.{m:02d}.{anio}", f"{ultimo:02d}.{m:02d}.{anio}", f"{m:02d}/{anio}"


def ident_caso(row_index: int, calle: str = "", chapa: str = "") -> str:
    """'Fila 1190 (Av. Figueroa Alcorta 3499)' — siempre con el dato del caso.

    El nº de fila solo no identifica nada: para cuando alguien lee el informe,
    esa fila ya es otra.
    """
    direccion = " ".join(f"{calle} {chapa}".split())
    return f"Fila {row_index} ({direccion})" if direccion else f"Fila {row_index}"


# ---------------------------------------------------------------------------
# Columnas por nombre
# ---------------------------------------------------------------------------

class EstructuraCambiada(Exception):
    """Falta un header o está repetido: el flujo no sabe qué columna leer."""


def resolver_columnas(header_row: list[str]) -> dict[str, int]:
    """{campo: índice 0-based} buscando cada header por nombre en la fila 2.

    Frena si falta alguno o si aparece más de una vez (leer la columna
    equivocada falla en silencio: ya costó dos apagones en otros flujos).
    """
    normal = [_normalizar(h) for h in header_row]
    cols, problemas = {}, []
    for campo, header in HEADERS.items():
        idx = [i for i, h in enumerate(normal) if h == _normalizar(header)]
        if not idx:
            problemas.append(f"no encuentro la columna '{header}' en la fila {FILA_HEADER}")
        elif len(idx) > 1:
            letras = ", ".join(rowcol_to_a1(1, i + 1)[:-1] for i in idx)
            problemas.append(f"la columna '{header}' aparece más de una vez ({letras})")
        else:
            cols[campo] = idx[0]
    if problemas:
        raise EstructuraCambiada("; ".join(problemas))
    return cols


# ---------------------------------------------------------------------------
# Modelo
# ---------------------------------------------------------------------------

@dataclass
class FilaPoda:
    row_index: int
    aviso: str
    calle: str
    chapa: str
    arre: str
    arme: str
    estado: str
    mes: str
    clave_poda: str
    clave_retiro: str
    chapa_orden: str = ""        # la de la 1ª fila de la orden, si ésta no trae chapa

    def ident(self) -> str:
        return ident_caso(self.row_index, self.calle, self.chapa)

    @property
    def altura_calle(self) -> Optional[int]:
        """La altura que ya trae la dirección ('Av. Costanera Rafael Obligado 1055'
        → 1055): un lugar sin numeración, donde la chapa numera árboles (1, 2, 3…)."""
        m = re.search(r"\s(\d{3,})$", self.calle or "")
        return int(m.group(1)) if m else None

    @property
    def cuadra(self) -> Optional[int]:
        if self.altura_calle is not None:
            return self.altura_calle // 100
        n = chapa_numero(self.chapa or self.chapa_orden)
        return None if n is None else n // 100

    @property
    def calle_sin_altura(self) -> str:
        return re.sub(r"\s\d{3,}$", "", self.calle or "") if self.altura_calle else self.calle

    @property
    def destinatario(self) -> str:
        """La "altura" de la operación de poda: la chapa del árbol; sin numeración,
        la de la dirección redondeada (Alexis, 17/12/2026: "Costanera Rafael
        Obligado 1000 … una situación particular en donde no hay numeración")."""
        if self.altura_calle is not None:
            return str(self.cuadra * 100)
        return self.chapa or self.chapa_orden


@dataclass
class OrdenPoda:
    """Una orden a crear: los árboles de una calle + cuadra, de un mismo mes."""
    filas: list[FilaPoda] = field(default_factory=list)

    @property
    def principal(self) -> FilaPoda:
        return self.filas[0]

    def ident(self) -> str:
        return self.principal.ident()

    @property
    def mes(self) -> str:
        return self.principal.mes

    def periodo(self) -> tuple[str, str, str]:
        return periodo_de(self.mes)

    def titulo_base(self) -> str:
        """'Zabala 2200': calle + la CUADRA redondeada a la centena, no la chapa del árbol.

        Alexis, 17/12/2026, sobre la primera orden ('Zabala 2278'): "como es poda de
        corredor tiene que ser de 100 en 100". El destinatario de cada operación sí
        sigue siendo la chapa de su árbol. Sin numeración (la dirección ya trae la
        altura: 'Av. Costanera Rafael Obligado 1055', árboles 1, 2, 3…) va la de la
        dirección redondeada: 'Av. Costanera Rafael Obligado 1000' (Alexis, 17/12).
        """
        f = self.principal
        altura = f.chapa if not f.cuadra else str(f.cuadra * 100)
        return " ".join(f"{f.calle_sin_altura} {altura}".split())

    def claves_poda(self) -> list[str]:
        return [f.clave_poda for f in self.filas]

    def claves_retiro(self) -> list[str]:
        return [f.clave_retiro for f in self.filas]

    def operaciones(self) -> list[str]:
        """Todas las AE en orden de fila y después todas las AF (Guido + orden real)."""
        return self.claves_poda() + self.claves_retiro()

    def clave_registro(self) -> str:
        """Identidad estable de la orden para la memoria anti-duplicado."""
        f = self.principal
        return f"{_normalizar(f.mes)} :: {calle_normalizada(f.calle)} :: {f.cuadra}"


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


def _fila_de(row: list[str], row_index: int, cols: dict[str, int]) -> FilaPoda:
    def col(campo: str) -> str:
        i = cols[campo]
        return " ".join(row[i].split()) if i < len(row) else ""
    return FilaPoda(
        row_index=row_index,
        aviso=col("aviso"), calle=col("calle"), chapa=col("chapa"),
        arre=col("arre"), arme=col("arme"), estado=col("estado").upper(),
        mes=col("mes"), clave_poda=col("clave_poda").upper(),
        clave_retiro=col("clave_retiro").upper(),
    )


# ---------------------------------------------------------------------------
# Lectura y agrupado
# ---------------------------------------------------------------------------

def _disparador_carga() -> str:
    """La marca de la carga de órdenes (`carga_poda_lineal_client.DISPARADOR`): si
    la cuadra ya tiene mes, no espera la carga — se crea y se acepta directo
    (Alexis, 22/12/2026: "como tiene el mes de liquidación, la vamos a aceptar")."""
    from carga_poda_lineal_client import DISPARADOR
    return (DISPARADOR or "").upper() or "\0"


def agrupar(all_rows: list[list[str]]) -> tuple[list[OrdenPoda], list[str]]:
    """(órdenes a crear, avisos para el informe). Sin Drive: se testea con listas.

    Frena con `EstructuraCambiada` si los headers no están.
    """
    if len(all_rows) < FILA_HEADER:
        raise EstructuraCambiada(f"la solapa {SHEET_NAME} no tiene fila de headers")
    cols = resolver_columnas(all_rows[FILA_HEADER - 1])
    filas = [_fila_de(r, i + 1, cols) for i, r in enumerate(all_rows)
             if i + 1 >= FILA_PRIMER_DATO]

    # Cuadras que ya tienen orden de ese mes (col ARRE con número).
    con_orden: dict[tuple, str] = {}
    for f in filas:
        if f.arre and f.mes and f.cuadra is not None:
            con_orden.setdefault((_normalizar(f.mes), calle_normalizada(f.calle), f.cuadra), f.arre)
    de_otra_orden = ordenes_de_su_cuadra(filas)

    avisos: list[str] = []
    ordenes: dict[tuple, OrdenPoda] = {}
    for f in filas:
        if not f.calle or not f.mes or f.arre or f.arme:
            continue                          # sin dirección, sin mes o ya cargada
        if f.clave_poda == SIN_CLAVE:
            continue                          # árbol sin poda (fórmula del Drive)
        if f.row_index in de_otra_orden:
            continue                          # va en la orden de su cuadra: `agrupar_existentes`
        if f.estado and f.estado != _disparador_carga():
            # Estado SAP completo sin nº de orden: cargada a mano sin anotar la ARRE
            # (Nicaragua 5826, Cabrera 4907, Thames 1547 al 13/12/2026). Cargarla de
            # nuevo sería una orden de más, que se liquida y se paga.
            avisos.append(f"{f.ident()}: el Estado SAP dice {f.estado} pero la col ARRE está "
                          f"vacía — parece cargada a mano sin anotar la orden; no se carga. "
                          f"Anotar el nº de orden en la col ARRE")
            continue
        if _normalizar(f.mes) not in MESES_ES[1:]:
            avisos.append(f"{f.ident()}: el mes de liquidación dice \"{f.mes}\", que no es "
                          f"un mes — no se sabe en qué mes va la orden, no se carga")
            continue
        if f.aviso:
            avisos.append(f"{f.ident()}: la fila trae el reclamo {f.aviso} y la IA todavía "
                          f"no carga poda lineal desde un reclamo — no se carga; cargarla a mano")
            continue
        faltan = [n for n, v in (("clave modelo (col de poda)", f.clave_poda),
                                 ("clave modelo RP (retiro)", f.clave_retiro)) if not v]
        if faltan:
            avisos.append(f"{f.ident()}: falta la {' y la '.join(faltan)} — no se carga "
                          f"hasta que se complete en el Drive")
            continue
        if f.cuadra is None:
            avisos.append(f"{f.ident()}: la chapa \"{f.chapa}\" no es un número — no se sabe "
                          f"de qué cuadra es, no se carga hasta que se corrija")
            continue
        clave = (_normalizar(f.mes), calle_normalizada(f.calle), f.cuadra)
        if clave in con_orden:
            avisos.append(f"{f.ident()}: esa cuadra ya tiene la orden {con_orden[clave]} de "
                          f"{f.mes} — no se crea otra; si este árbol va en esa orden, "
                          f"hay que agregarlo a mano")
            continue
        ordenes.setdefault(clave, OrdenPoda()).filas.append(f)
    return list(ordenes.values()), avisos


@dataclass
class OrdenExistente(OrdenPoda):
    """Un ARME que ya existe (de la carga) y hay que aceptar con lo ejecutado.

    `filas` = las filas de ÁRBOLES con ese ARME (dan las operaciones y se marcan
    REOK). La fila cabecera de la cuadra (clave '-', la que dejó la carga) no es
    un árbol: no da operaciones ni se toca.
    """
    arme: str = ""
    arre: str = ""

    def ident(self) -> str:
        return ident_arme(self.principal, self.arme)


def ident_arme(f: FilaPoda, arme: str) -> str:
    """'Fila 965 (Zabala 2360 — ARME 408388048)': el ARME va DENTRO del paréntesis,
    que es lo que `incidencias` reconoce como identificación del caso."""
    direccion = " ".join(f"{f.calle} {f.chapa}".split())
    return f"Fila {f.row_index} ({direccion} — ARME {arme})"


ESTADOS_ACEPTABLES_DRIVE = ("", ESTADO_ABIERTA, ESTADO_FINAL, "INIC")


def es_cabecera(f: FilaPoda) -> bool:
    """La fila de la cuadra que dejó la carga ('Zabala | 2.300,00 | 2400', del 2300
    al 2400): sin clave de poda ('-' o vacía) y sin mes. No es un árbol."""
    return f.clave_poda in (SIN_CLAVE, "") and not f.mes


def cuadra_de_la_orden(f: FilaPoda) -> Optional[int]:
    """La cuadra de una fila con orden, también con la chapa como la escribe Alexis
    en las cabeceras: '2.300,00' (del 2300) y '5600 5700' (del 5600 al 5700)."""
    if f.cuadra is not None:
        return f.cuadra
    m = re.fullmatch(r"(\d{1,2}\.\d{3})(?:,0+)?", f.chapa) or re.fullmatch(r"(\d+) \d+", f.chapa)
    return int(m.group(1).replace(".", "")) // 100 if m else None


def heredar_chapa(filas: list[FilaPoda]) -> None:
    """La fila sin chapa va con la altura de la primera de su orden (Alexis,
    22/12/2026, por Bullrich 20: "en la orden va siempre la misma altura, en el
    Drive lo completo yo"). El Drive no se toca."""
    primera = next((f.chapa for f in filas if f.chapa), "")
    for f in filas:
        if not f.chapa:
            f.chapa_orden = primera


ACEPTADAS = Path(__file__).resolve().parent / "poda_lineal_aceptadas.json"


def armes_verificados() -> frozenset:
    """Los ARME que ya se vieron ACEP en SAP **y con las claves del Drive** (los
    anota `main_poda_lineal`). Los que se vieron ACEP sin comparar no cuentan."""
    if not ACEPTADAS.exists():
        return frozenset()
    datos = json.loads(ACEPTADAS.read_text(encoding="utf-8"))
    return frozenset(a for a, d in datos.items() if d.get("claves_ok"))


def ordenes_de_su_cuadra(filas: list[FilaPoda]) -> dict[int, list[str]]:
    """{fila de un árbol con mes y sin nº de orden: los ARME de su cuadra}.

    Alexis, 22/12/2026: "poda lineal es por cuadra … todas las posiciones que
    tengan por ej. en Cnel. Díaz 2600 van con la misma orden, sea 2602 o 2698,
    tenga o no tenga la orden en el renglón". Es la orden que ya tienen los
    árboles de ese mes o la que dejó la carga (sin mes; si dice REOK ya se liquidó
    y no es ésta). A un árbol que está acá NUNCA se le crea otra orden.
    """
    por_cuadra: dict[tuple, list[FilaPoda]] = {}
    for f in filas:
        if f.arme and cuadra_de_la_orden(f) is not None:
            por_cuadra.setdefault((calle_normalizada(f.calle), cuadra_de_la_orden(f)), []).append(f)
    salida = {}
    for f in filas:
        if not f.calle or not f.mes or f.arre or f.arme or f.clave_poda == SIN_CLAVE:
            continue
        armes = {g.arme for g in por_cuadra.get((calle_normalizada(f.calle), f.cuadra), [])
                 if (_normalizar(g.mes) == _normalizar(f.mes) if g.mes
                     else g.estado != ESTADO_FINAL)}
        if armes:
            salida[f.row_index] = sorted(armes)
    return salida


def agrupar_existentes(all_rows: list[list[str]], verificadas: frozenset = frozenset()
                       ) -> tuple[list[OrdenExistente], list[str]]:
    """(ARME a aceptar, avisos para el informe). Sin Drive: se testea con listas.

    Entra el ARME cuyas filas de árboles tienen TODAS el mismo mes de
    liquidación. El Estado SAP del Drive no decide (Zabala 2300: REOK en el Drive
    y el ARME en EJEC en SAP, 22/12/2026): lo decide SAP al abrir el ARME, y
    `verificadas` son los ARME que ya se vieron aceptados (no se vuelven a abrir).

    El árbol con mes y sin nº de orden entra en el ARME de su cuadra
    (`ordenes_de_su_cuadra`).

    Espera y se avisa (aceptar con árboles de menos se paga de menos, y una orden
    aceptada ya no admite cambios): árboles con y sin mes, meses distintos,
    claves o chapa faltantes, y árboles sin nº cuya cuadra tiene más de una orden
    o una que ya está aceptada.
    """
    if len(all_rows) < FILA_HEADER:
        raise EstructuraCambiada(f"la solapa {SHEET_NAME} no tiene fila de headers")
    cols = resolver_columnas(all_rows[FILA_HEADER - 1])
    filas = [_fila_de(r, i + 1, cols) for i, r in enumerate(all_rows) if i + 1 >= FILA_PRIMER_DATO]
    grupos: dict[str, list[FilaPoda]] = {}
    for f in filas:
        if f.arme and not es_cabecera(f):
            grupos.setdefault(f.arme, []).append(f)
    ordenes, avisos = [], []
    sin_lugar: dict[tuple, list[FilaPoda]] = {}
    de_su_cuadra = ordenes_de_su_cuadra(filas)
    for f in filas:
        armes = de_su_cuadra.get(f.row_index)
        if not armes:
            continue
        if len(armes) == 1 and armes[0] not in verificadas:
            grupos.setdefault(armes[0], []).append(f)
        else:
            sin_lugar.setdefault((calle_normalizada(f.calle), f.cuadra, tuple(armes)), []).append(f)
    for (_, _, armes), arboles in sin_lugar.items():
        nros = ", ".join(str(f.row_index) for f in arboles[:10])
        if len(armes) > 1:
            avisos.append(f"{arboles[0].ident()}: la cuadra tiene más de una orden "
                          f"({', '.join(armes)}) y {len(arboles)} árbol(es) con mes de liquidación "
                          f"sin el nº (filas {nros}) — anotar en la col ARME en cuál van; "
                          f"no se crea otra")
        else:
            avisos.append(f"{ident_arme(arboles[0], armes[0])}: la orden de esa cuadra ya está "
                          f"aceptada y hay {len(arboles)} árbol(es) con mes de liquidación sin el "
                          f"nº (filas {nros}) — no se agregan a una orden aceptada ni se crea otra")
    for arboles in grupos.values():
        arboles.sort(key=lambda f: f.row_index)
        heredar_chapa(arboles)
    for arme, arboles in grupos.items():
        if arme in verificadas or not any(f.mes for f in arboles):
            continue                            # ya aceptada en SAP, o sin liquidar todavía
        cab = next(f for f in arboles if f.mes)
        quien = ident_arme(cab, arme)
        sin_mes = [f.row_index for f in arboles if not f.mes]
        meses = {_normalizar(f.mes) for f in arboles}
        raros = {f.estado for f in arboles} - set(ESTADOS_ACEPTABLES_DRIVE)
        if not arme.isdigit():
            avisos.append(f"{quien}: la col ARME no es un número de orden — no se acepta")
            continue
        if sin_mes:
            avisos.append(f"{quien}: la orden tiene árboles con mes de liquidación y otros sin "
                          f"(filas {', '.join(map(str, sin_mes[:10]))}) — no se acepta hasta que "
                          f"todos tengan el mes")
            continue
        if len(meses) > 1:
            avisos.append(f"{quien}: los árboles de la orden tienen meses de liquidación "
                          f"distintos ({', '.join(sorted(meses))}) — no se acepta")
            continue
        if next(iter(meses)) not in MESES_ES[1:]:
            avisos.append(f"{quien}: el mes de liquidación dice \"{cab.mes}\", que no es un "
                          f"mes — no se acepta")
            continue
        if raros:
            avisos.append(f"{quien}: el Estado SAP dice {', '.join(sorted(raros))} — no se acepta")
            continue
        faltan = [f"{f.ident()}: falta la "
                  + " y la ".join(n for n, v in (("clave modelo de poda (AE)", f.clave_poda),
                                                 ("clave modelo RP (AF)", f.clave_retiro)) if not v)
                  for f in arboles if not f.clave_poda or not f.clave_retiro]
        faltan += [f"{f.ident()}: la clave modelo de poda (AE) dice \"-\""
                   for f in arboles if f.clave_poda == SIN_CLAVE]
        faltan += [f"{f.ident()}: trae el reclamo {f.aviso} y no tiene el nº de orden"
                   for f in arboles if f.aviso and not f.arme]
        faltan += [f"{f.ident()}: la chapa \"{f.chapa}\" no es un número (va de destinatario)"
                   for f in arboles if f.cuadra is None]
        if faltan:
            avisos.append(f"{quien}: no se acepta hasta que se corrija — " + "; ".join(faltan))
            continue
        ordenes.append(OrdenExistente(filas=arboles, arme=arme,
                                      arre=next((f.arre for f in filas
                                                 if f.arme == arme and f.arre), "")))
    return ordenes, avisos


def leer_ordenes_existentes() -> tuple[list[OrdenExistente], list[str], list[str]]:
    """(ARME a aceptar, avisos, problemas_de_estructura). Sin los ya verificados."""
    verificadas = armes_verificados()
    all_rows = get_sheet().get_all_values()
    try:
        ordenes, avisos = agrupar_existentes(all_rows, verificadas)
    except EstructuraCambiada as e:
        return [], [], [f"solapa {SHEET_NAME}: {e}"]
    return ordenes, avisos, []


def marcar_aceptada(sheet: gspread.Worksheet, orden: OrdenExistente) -> list[str]:
    """Estado SAP = REOK en las filas de árboles del ARME, ubicadas por contenido
    (col ARME + calle + chapa + clave AE); al árbol que no tenía el nº se le anota el
    ARME. Relee para verificar. Devuelve las fallidas."""
    all_rows = sheet.get_all_values()
    cols = resolver_columnas(all_rows[FILA_HEADER - 1])

    def encaja(r: list[str], f: FilaPoda) -> bool:
        def col(campo: str) -> str:
            i = cols[campo]
            return " ".join(r[i].split()) if i < len(r) else ""
        return (col("arme") == f.arme and col("chapa") == f.chapa
                and _normalizar(col("mes")) == _normalizar(f.mes)
                and calle_normalizada(col("calle")) == calle_normalizada(f.calle)
                and col("clave_poda").upper() == f.clave_poda)

    fallidas, escritas = [], {}
    for f in orden.filas:
        idx0 = f.row_index - 1
        if 0 <= idx0 < len(all_rows) and encaja(all_rows[idx0], f) and f.row_index not in escritas.values():
            row = f.row_index
        else:
            cand = [i + 1 for i, r in enumerate(all_rows) if i + 1 >= FILA_PRIMER_DATO
                    and encaja(r, f) and i + 1 not in escritas.values()]
            row = cand[0] if len(cand) == 1 else None
            if row:
                logger.warning(f"{f.ident()}: la fila se movió -> reubicada en la {row}")
        if row is None:
            fallidas.append(f.ident())
            continue
        cambios = {c: v for c, v, habia in (("arme", orden.arme, f.arme),
                                            ("estado", ESTADO_FINAL, f.estado)) if v != habia}
        if cambios:
            sheet.batch_update([{"range": rowcol_to_a1(row, cols[c] + 1), "values": [[v]]}
                                for c, v in cambios.items()])
        escritas[f.ident() + f"#{f.row_index}"] = row
    releido = sheet.get_all_values()
    for ident, row in escritas.items():
        r = releido[row - 1] if row - 1 < len(releido) else []
        leido = [r[cols[c]].strip().upper() if cols[c] < len(r) else "" for c in ("arme", "estado")]
        if leido != [orden.arme, ESTADO_FINAL]:
            fallidas.append(ident.split("#")[0])
            logger.error(f"{ident.split('#')[0]}: al releer el Drive, el {ESTADO_FINAL} no quedó escrito")
    return fallidas


def leer_ordenes() -> tuple[list[OrdenPoda], list[str], list[str]]:
    """(órdenes, avisos, problemas_de_estructura). Con problemas, órdenes vacía."""
    all_rows = get_sheet().get_all_values()
    try:
        ordenes, avisos = agrupar(all_rows)
    except EstructuraCambiada as e:
        return [], [], [f"solapa {SHEET_NAME}: {e}"]
    return ordenes, avisos, []


# ---------------------------------------------------------------------------
# Escritura (por contenido)
# ---------------------------------------------------------------------------

def _localizar(all_rows: list[list[str]], cols: dict[str, int], f: FilaPoda,
               orden: str) -> Optional[int]:
    """Fila donde escribir: misma calle + chapa + clave de poda, sin aviso, y col
    ARRE vacía o ya con `orden`. Atajo por el row_index leído; si no, una sola
    candidata o nada."""
    def encaja(r: list[str]) -> bool:
        def col(campo: str) -> str:
            i = cols[campo]
            return " ".join(r[i].split()) if i < len(r) else ""
        return (calle_normalizada(col("calle")) == calle_normalizada(f.calle)
                and col("chapa") == f.chapa
                and col("clave_poda").upper() == f.clave_poda
                and _normalizar(col("mes")) == _normalizar(f.mes)
                and not col("aviso")
                and col("arre") in ("", orden))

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


def escribir(sheet: gspread.Worksheet, orden: OrdenPoda, arre: str,
             arme: Optional[str], estado: Optional[str]) -> list[str]:
    """Escribe ARRE (+ ARME y Estado SAP si vienen) en las filas de la orden.

    Relee para verificar. Devuelve las filas que NO quedaron escritas.
    Dos árboles iguales (misma calle, chapa y clave) en la misma orden se
    resuelven por el row_index: el segundo ya no encaja si el primero se escribió.
    """
    all_rows = sheet.get_all_values()
    cols = resolver_columnas(all_rows[FILA_HEADER - 1])
    fallidas, escritas = [], {}
    for f in orden.filas:
        row = _localizar(all_rows, cols, f, arre)
        if row is None or row in escritas.values():
            fallidas.append(f.ident())
            continue
        valores = {"arre": arre}
        if arme:
            valores["arme"] = arme
        if estado:
            valores["estado"] = estado
        sheet.batch_update([{"range": rowcol_to_a1(row, cols[c] + 1), "values": [[v]]}
                            for c, v in valores.items()])
        # En la copia local también, para que un duplicado no vuelva a encajar acá.
        fila_local = all_rows[row - 1]
        while len(fila_local) <= max(cols.values()):
            fila_local.append("")
        for c, v in valores.items():
            fila_local[cols[c]] = v
        escritas[f.ident()] = row
        logger.info(f"Drive (fila {row}, {f.calle} {f.chapa}): ARRE={arre} "
                    f"ARME={arme or '-'} Estado={estado or '-'}")

    # Verificar releyendo: el OK del batch_update no es evidencia.
    releido = sheet.get_all_values()
    for ident, row in escritas.items():
        r = releido[row - 1] if row - 1 < len(releido) else []

        def col(campo: str) -> str:
            i = cols[campo]
            return r[i].strip() if i < len(r) else ""
        if col("arre") != arre or (arme and col("arme") != arme):
            fallidas.append(ident)
            logger.error(f"{ident}: al releer el Drive, la orden {arre} no quedó escrita")
    return fallidas
