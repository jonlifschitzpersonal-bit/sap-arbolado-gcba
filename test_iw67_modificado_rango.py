# -*- coding: utf-8 -*-
"""
Bajada de reclamos: "Modificado el" es un RANGO, no un día (29/12/2026, Alexis).

    py test_iw67_modificado_rango.py

La consulta de corte de raíz cargaba el "desde" y dejaba vacío el "hasta": SAP lo
toma como fecha exacta. El 28 y el 29/12 buscó sólo los modificados el 27/12 y
CABELLO 3331, DEMARIA 4550 y HUMBOLDT 1591 (modificados el 28/12) entraron tarde.
Sin tocar SAP: la pantalla de IW67 es un doble que filtra como SAP.
"""
from __future__ import annotations

import logging
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
logging.disable(logging.CRITICAL)

import bajada_reclamos_drive as drv  # noqa: E402
import sap_bajada_reclamos as s  # noqa: E402

_ok = _fail = 0


def check(nombre, obtenido, esperado):
    global _ok, _fail
    if obtenido == esperado:
        _ok += 1
        print(f"[OK ] {nombre}")
    else:
        _fail += 1
        print(f"[MAL] {nombre}\n       esperado={esperado!r}  obtenido={obtenido!r}")


CDR = "ARBOL: CORTE DE RAICES QUE PRODUCEN ROTU"
# aviso, dirección, fecha de aviso, modificado (los de la captura de Alexis)
CASOS = [("S01370492/26", "CABELLO 3331", "22.12.2026", "28.12.2026"),
         ("S01369890/26", "DEMARIA 4550", "22.12.2026", "28.12.2026"),
         ("S01372876/26", "HUMBOLDT 1591", "23.12.2026", "28.12.2026"),
         ("S01251978/26", "3 DE FEBRERO 1223", "20.11.2026", "29.12.2026"),
         ("S01362947/26", "MEDRANO 1429", "20.12.2026", "22.12.2026")]


def f(txt):
    return datetime.strptime(txt, "%d.%m.%Y").date()


class Campo:
    Text = ""
    Selected = True


class Grilla:
    FirstVisibleRow = 0
    ColumnCount = len(s.COLUMNAS)

    def __init__(self, filas):
        self.filas, self.RowCount = filas, len(filas)

    def ColumnOrder(self, i):
        return s.COLUMNAS[i]

    def GetCellValue(self, r, c):
        a, desc, av, mod = self.filas[r]
        return {s.COL_AVISO: a, s.COL_DESCRIPCION: desc, s.COL_FECHA: av,
                s.COL_MODIFICADO: mod, s.COL_TEXTO_CODIGO: CDR, s.COL_CLASE: "SU"}.get(c, "")


class SapDoble:
    """IW67: con el "hasta" vacío filtra por fecha exacta, como SAP."""
    def __init__(self):
        self.campos = {}

    def sendVKey(self, _):
        pass

    def findById(self, cid, *_):
        if cid == "wnd[0]":
            return self
        if cid != s.ID_GRILLA:
            return self.campos.setdefault(cid, Campo())
        t = {k: v.Text for k, v in self.campos.items()}
        filas = [c for c in CASOS if f(t[s.ID_DESDE]) <= f(c[2]) <= f(t[s.ID_HASTA])]
        bajo, alto = t[s.ID_MODIFICADO_DESDE], t[s.ID_MODIFICADO_HASTA]
        if bajo and alto:
            filas = [c for c in filas if f(bajo) <= f(c[3]) <= f(alto)]
        elif bajo:
            filas = [c for c in filas if c[3] == bajo]
        if not filas:
            raise RuntimeError("no hay grilla")
        return Grilla(filas)


doble = SapDoble()
s._get_session = lambda: doble
s._reset_a_menu_principal = lambda _s: None
s._ir_a_transaccion = lambda _s, _t: None
s._barra_estado = lambda _s: "No se ha seleccionado ningún objeto"
s.time.sleep = lambda _n: None
HOY = date(2026, 12, 29)

# La corrida de las 09:00 del 29/12: ventana desde el 27/12.
r = s.leer_lista(s.DESDE, modificado_desde=date(2026, 12, 27), hasta=HOY)
check("ventana desde el 27/12: trae los modificados el 28 y el 29",
      [m.descripcion for m in r],
      ["CABELLO 3331", "DEMARIA 4550", "HUMBOLDT 1591", "3 DE FEBRERO 1223"])
check("el 'hasta' de Modificado el va cargado",
      doble.campos[s.ID_MODIFICADO_HASTA].Text, "29.12.2026")
sel = drv.seleccionar(r, date(2026, 12, 27), {})
check("los cuatro son nuevos para CORTE DE RAIZ",
      [(x.solapa, x.fecha.day) for x in sel.nuevos],
      [("CORTE DE RAIZ", 28)] * 3 + [("CORTE DE RAIZ", 29)])

# Lunes: lo modificado viernes, sábado o domingo también entra.
r = s.leer_lista(s.DESDE, modificado_desde=date(2026, 12, 21), hasta=HOY)
check("una ventana de varios días trae todos los del medio", len(r), 5)

# Sin `hasta`, el tope es hoy.
s.leer_lista(s.DESDE, modificado_desde=date(2026, 12, 27))
check("sin 'hasta' el tope es hoy",
      doble.campos[s.ID_MODIFICADO_HASTA].Text, date.today().strftime("%d.%m.%Y"))

# La 1ª consulta (por fecha de aviso) no filtra por modificado y limpia los dos campos.
r = s.leer_lista(date(2026, 12, 22), hasta=HOY)
check("la consulta por fecha de aviso no filtra por modificado",
      (len(r), doble.campos[s.ID_MODIFICADO_DESDE].Text, doble.campos[s.ID_MODIFICADO_HASTA].Text),
      (3, "", ""))

print(f"\n{_ok} OK, {_fail} MAL")
sys.exit(1 if _fail else 0)
