"""
=============================================================================
BAJADA DIARIA DE RECLAMOS — motor SAP (SÓLO LECTURA)
=============================================================================

Lee de SAP los reclamos abiertos de arbolado, como la bajada manual de Alexis
(videollamada del 14/12/2026, `docs/transcripcion-videollamada-guido.md`):

  IW67 "Visualizar medidas: Selección avisos" — la misma lista que Alexis saca
  con IW66 (Modificar), pero en modo visualizar: no puede tocar nada. DOS
  consultas cortas (`leer_recientes`), como Alexis mira "los que entraron hoy":
    1. Fecha de aviso desde el inicio de la ventana: los que entraron.
    2. Fecha de aviso desde 01.01.2025 + "Modificado el" entre el inicio de la
       ventana y hoy: los viejos a los que les cambiaron la prestación (en corte de
       raíz es lo normal). Hasta el 14/12 13:50 era UNA consulta desde 2025
       que recorría ~7.700 medidas (1,5 min de scroll) para quedarse con ~20.
      Grupo planif.    AR*      ("AR teléfono" en el audio: es un comodín)
      Área de empresa  C14
      Layout           /MEO_AVI_66
      Sólo medidas sin concluir: tildado (viene así)

  IW23 "Visualizar aviso" — el comentario del vecino: pestaña Aviso,
  Circunstancias, "Circunst.txt.explic." (tabla de texto con scroll).

IDs calibrados el 14/12/2026 11:19-11:21 con `_calibrar_bajada.py` (IW67: 154
medidas abiertas del 01 al 14/12; IW23: S01335741/26, COSTA RICA 4186).
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sap_client import _get_session, _ir_a_transaccion, _reset_a_menu_principal, _barra_estado

logger = logging.getLogger(__name__)

# --- IW67: pantalla de selección --------------------------------------------
ID_DESDE = "wnd[0]/usr/ctxtDATUV"
ID_HASTA = "wnd[0]/usr/ctxtDATUB"
ID_GRUPO = "wnd[0]/usr/ctxtINGRP-LOW"
ID_AREA = "wnd[0]/usr/ctxtBEBER-LOW"
ID_LAYOUT = "wnd[0]/usr/ctxtVARIANT"
ID_SOLO_SIN_CONCLUIR = "wnd[0]/usr/chkDY_QMSM"
ID_MODIFICADO_DESDE = "wnd[0]/usr/ctxtAEDAT-LOW"
ID_MODIFICADO_HASTA = "wnd[0]/usr/ctxtAEDAT-HIGH"

DESDE = date(2025, 1, 1)  # piso de la consulta de corte de raíz (Alexis: "usamos el 2025")
GRUPO = "AR*"
AREA = "C14"
LAYOUT = "/MEO_AVI_66"

# --- IW67: grilla de resultados ---------------------------------------------
ID_GRILLA = "wnd[0]/usr/cntlGRID1/shellcont/shell"
# Columnas del layout /MEO_AVI_66 (calibrado): técnico -> qué es.
COL_AVISO, COL_ORDEN, COL_CLASE, COL_GRUPO = "QMNUM", "AUFNR", "QMART", "INGRP"
COL_FECHA, COL_CODIGO, COL_TEXTO_CODIGO = "QMDAT", "MNCOD", "SMCODETEXT"
COL_DESCRIPCION, COL_MODIFICADO = "QMTXT", "AEDAT"
COLUMNAS = (COL_AVISO, COL_ORDEN, COL_CLASE, COL_GRUPO, COL_FECHA, COL_CODIGO,
            COL_TEXTO_CODIGO, COL_DESCRIPCION, COL_MODIFICADO)

# --- IW23: texto del vecino --------------------------------------------------
ID_IW23_AVISO = "wnd[0]/usr/ctxtRIWO00-QMNUM"
ID_TEXTO = ("wnd[0]/usr/tabsTAB_GROUP_10/tabp10\\TAB01/ssubSUB_GROUP_10:SAPLIQS0:7235"
            "/subCUSTOM_SCREEN:SAPLIQS0:7212/subSUBSCREEN_1:SAPLIQS0:7710/tblSAPLIQS0TEXT")
# La caja "Circunstancias" que contiene la tabla. Si la caja está y la tabla no,
# el aviso NO tiene texto (calibrado 14/12/2026 con S01338292/26, extracción
# creada por inspección): es un comentario vacío, no una falla.
ID_CAJA_TEXTO = ID_TEXTO.rsplit("/", 1)[0]

# Encabezado que SUACI le pone al texto (calibrado):
#   13.12.2026 20:02:53 UTC-3  CRMUSER (CRMUSER)
#   Nota de alta de incidente
#   13.12.2026          20:02:53            SUACI_CRM
RE_LINEA_FECHA = re.compile(r"^\d{2}\.\d{2}\.\d{4}\s+\d{2}:\d{2}:\d{2}")
LINEAS_ENCABEZADO = ("nota de alta de incidente",)


class ListaNoDisponible(Exception):
    """IW67 no mostró la grilla y no dijo que no hubiera datos: no se sigue."""


class UnSoloResultado(Exception):
    """La consulta trajo UNA sola medida y SAP saltó la lista: abrió directo el
    aviso ("Visualizar aviso-MT: ..."). No hay grilla que leer, pero tampoco es
    una falla: se amplía el rango y se vuelve a consultar (`leer_lista`).
    Pasó el 16/12/2026 09:00 con "modificado desde 15/12" (alerta 4e2bd289)."""


# El título de la pantalla a la que salta IW67 con un único resultado.
TITULO_AVISO_UNICO = "visualizar aviso"
# Hasta cuántos días se corre hacia atrás el piso de la consulta para que SAP
# muestre la lista. Lo de más lo descarta `seleccionar` (fecha < desde).
MAX_RETROCESO_DIAS = 32


def es_salto_a_aviso(titulo: str) -> bool:
    return (titulo or "").strip().lower().startswith(TITULO_AVISO_UNICO)


def consultar_ampliando(consulta, desde_aviso: date, modificado_desde: date | None):
    """Corre `consulta(desde_aviso, modificado_desde)`; si SAP saltó al único
    aviso, corre hacia atrás el piso que filtra (el "modificado desde" si lo
    hay, si no la fecha de aviso) 1, 2, 4... días hasta que muestre la lista.
    Traer de más es inocuo: `seleccionar` descarta lo anterior a la ventana."""
    retroceso = 0
    while True:
        d_av = desde_aviso if modificado_desde else desde_aviso - timedelta(days=retroceso)
        d_mod = modificado_desde - timedelta(days=retroceso) if modificado_desde else None
        try:
            return consulta(d_av, d_mod)
        except UnSoloResultado as e:
            if retroceso >= MAX_RETROCESO_DIAS:
                raise ListaNoDisponible(f"IW67 sigue trayendo un solo resultado aun "
                                        f"{retroceso} días antes: {e}") from e
            retroceso = retroceso * 2 if retroceso else 1
            logger.info(f"IW67: un solo resultado ({e}); SAP abrió el aviso en vez de "
                        f"la lista — amplío el rango {retroceso} día(s) hacia atrás")


@dataclass
class Medida:
    aviso: str
    orden: str
    clase: str
    grupo: str
    fecha_aviso: date | None
    codigo: str
    texto_codigo: str
    descripcion: str
    modificado: date | None


def _fecha(texto: str) -> date | None:
    texto = (texto or "").strip()
    if not texto:
        return None
    try:
        return datetime.strptime(texto, "%d.%m.%Y").date()
    except ValueError:
        return None


def texto_del_vecino(lineas: list[str]) -> str:
    """El texto del vecino a partir de los renglones de la tabla de texto.

    Saca el encabezado de SUACI (renglones con fecha y hora, "Nota de alta de
    incidente") y toma el primer bloque de texto hasta el próximo renglón con
    fecha (una nota posterior, si la hubiera). Une los renglones con un espacio.
    """
    i = 0
    while i < len(lineas) and (RE_LINEA_FECHA.match(lineas[i].strip())
                               or lineas[i].strip().lower() in LINEAS_ENCABEZADO
                               or not lineas[i].strip()):
        i += 1
    bloque = []
    for ln in lineas[i:]:
        if RE_LINEA_FECHA.match(ln.strip()):
            break
        if ln.strip():
            bloque.append(ln.strip())
    return " ".join(" ".join(bloque).split())


def leer_recientes(desde: date, hasta: date | None = None) -> list[Medida]:
    """Lo que puede ser nuevo desde `desde`: las dos consultas cortas, juntas.
    Puede repetir medidas; `seleccionar` deduplica por aviso."""
    return (leer_lista(desde, hasta=hasta)
            + leer_lista(DESDE, modificado_desde=desde, hasta=hasta))


def leer_lista(desde_aviso: date = DESDE, modificado_desde: date | None = None,
               hasta: date | None = None) -> list[Medida]:
    """Las medidas abiertas de arbolado de C14 (IW67). Vuelve al menú siempre.

    `desde_aviso`: piso de la fecha de aviso. `modificado_desde`: piso de
    "Modificado el" (None = sin filtro; el campo se vacía igual, por si SAP
    recuerda el valor de la consulta anterior). Si la consulta trae una sola
    medida, SAP abre el aviso en vez de la lista: se amplía el rango."""
    return consultar_ampliando(
        lambda d_av, d_mod: _leer_lista_una_vez(d_av, d_mod, hasta),
        desde_aviso, modificado_desde)


def _leer_lista_una_vez(desde_aviso: date, modificado_desde: date | None,
                        hasta: date | None) -> list[Medida]:
    s = _get_session()
    _reset_a_menu_principal(s)
    try:
        _ir_a_transaccion(s, "IW67")
        time.sleep(1.0)
        s.findById(ID_DESDE).Text = desde_aviso.strftime("%d.%m.%Y")
        s.findById(ID_MODIFICADO_DESDE).Text = (
            modificado_desde.strftime("%d.%m.%Y") if modificado_desde else "")
        # El "hasta" va SIEMPRE con el "desde": con el "hasta" vacío SAP busca sólo
        # los modificados ESE día exacto (hasta el 29/12/2026 iba vacío).
        s.findById(ID_MODIFICADO_HASTA).Text = (
            (hasta or date.today()).strftime("%d.%m.%Y") if modificado_desde else "")
        s.findById(ID_HASTA).Text = (hasta or date.today()).strftime("%d.%m.%Y")
        s.findById(ID_GRUPO).Text = GRUPO
        s.findById(ID_AREA).Text = AREA
        s.findById(ID_LAYOUT).Text = LAYOUT
        if not s.findById(ID_SOLO_SIN_CONCLUIR).Selected:
            s.findById(ID_SOLO_SIN_CONCLUIR).Selected = True
        s.findById("wnd[0]").sendVKey(8)
        time.sleep(3.0)
        try:
            grid = s.findById(ID_GRILLA)
        except Exception:
            barra = _barra_estado(s)
            if "no se" in barra.lower() and "selecc" in barra.lower():
                logger.info(f"IW67 sin medidas abiertas: '{barra}'")
                return []
            titulo = s.findById("wnd[0]").Text
            if es_salto_a_aviso(titulo):
                raise UnSoloResultado(f"pantalla: '{titulo}'")
            raise ListaNoDisponible(f"IW67 no mostró la lista (barra: '{barra}', "
                                    f"pantalla: '{s.findById('wnd[0]').Text}')")
        faltan = [c for c in COLUMNAS
                  if c not in [grid.ColumnOrder(i) for i in range(grid.ColumnCount)]]
        if faltan:
            raise ListaNoDisponible(f"el layout {LAYOUT} ya no trae las columnas {faltan}: "
                                    f"¿se lo cambiaron? No sigo")
        medidas = []
        n = grid.RowCount
        for r in range(n):
            if r % 30 == 0:
                grid.FirstVisibleRow = r
                time.sleep(0.2)
            v = {c: (grid.GetCellValue(r, c) or "").strip() for c in COLUMNAS}
            medidas.append(Medida(
                aviso=v[COL_AVISO], orden=v[COL_ORDEN], clase=v[COL_CLASE],
                grupo=v[COL_GRUPO], fecha_aviso=_fecha(v[COL_FECHA]), codigo=v[COL_CODIGO],
                texto_codigo=v[COL_TEXTO_CODIGO], descripcion=v[COL_DESCRIPCION],
                modificado=_fecha(v[COL_MODIFICADO])))
        filtro = (f"aviso desde {desde_aviso:%d/%m/%Y}" + (
            f", modificado desde {modificado_desde:%d/%m/%Y}" if modificado_desde else ""))
        logger.info(f"IW67 ({filtro}): {n} medidas abiertas leídas")
        return medidas
    finally:
        _reset_a_menu_principal(s)


def leer_comentario(aviso: str) -> str:
    """El comentario del vecino del aviso (IW23). Vuelve al menú siempre."""
    s = _get_session()
    _reset_a_menu_principal(s)
    try:
        _ir_a_transaccion(s, "IW23")
        time.sleep(0.8)
        s.findById(ID_IW23_AVISO).Text = aviso
        s.findById("wnd[0]").sendVKey(0)
        time.sleep(1.5)
        t = s.findById(ID_TEXTO, False)
        if t is None:
            s.findById(ID_CAJA_TEXTO)  # sin la caja sí es falla: que reviente
            return ""
        total, visibles = t.RowCount, t.VisibleRowCount
        lineas: dict[int, str] = {}
        pos = 0
        while pos < total:
            if pos:
                # Asignar la posición en la que ya está da error de COM
                # ("Error catastrófico", calibración 14/12): sólo se mueve si hace falta.
                t.VerticalScrollbar.Position = pos
                time.sleep(0.3)
                t = s.findById(ID_TEXTO)
            for i in range(visibles):
                try:
                    lineas.setdefault(pos + i, t.GetCell(i, 0).Text)
                except Exception:
                    pass
            pos += visibles
        return texto_del_vecino([lineas[k] for k in sorted(lineas)])
    finally:
        _reset_a_menu_principal(s)
