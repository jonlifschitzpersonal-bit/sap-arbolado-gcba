"""
Tests de los datos del árbol cuando la orden tiene más de una posición.

    py test_ampliacion_posiciones.py

No toca SAP: usa un doble de la pantalla que se comporta como SAP el 18/12/2026
(Uriarte 1816): la marca de la fila NO se va al volver de la Ampliación y, con dos
filas marcadas, el botón abre la PRIMERA. Con el código anterior el segundo árbol
pisaba al primero y la segunda posición quedaba vacía.
"""
from __future__ import annotations

import logging
import sys
from types import SimpleNamespace as NS

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

import sap_client as sc

sc._pausa = lambda *a, **k: None
fallos: list[str] = []


def check(nombre, obtenido, esperado):
    ok = obtenido == esperado
    print(f"  {'OK ' if ok else 'MAL'} {nombre}" + ("" if ok else f": {obtenido!r} != {esperado!r}"))
    if not ok:
        fallos.append(nombre)


class Campo:
    MaxLength = 20

    def __init__(self, datos, clave):
        self.__dict__.update(datos=datos, clave=clave)

    @property
    def Text(self):
        return self.datos.get(self.clave, "")

    @Text.setter
    def Text(self, v):
        if len(v) > 20:
            raise RuntimeError("invalid argument")
        self.datos[self.clave] = v

    def setFocus(self):
        pass


class Sesion:
    """Pantalla Oper + Ampliación de una orden con `n` operaciones."""

    def __init__(self, n, abre_siempre=None):
        self.filas = [NS(Selected=False) for _ in range(n)]
        self.datos = [{"VORNR": f"{(i + 1) * 10:04d}"} for i in range(n)]
        self.abierta = None
        self.abre_siempre = abre_siempre
        self.VerticalScrollbar = NS(Position=0)
        self.VisibleRowCount = 22

    def getAbsoluteRow(self, i):
        if i >= len(self.filas):
            raise RuntimeError("invalid argument")
        return self.filas[i]

    def Press(self):
        marcadas = [i for i, f in enumerate(self.filas) if f.Selected]
        self.abierta = marcadas[0] if self.abre_siempre is None else self.abre_siempre

    def sendVKey(self, tecla):
        if tecla == sc.VKEY_BACK:
            self.abierta = None

    def findById(self, cid):
        if cid == "wnd[0]":
            return self
        if cid == "wnd[0]/sbar":
            return NS(Text="")
        if cid == sc.BTN_AMPLIACION:
            return self
        if cid == sc.TABLA_OPER and self.abierta is None:
            return self
        if cid.startswith(sc.TABLA_OPER) and self.abierta is None:
            fila = int(cid.rsplit(",", 1)[1].rstrip("]"))
            return Campo(self.datos[fila], "VORNR" if "VORNR" in cid else "KTSCH")
        if self.abierta is not None:
            d = self.datos[self.abierta]
            if cid == sc.AMPLIACION_BASE:
                return self
            if cid == sc.ID_NRO_OPERACION_ABIERTA:
                return Campo(d, "VORNR")
            if cid.startswith(sc.AMPLIACION_BASE + "/ctxtAFVGD-"):
                return Campo(d, cid.rsplit("-", 1)[1])
        raise RuntimeError(f"no existe en esta pantalla: {cid}")


class Avisos(logging.Handler):
    def __init__(self):
        super().__init__(logging.WARNING)
        self.textos = []

    def emit(self, r):
        self.textos.append(r.getMessage())


def correr(sesion, posiciones):
    h = Avisos()
    sc.logger.addHandler(h)
    sc._ir_a_pestana_oper = lambda s: None
    try:
        sc.cargar_ampliaciones(sesion, posiciones)
    finally:
        sc.logger.removeHandler(h)
    return [a for a in h.textos if "supera el máx" not in a]


def pos(fila, especie, altura):
    return NS(row_index=fila, direccion="URIARTE 1816", aviso="S01348274/26",
              especie=especie, altura=altura)


def arbol(d):
    return d.get("USR00", ""), d.get("USR05", "")


URIARTE = [pos(249, "laurel", "8"), pos(250, "tilo", "9"),
           pos(251, "Ligustrum ovalifolium (Ligustro japones)", "6")]

print("\n1. cada árbol en su operación")
s = Sesion(6)
avisos = correr(s, list(enumerate(URIARTE)))
check("1ª = laurel 8", arbol(s.datos[0]), ("laurel", "8"))
check("2ª = tilo 9", arbol(s.datos[1]), ("tilo", "9"))
check("3ª = ligustro 6 (recortado a 20)", arbol(s.datos[2]), ("Ligustrum ovalifoliu", "6"))
check("las de retiro no se tocan", [arbol(d) for d in s.datos[3:]], [("", "")] * 3)
check("sin avisos", avisos, [])

print("\n2. completar posiciones en una orden que ya existe")
s = Sesion(6)
s.datos[0].update(USR00="laurel", USR05="8")
s.filas[0].Selected = True                       # marca vieja
avisos = correr(s, [(2, URIARTE[1]), (3, URIARTE[2])])
check("la 1ª no se pisa", arbol(s.datos[0]), ("laurel", "8"))
check("las nuevas", [arbol(d)[1] for d in s.datos[2:4]], ["9", "6"])
check("sin avisos", avisos, [])

print("\n3. si SAP abre otra operación, no se escribe y se avisa")
s = Sesion(4, abre_siempre=0)
avisos = correr(s, list(enumerate(URIARTE[:2])))
check("la 1ª conserva su árbol", arbol(s.datos[0]), ("laurel", "8"))
check("la 2ª queda vacía", arbol(s.datos[1]), ("", ""))
check("avisa", bool(avisos), True)
check("con la fila y el token de falla técnica",
      all(a.startswith("Fila 250 (URIARTE 1816 / S01348274/26): no se pudo completar la ampliacion")
          for a in avisos), True)

print("\n4. comparación al releer")
d = sc._diferencia_ampliacion
check("altura con decimales", d(pos(1, "tilo", "9"), "TILO", "9,000"), "")
check("altura con coma", d(pos(1, "tilo", "9,5"), "tilo", "9,500"), "")
check("especie recortada", d(URIARTE[2], "Ligustrum ovalifoliu", "6,000"), "")
check("sin altura en el Sheet", d(pos(1, "tilo", ""), "tilo", "0,000"), "")
check("especie vacía", bool(d(pos(1, "tilo", "9"), "", "")), True)
check("otro árbol", bool(d(pos(1, "laurel", "8"), "tilo", "9,000")), True)
check("otra altura", bool(d(pos(1, "tilo", "16"), "tilo", "17,000")), True)

print(f"\n{'TODO OK' if not fallos else 'FALLARON: ' + ', '.join(fallos)}")
sys.exit(1 if fallos else 0)
