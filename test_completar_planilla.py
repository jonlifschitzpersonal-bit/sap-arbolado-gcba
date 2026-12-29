# -*- coding: utf-8 -*-
"""Aviso y Clave RP copiados de la fila de arriba (UGARTECHE 3306, 29/12/2026).

    py test_completar_planilla.py          (no toca SAP ni el Drive)
"""
from __future__ import annotations

import logging
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
logging.disable(logging.CRITICAL)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import completar_planilla as cp                                        # noqa: E402
import drive_client as dc                                              # noqa: E402

fallos = []


def check(nombre, obtenido, esperado=True):
    ok = obtenido == esperado
    print("[OK ]" if ok else "[MAL]", nombre, "" if ok else f"\n  esperado={esperado!r} obtenido={obtenido!r}")
    if not ok:
        fallos.append(nombre)


A = "S01372030/26"


def fila(dire="", aviso="", cond="Aceptado", altura="11", rp="", est="", orden="", modelo="AR-PP01"):
    r = [""] * 25
    for c, x in ((dc.COL_A, dire), (dc.COL_B, aviso), (dc.COL_C, orden), (dc.COL_E, est),
                 (dc.COL_O, cond), (dc.COL_R, altura), (dc.COL_U, modelo), (dc.COL_V, rp)):
        r[c] = x
    return r


def solapa(*filas):
    return [[""] * 25, [""] * 25, *filas]


def formula(n):
    return f'=IFERROR(IF(S{n}<=12;"AR-RP01"; IF(S{n}>20;"AR-RP03"; IF(S{n}>=13;"AR-RP02"; ""))); " ")'


def todas(rows):
    return set(range(1, len(rows) + 1))


PRIMERA = fila("UGARTECHE 3306", A, altura="25", rp="AR-RP03", est="INIC")
UGARTECHE = solapa(PRIMERA, fila(cond="segunda posicion"), fila(cond="tercer posicion", altura="19"))

print("--- nº de reclamo ---")
av = lambda rows, bl=None: cp.planear_avisos(rows, todas(rows) if bl is None else bl)
check("2ª y 3ª debajo del reclamo: se les copia", av(UGARTECHE), {4: A, 5: A})
check("misma dirección escrita: se copia",
      av(solapa(PRIMERA, fila("UGARTECHE 3306 LA1", cond="segunda posicion"))), {4: A})
check("otra dirección (AGUADO 2871): no se toca",
      av(solapa(PRIMERA, fila("AGUADO 2871", cond="tercer posicion"))), {})
check("con color: no se toca", av(UGARTECHE, {3}), {})
check("con orden: no se toca", av(solapa(PRIMERA, fila(cond="segunda posicion", orden="408400000"))), {})
check("debajo de un denegado: no se toca",
      av(solapa(fila("X 1", A, cond="Denegado"), fila(cond="segunda posicion"))), {})
check("bloque del Niño (arriba sin aviso): no se toca",
      av(solapa(fila("X 1", ""), fila(cond="segunda posicion"))), {})
check("un 'Aceptado' sin aviso no es una 2ª posición", av(solapa(PRIMERA, fila("X 1", ""))), {})

print("--- Clave RP ---")


def fo(rows, sin=(), bl=None):
    return cp.planear_formulas(rows, ["", "Clave RP"] + ["" if n in sin else formula(n)
                               for n in range(3, len(rows) + 1)], todas(rows) if bl is None else bl)


con_aviso = solapa(PRIMERA, fila("", A, "segunda posicion"), fila("", A, "tercer posicion", "19"))
check("2ª y 3ª sin fórmula: la de la 1ª", fo(con_aviso, {4, 5}), {4: 3, 5: 3})
check("1ª posición sin fórmula: la de la fila de arriba",
      fo(solapa(PRIMERA, fila("X 1", "S1/26")), {4}), {4: 3})
check("sin altura: no se inventa", fo(solapa(PRIMERA, fila("", A, "segunda posicion", "")), {4}), {})
check("altura que no es número: no", fo(solapa(PRIMERA, fila("", A, "segunda posicion", "bc")), {4}), {})
check("con una clave escrita a mano: no se pisa",
      fo(solapa(PRIMERA, fila("", A, "segunda posicion", rp="AR-RP02")), {4}), {})
check("con fórmula que da vacío: no se pisa", fo(con_aviso), {})
check("ya cargada: no se toca",
      fo(solapa(PRIMERA, fila("", A, "segunda posicion", orden="408400000")), {4}), {})
check("con color: no se toca", fo(con_aviso, {4, 5}, {3}), {})
check("sin aviso (Niño): no se toca", fo(solapa(PRIMERA, fila("X 1", "")), {4}), {})
check("denegado: no se toca", fo(solapa(PRIMERA, fila("X 1", "S1/26", "Denegado")), {4}), {})
check("nadie arriba tiene fórmula: nada", fo(con_aviso, {3, 4, 5}), {})
rara = ["", "", '=IF(S99<=12;"AR-RP01")', "", ""]
check("la de arriba mira otra fila: no se copia", cp.planear_formulas(con_aviso, rara, todas(con_aviso)), {})

print("--- escritura (planilla simulada) ---")


class Hoja:
    def __init__(self, rows, formulas, editar=None):
        self.rows, self.f, self.editar, self.lecturas, self.escrito = rows, formulas, editar, 0, []

    def get_all_values(self):
        self.lecturas += 1
        if self.editar and self.lecturas == 2:
            self.editar(self.rows)
        return [list(r) for r in self.rows]

    def get(self, rango, value_render_option=None):
        return [[x] if x else [] for x in self.f]

    def batch_update(self, cambios):
        for c in cambios:
            n = int(re.sub(r"\D", "", c["range"]))
            self.rows[n - 1][dc.COL_B] = c["values"][0][0]
            self.escrito.append(c["range"])

    def copy_range(self, origen, destino, paste_type=None):
        n = int(re.sub(r"\D", "", destino))
        h = int(self.rows[n - 1][dc.COL_R])
        self.rows[n - 1][dc.COL_V] = "AR-RP01" if h <= 12 else "AR-RP03" if h > 20 else "AR-RP02"
        self.escrito.append(destino)


dc.verificar_estructura = lambda s: []
dc.leer_filas_blancas = lambda s, n: set(range(1, n + 1))
copia = lambda rows: [list(r) for r in rows]
F = ["", "Clave RP", formula(3), "", ""]
h = Hoja(copia(UGARTECHE), F)
cp.completar(h)
check("Ugarteche: aviso y clave en las dos filas", h.escrito, ["B4", "B5", "W4", "W5"])
check("... y el caso queda listo con 3 posiciones",
      [[p.clave_retiro for p in a.posiciones] for a in dc.agrupar_pendientes(h.rows[1:], None)],
      [["AR-RP03", "AR-RP01", "AR-RP02"]])
h2 = Hoja(h.rows, ["", "Clave RP", *map(formula, (3, 4, 5))])
cp.completar(h2)
check("segunda pasada: no escribe nada", h2.escrito, [])
h = Hoja(copia(UGARTECHE), F, editar=lambda rows: rows.insert(2, fila("NUEVA 1", "S9/26")))
cp.completar(h)
check("insertaron una fila en el medio: no se escribe el aviso corrido",
      [x for x in h.escrito if x.startswith("B")], [])
dc.leer_filas_blancas = lambda s, n: None
h = Hoja(copia(UGARTECHE), F)
cp.completar(h)
check("sin poder leer el color: no escribe", h.escrito, [])
h.get_all_values = None
check("si algo falla no corta la corrida", cp.completar(h), None)

print(f"\n{'TODO OK' if not fallos else 'FALLARON: ' + str(fallos)}")
sys.exit(1 if fallos else 0)
