"""
Tests del flujo "Aceptación de extracciones" (lado Drive).

    py test_aceptar_extracciones.py

No toca SAP ni el Sheet. Fija lo que mostró Alexis (videollamada 15/12/2026):
candidata = mes de liquidación + OPER + ARRE y ARME; se carga lo EJECUTADO (no el
relevamiento); hormigón y cordón no tienen 'Clave modelo' y frenan hasta que
Guido conteste; el bloque de ejecución se ubica anclado a 'Clave modelo ext'.
"""
from __future__ import annotations

import sys

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

import aceptar_extracciones_client as c

fallos: list[str] = []


def check(nombre, obtenido, esperado):
    ok = obtenido == esperado
    print(f"  {'OK ' if ok else 'MAL'} {nombre}" + ("" if ok else f": {obtenido!r} != {esperado!r}"))
    if not ok:
        fallos.append(nombre)


# Layout real de EXTRACCIONES (fila 2, 15/12/2026), recortado a lo que importa
# pero con los headers repetidos del relevamiento que confunden a un buscador ingenuo.
HDR = ["Dirección", "Aviso", "ARRE", "ARME", "Estado SAP", "Observaciones",
       "Tipo de extraccion", "Plantera", "M Lineales (AR-RV37)", "m² Mosaico (AR-RV35)",
       "m²  HA              (AR-RV36)", "m cordon (AR-CC01)", "Mes planificada", "Estado",
       "Mes de Liquidación", "Foto", "Imagen", "Tipo de extraccion", "Clave modelo ext",
       "m lineal (AR-RV37)", "Clave modelo", "m² mosaico (AR-RV35)", "m² hormigón (AR-RV36)",
       "m cordon  (AR-CC01) ", "Clave modelo", "DIRRECION", "Tipo de extraccion"]
I_EXT = HDR.index("Clave modelo ext")


def fila(dir_, mes="diciembre", estado="OPER", arre="408372035", arme="408372036",
         aviso="S00995308/26", tipo="Extraccion y vereda", ext="AR-EA09",
         lineal="", clave_lineal=None, mosaico="", clave_mosaico=None,
         hormigon="", cordon="", relev_lineal="4,8"):
    r = [""] * len(HDR)
    r[0], r[1], r[2], r[3], r[4] = dir_, aviso, arre, arme, estado
    r[HDR.index("M Lineales (AR-RV37)")] = relev_lineal
    r[HDR.index("Mes de Liquidación")] = mes
    r[I_EXT - 1], r[I_EXT] = tipo, ext
    r[I_EXT + 1] = lineal
    r[I_EXT + 2] = ("AR-RV37" if lineal else "") if clave_lineal is None else clave_lineal
    r[I_EXT + 3] = mosaico
    r[I_EXT + 4] = hormigon
    r[I_EXT + 5] = cordon
    r[I_EXT + 6] = ("AR-RV35" if mosaico else "") if clave_mosaico is None else clave_mosaico
    return r


def hoja(*filas):
    return [[""] * len(HDR), list(HDR)] + [list(f) for f in filas]


print("\n1. columnas: el bloque de ejecución anclado a 'Clave modelo ext'")
cols = c.resolver_columnas(HDR)
check("m lineal de EJECUCIÓN (no el del relevamiento)", cols["m_lineal"], I_EXT + 1)
check("m² mosaico de EJECUCIÓN (no el 'm² Mosaico' del relevamiento)", cols["m2_mosaico"], I_EXT + 3)
check("las dos 'Clave modelo'", (cols["clave_m_lineal"], cols["clave_mosaico"]), (I_EXT + 2, I_EXT + 6))
movido = HDR[:I_EXT + 1] + ["m² mosaico (AR-RV35)", "m lineal (AR-RV37)"] + HDR[I_EXT + 3:]
for roto, que in ((movido, "columnas del bloque permutadas"),
                  ([h for h in HDR if h != "Mes de Liquidación"], "falta el mes")):
    try:
        c.resolver_columnas(roto)
        check(f"frena con {que}", "no frenó", "EstructuraCambiada")
    except c.EstructuraCambiada:
        check(f"frena con {que}", "EstructuraCambiada", "EstructuraCambiada")


print("\n2. cantidades")
check("coma y punto -> coma", [c.parsear_cantidad(x) for x in ("8,2", "8.2", "7", "")],
      ["8,2", "8,2", "7", None])
try:
    c.parsear_cantidad("o")
    check("'o' no es número", "no levantó", "ValueError")
except ValueError:
    check("'o' no es número", "ValueError", "ValueError")


print("\n3. filtro (casos reales del 15/12/2026 + bordes)")
filas, avisos = c.filtrar(hoja(
    fila("ZABALA 1900", lineal="8,2", mosaico="7"),
    fila("ZABALA 2348", aviso="S00995322/26", arme="408372038", ext="AR-EA12",
         lineal="4,8", cordon="2,4"),
    fila("MIGUELETES 775", arme="408375562", ext="AR-EA10", lineal="4,8", mosaico="4"),
    fila("URIARTE 1284", mes="Cancelado"),
    fila("YA ACEPTADA", estado="REOK", lineal="1"),
    fila("SIN MES", mes="", lineal="1"),
    fila("SIN CREAR", estado="INIC", arre="", arme="", lineal="1"),
    fila("MES RARO", mes="dic", lineal="1"),
    fila("SIN EJECUCION", ext=""),
    fila("VEREDA SIN CANTIDAD"),
    fila("SOLO EXTRACCION", tipo="Extraccion"),
    fila("CLAVE CRUZADA", lineal="3", clave_lineal="AR-RV35"),
    fila("CANTIDAD TEXTO", mosaico="o"),
    fila("CON HORMIGON", hormigon="5"),
))
check("se aceptan", [f.direccion for f in filas],
      ["ZABALA 1900", "ZABALA 2348", "MIGUELETES 775", "VEREDA SIN CANTIDAD",
       "SOLO EXTRACCION", "CON HORMIGON"])
por_dir = {f.direccion: f for f in filas}
z = por_dir["ZABALA 1900"]
check("ZABALA 1900: lo EJECUTADO (8,2), no lo relevado (4,8)", z.operaciones,
      [("AR-RV37", "8,2"), ("AR-RV35", "7")])
check("ZABALA 1900: período diciembre", z.periodo()[2][:2], "12")
check("ZABALA 2348: el cordón va con AR-CC01 (Guido, 15/12)", por_dir["ZABALA 2348"].operaciones,
      [("AR-RV37", "4,8"), ("AR-CC01", "2,4")])
check("hormigón va con AR-RV36", por_dir["CON HORMIGON"].operaciones, [("AR-RV36", "5")])
check("vereda sin cantidad: se acepta sin vereda (Guido, 15/12)",
      por_dir["VEREDA SIN CANTIDAD"].operaciones, [])
check("sólo extracción: acepta sin posiciones de vereda", por_dir["SOLO EXTRACCION"].operaciones, [])
check("cancelada / ya REOK / sin mes: no avisan",
      any(x in a for a in avisos for x in ("URIARTE", "YA ACEPTADA", "SIN MES")), False)
for dato, texto in {"SIN CREAR": "no está cargada", "MES RARO": "no es un mes",
                    "SIN EJECUCION": "Clave modelo ext",
                    "CLAVE CRUZADA": "AR-RV35", "CANTIDAD TEXTO": "no es un número"}.items():
    check(f"aviso de {dato}", any(dato in a and texto in a for a in avisos), True)
check("los avisos identifican con dirección + aviso",
      all(" / S00" in a.split(":")[0] for a in avisos), True)


print("\n4. orden en SAP vs ejecución (antes de tocar nada)")
import sap_aceptar_extracciones as s

zab = filas[0]                                   # AR-EA09 + RV37 8,2 + RV35 7
p = s.plan_cambios([(0, "AR-EA09", "1"), (1, "AR-RV37", "4,8"), (2, "AR-RV35", "4,4")], zab)
check("relevamiento cargado: se actualizan las dos cantidades",
      (p.problemas, p.actualizar, p.agregar),
      ([], [(1, "AR-RV37", "4,8", "8,2"), (2, "AR-RV35", "4,4", "7")], []))
p = s.plan_cambios([(0, "AR-EA09", "1")], zab)
check("sólo la extracción: se agregan las dos posiciones",
      (p.problemas, p.actualizar, p.agregar), ([], [], [("AR-RV37", "8,2"), ("AR-RV35", "7")]))
p = s.plan_cambios([(0, "AR-EA09", "1"), (1, "AR-RV37", "8,2"), (2, "AR-RV35", "7,0")], zab)
check("ya coincide (7 = 7,0): no hay nada que cambiar", (p.problemas, p.vacio()), ([], True))
p = s.plan_cambios([(0, "AR-EA09", "1"), (1, "AR-RV37", "4,8"), (2, "AR-RV36", "5")], zab)
check("posición que la ejecución no trae: SE BORRA (Guido, 15/12)",
      (p.problemas, p.actualizar, p.borrar, p.agregar),
      ([], [(1, "AR-RV37", "4,8", "8,2")], [(2, "AR-RV36", "5")], [("AR-RV35", "7")]))
sin_vereda = por_dir["VEREDA SIN CANTIDAD"]
p = s.plan_cambios([(0, "AR-EA09", "1"), (1, "AR-RV37", "4,8"), (2, "AR-RV35", "4,4")], sin_vereda)
check("ejecución sin vereda: se borra la vereda del relevamiento, queda la extracción",
      (p.problemas, [c for _, c, _ in p.borrar], p.agregar), ([], ["AR-RV37", "AR-RV35"], []))
p = s.plan_cambios([(0, "AR-EA12", "1")], zab)
check("clave de extracción distinta: NO se acepta (lleva los datos del árbol)",
      (any("AR-EA09" in x for x in p.problemas), p.vacio()), (True, True))
p = s.plan_cambios([(0, "AR-EA09", "1"), (1, "AR-RV37", "1"), (2, "AR-RV37", "2")], zab)
check("clave repetida en la orden: NO se acepta", any("repetidas" in x for x in p.problemas), True)

d_ok = {"clase": "ARME", "status": "ACEP", "ingpr": "AR3", "eqfnr": "12/2026",
        "operaciones": [(0, "AR-EA09", "1"), (1, "AR-RV37", "8,2"), (2, "AR-RV35", "7")]}
check("verificación: aceptada como se cargó", s.problemas_aceptada(d_ok, zab), [])
d_mal = dict(d_ok, ingpr="ARC", eqfnr="09/2026",
             operaciones=[(0, "AR-EA09", "1"), (1, "AR-RV37", "4,8"), (2, "AR-RV35", "7")])
check("verificación: detecta grupo, campo clasif. y cantidad",
      len(s.problemas_aceptada(d_mal, zab)), 3)


print()
if fallos:
    print(f"FALLARON {len(fallos)}: {fallos}")
    sys.exit(1)
print("Todos los tests OK")
