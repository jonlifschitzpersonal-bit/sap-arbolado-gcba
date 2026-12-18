# -*- coding: utf-8 -*-
"""Aceptar puntuales cuya orden ya existía (CABELLO 3914, 18/12/2026).

    py test_puntuales_existentes.py          (no toca SAP ni el Drive)
"""
from __future__ import annotations

import logging
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "_alertas"))
logging.disable(logging.CRITICAL)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import drive_client as dc                                              # noqa: E402
import puntuales_existentes as pe                                      # noqa: E402
import sap_aceptar_extracciones as s                                   # noqa: E402
from incidencias import extraer, separar_por_canal                     # noqa: E402

HOY = date(2026, 12, 18)
fallos = []


def check(nombre, obtenido, esperado=True):
    ok = obtenido == esperado
    print("[OK ]" if ok else "[MAL]", nombre, "" if ok else f"\n  esperado={esperado!r} obtenido={obtenido!r}")
    if not ok:
        fallos.append(nombre)


def fila(dire, aviso, est="PROG", cond="Aceptado", mes="diciembre", u="AR-PP01", v="AR-RP01",
         orden="408406701", arme="408406703"):
    r = [""] * 25
    for c, x in ((dc.COL_A, dire), (dc.COL_B, aviso), (dc.COL_C, orden), (dc.COL_D, arme),
                 (dc.COL_E, est), (dc.COL_O, cond), (dc.COL_Q, "fresno"), (dc.COL_R, "10"),
                 (dc.COL_T, mes), (dc.COL_U, u), (dc.COL_V, v)):
        r[c] = x
    return r


def leer(*filas, blancas=frozenset()):
    hdr = [""] * 25
    hdr[dc.COL_T] = "MES DE LIQUIDACION"
    return pe.leer([[""] * 25, hdr, *filas], blancas, HOY)


A = "S01328501/26"
print("--- planilla ---")
l, a = leer(fila("CABELLO 3914", A))
check("orden en PROG con el mes puesto después: se acepta", ([o.arme for o in l], a), (["408406703"], []))
check("sin mes (todavía no se hizo): ni se acepta ni se avisa", leer(fila("X 1", A, mes="")), ([], []))
check("INIC sin orden: es de la otra mitad del flujo",
      leer(fila("X 1", A, est="INIC", orden="", arme="")), ([], []))
check("ya en REOK: nada", leer(fila("X 1", A, est="REOK")), ([], []))
check("mes anterior: se acepta", len(leer(fila("X 1", A, mes="Noviembre"))[0]), 1)
l, a = leer(fila("X 1", A, mes="octubre"))
check("mes viejo: no se acepta y SE AVISA", (l, len(a), "octubre" in a[0]), ([], 1, True))
l, a = leer(fila("X 1", A), fila("", A, cond="segunda posicion", mes=""))
check("mes en una fila y en otra no: se avisa", (l, len(a)), ([], 1))
# JUAN B. JUSTO 663: la 2ª posición sin clave de retiro quedó fuera de la orden.
l, a = leer(fila("JUSTO 663", A), fila("", A, est="", cond="segunda posicion", v="", orden="", arme=""),
            blancas={4})
check("2ª posición sin cargar: NO se acepta y se avisa", (l, len(a), "[4]" in a[0]), ([], 1, True))
l, a = leer(fila("X 1", A), fila("", A, est="", cond="segunda posicion", orden="", arme=""))
check("hermana con color (ya resuelta): no frena", (len(l), a), (1, []))
l, a = pe.leer([[""] * 25, [""] * dc.COL_T + ["MES DE LIQUIDACION"], fila("X 1", A),
                fila("", A, est="", cond="segunda posicion", orden="", arme="")], None, HOY)
check("sin poder leer el color: frena", (l, len(a)), ([], 1))
check("hermana cancelada: no frena",
      len(leer(fila("X 1", A), fila("", A, est="INIC", cond="Denegado", orden="", arme=""))[0]), 1)
l, a = leer(fila("X 1", A), fila("", A, cond="segunda posicion", arme="408400000"))
check("dos ARME distintos en el mismo reclamo: se avisa", (l, len(a)), ([], 1))
check("falta una clave en una fila cargada: se avisa", len(leer(fila("X 1", A, v=""))[1]), 1)
check("col del mes corrida: no toma nada", pe.leer([[""] * 25, [""] * 25, fila("X 1", A)], set(), HOY), ([], []))

print("--- ARME contra planilla ---")
tres = leer(fila("SALGUERO 1225", A, v="AR-RP02"),
            fila("", A, cond="segunda posicion", u="AR-PP02", v="AR-RP02"),
            fila("", A, cond="tercer posicion", u="AR-PP02", v="AR-RP02"))[0][0]


def arme(*claves, status="EJEC", ingpr="ARC", eqfnr="12/2026"):
    return {"aufnr": "408406703", "clase": "ARME", "status": status, "ingpr": ingpr, "eqfnr": eqfnr,
            "operaciones": [(i, c, "1") for i, c in enumerate(claves)]}


SEIS = ("AR-PP01", "AR-RP02", "AR-PP02", "AR-PP02", "AR-RP02", "AR-RP02")
check("6 claves en cualquier orden: coincide", pe.problemas_arme(arme(*SEIS), tres), [])
p = pe.problemas_arme(arme("AR-PP01", "AR-RP02"), tres)
check("ARME con 1 de 3 posiciones: NO coincide y dice cuáles faltan",
      len(p) == 1 and "le faltan AR-PP02, AR-PP02, AR-RP02, AR-RP02" in p[0])
check("clave distinta: no coincide", len(pe.problemas_arme(arme("AR-PP01", "AR-RP01"), tres)), 1)
check("Oper sin leer: no se toca", len(pe.problemas_arme(arme(), tres)), 1)
check("más operaciones que las que se pueden asegurar: no se toca",
      len(pe.problemas_arme(arme(*["AR-PP01"] * 22), tres)), 1)

print("--- aceptar (SAP simulado) ---")
una = leer(fila("CABELLO 3914", A))[0][0]


def simular(antes, despues=None, abre=True, status_ok=True, barra="S"):
    hechos, lecturas = [], [antes, despues or antes]
    s.leer_arme = lambda n: lecturas.pop(0)
    s._get_session = lambda: None
    s._abrir_orden_iw32 = lambda ses, n: hechos.append("IW32") or abre
    s._escribir_grupo_plan = lambda ses: hechos.append("AR3")
    s._escribir_campo_clasif = lambda ses, per: hechos.append(per)
    s._seleccionar_tab = lambda *a: True
    s._fijar_status_orden_scroll = lambda ses, c: hechos.append(c) or status_ok
    s._guardar = lambda ses: hechos.append("GRABAR")
    s._confirmar_advertencias = lambda *a: None
    s._texto_sap = lambda ses: "[S] ''"
    s._tipo_barra = lambda ses: barra
    s.salir_sin_grabar = lambda ses: hechos.append("SALIR")
    try:
        return pe.aceptar(una), hechos
    except Exception as e:
        return str(e), hechos


bien = arme("AR-PP01", "AR-RP01")
acep = arme("AR-PP01", "AR-RP01", status="ACEP", ingpr="AR3")
check("camino normal", simular(bien, acep),
      ("aceptado", ["IW32", "AR3", "12/2026", "TFIN", "ACEP", "GRABAR"]))
check("ya aceptado por una persona: no se toca SAP", simular(acep), ("ya_aceptado", []))
r, h = simular(arme("AR-PP01"))
check("ARME incompleto: no se entra a IW32", ("le faltan AR-RP01" in r, h), (True, []))
r, h = simular(arme("AR-PP01", status="ACEP", ingpr="AR3"))
check("aceptado pero incompleto: no se marca REOK", ("sin marcar REOK" in r, h), (True, []))
r, h = simular(arme("AR-PP01", "AR-RP01", status="CANC"))
check("cancelado: no se toca", ("CANC" in r, h), (True, []))
r, h = simular(bien, status_ok=False)
check("no toma el status: sale SIN grabar", ("GRABAR" in h, h[-1]), (False, "SALIR"))
r, h = simular(bien, bien)
check("grabó pero la relectura no da ACEP: levanta", "sin marcar REOK" in r)
r, h = simular(bien, acep, barra="E")
check("SAP rechaza el grabado: levanta y sale", ("rechazó" in r, h[-1]), (True, "SALIR"))


class Hoja:
    def __init__(self, rows): self.rows = rows
    def get_all_values(self): return [list(r) for r in self.rows]
    def batch_update(self, ups):
        for u in ups:
            self.rows[int(u["range"][1:]) - 1][dc.COL_E] = u["values"][0][0]


print("--- escritura en el Drive ---")
h = Hoja([[""] * 25, [""] * 25, fila("OTRA 1", "S09/26", arme="408400009"), fila("CABELLO 3914", A)])
check("fila corrida: escribe en la del reclamo, no en la vieja",
      (pe.marcar_reok(h, una), h.rows[2][dc.COL_E], h.rows[3][dc.COL_E]), ([4], "PROG", "REOK"))
check("si ya la pasaron a mano, no falla", pe.marcar_reok(h, una), [])

print("--- canales ---")
for nombre, msg, nivel, tecnico in (
        ("dato de la planilla", leer(fila("JUSTO 663", A, mes="octubre"))[1][0], "WARNING", False),
        ("posición sin cargar", leer(fila("JUSTO 663", A), fila("", A, est="", cond="segunda posicion",
                                     orden="", arme=""), blancas={4})[1][0], "WARNING", False),
        ("meses distintos", leer(fila("JUSTO 663", A), fila("", A, cond="segunda posicion", mes=""))[1][0],
         "WARNING", False),
        ("falta clave", leer(fila("JUSTO 663", A, v=""))[1][0], "WARNING", False),
        ("ARME incompleto", f"{una.ident()}: falla al aceptar en SAP — " + simular(arme("AR-PP01"))[0],
         "ERROR", True)):
    tec, oper = separar_por_canal(extraer(f"2026-12-18 14:46:00,000 [{nivel}] {msg}"), "puntuales_aceptados")
    check(f"{nombre}: {'Telegram' if tecnico else 'PDF de Guido'}", (len(tec), len(oper)),
          (1, 0) if tecnico else (0, 1))

print(f"\n{'TODO OK' if not fallos else 'FALLARON: ' + str(fallos)}")
sys.exit(1 if fallos else 0)
