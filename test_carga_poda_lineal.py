"""
Tests del flujo "Carga de órdenes de poda lineal" (Alexis, 22/12/2026).

    py test_carga_poda_lineal.py

No toca SAP ni el Sheet: filas en memoria y dobles de la hoja y de IW33.
Fija: una orden por bloque (renglón en blanco entre cuadras), sólo filas con el
disparador y sin mes de liquidación, el bloque con un problema espera entero y
va al PDF con la dirección, el mes es el de la carga, y el ARME queda en ARC /
EJEC / liberado (no ACEP).
"""
from __future__ import annotations

import sys
from datetime import date

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

import carga_poda_lineal_client as cc
import poda_lineal_client as c

fallos: list[str] = []


def check(nombre, obtenido, esperado):
    ok = obtenido == esperado
    print(f"  {'OK ' if ok else 'MAL'} {nombre}" + ("" if ok else f": {obtenido!r} != {esperado!r}"))
    if not ok:
        fallos.append(nombre)


HDR = ["aviso", "Calle", "Chapa", "Ubicación", "ARRE", "ARME", "Estado SAP",
       "Especie", "Observaciones", "Mes de Liquidación", "clave modelo", "Clave modelo RP",
       "Observaciones"]
IDX = {h: i for i, h in enumerate(HDR) if h != "Observaciones"}
D = "INIC"
HOY = date(2026, 12, 22)


def fila(calle, chapa, ae="AR-P112", af="AR-RP03", estado=D, mes="", aviso="", arre="", arme=""):
    r = [""] * len(HDR)
    for h, v in (("aviso", aviso), ("Calle", calle), ("Chapa", chapa), ("ARRE", arre),
                 ("ARME", arme), ("Estado SAP", estado), ("Mes de Liquidación", mes),
                 ("clave modelo", ae), ("Clave modelo RP", af)):
        r[IDX[h]] = v
    return r


BLANCO = [""] * len(HDR)


def hoja(*filas):
    return [[""] * len(HDR), list(HDR)] + [list(f) for f in filas]


def agrupar(rows, disparador=D):
    return cc.agrupar_carga(rows, disparador, hoy=HOY)


print("\n1. sin disparador definido no carga nada (y la estructura igual se valida)")
rows = hoja(fila("Bullrich", "20"))
check("DISPARADOR de producción: INIC (Alexis, 23/12/2026)", cc.DISPARADOR, "INIC")
check("con None: 0 órdenes, 0 avisos", agrupar(rows, None), ([], []))
try:
    cc.agrupar_carga([[""] * 3, ["aviso", "Calle"]], None)
    check("headers rotos frenan aunque no haya disparador", "no frenó", "frena")
except c.EstructuraCambiada:
    check("headers rotos frenan aunque no haya disparador", "frena", "frena")

print("\n2. una orden por bloque (el ejemplo de la reunión: Bullrich 20 + Zabala 2300)")
rows = hoja(
    fila("bullrich", "20", "AR-P112"),
    fila("bullrich", "24", "AR-P212"),
    fila("bullrich", "36", "AR-P111"),
    BLANCO,
    fila("Zabala", "2360", "AR-P312"),
    fila("Zabala", "2348", "AR-P112"),
    fila("Zabala", "2318", "AR-P212", estado=""),        # sin marcar: no entra
    BLANCO,
    fila("Zabala", "2410", "AR-P312", estado="OPER", arre="408388046", arme="408388048"),
    fila("Thames", "1319", "AR-P312", estado="REOK"),     # vieja, no marcada
    fila("Thames", "1325", "AR-P112", mes="Diciembre"),   # con mes: la toma la aceptación
)
ordenes, avisos = agrupar(rows)
check("2 órdenes", [o.titulo_base() for o in ordenes], ["bullrich 20", "Zabala 2300"])
check("sin avisos", avisos, [])
check("sólo las marcadas", [f.row_index for f in ordenes[1].filas], [7, 8])
o = ordenes[0]
check("mes = el de la carga", o.periodo(), ("01.12.2026", "31.12.2026", "12/2026"))
check("operaciones AE y después AF", o.operaciones(),
      ["AR-P112", "AR-P212", "AR-P111", "AR-RP03", "AR-RP03", "AR-RP03"])
check("clave de registro con cuadra y mes", o.clave_registro(), "carga :: bullrich :: 0 :: 12/2026")

print("\n3. el bloque con un problema espera ENTERO y va al PDF con la dirección")
rows = hoja(
    fila("bullrich", ""), fila("bullrich", ""), fila("bullrich", ""),     # ninguna con chapa
    BLANCO,
    fila("Olleros Av.", "2222", ae=""),
    fila("Olleros Av.", "2229"),
    BLANCO,
    fila("Santa Fe Av.", "3205", aviso="S00489800/26"),
    BLANCO,
    fila("Arenales", "3832"), fila("Arenales", "3910"),                  # dos cuadras
)
ordenes, avisos = agrupar(rows)
check("ninguna orden", ordenes, [])
check("4 avisos, uno por bloque", len(avisos), 4)
check("sin chapa: lo dice con la dirección", "Fila 4 (bullrich): no tiene chapa" in avisos[0], True)
o = agrupar(hoja(fila("bullrich", "20"), fila("bullrich", ""), fila("bullrich", "")))[0][0]
check("chapa sólo en la primera (el ejemplo real): va la misma en todas",
      ([f.destinatario for f in o.filas], o.titulo_base()), (["20"] * 3, "bullrich 20"))
o_, a_ = agrupar(hoja(fila("", "", ae="-")))
check("INIC sin calle ni chapa: al PDF", (o_, len(a_), a_[0].startswith("Fila 3 (sin dirección): dice INIC")), ([], 1, True))
check("sin AE: lo dice", "Fila 7 (Olleros Av. 2222): le falta la clave modelo de poda" in avisos[1], True)
check("con reclamo: lo dice", "trae el reclamo S00489800/26" in avisos[2], True)
check("dos cuadras en un bloque", "mezcla cuadras (arenales 3800, arenales 3900)" in avisos[3], True)

print("\n4. cuadra con una orden abierta, y la misma cuadra en dos bloques")
rows = hoja(
    fila("Zabala", "2360", estado="OPER", arre="408388046", arme="408388048"),
    BLANCO,
    fila("Zabala", "2348"),
    BLANCO,
    fila("Cnel Diaz", "2599"), BLANCO, fila("Cnel. Díaz", "2550"),
)
ordenes, avisos = agrupar(rows)
check("ninguna orden", ordenes, [])
check("orden abierta: lo dice", "ya tiene la orden 408388046 sin liquidar" in avisos[0], True)
CAB = hoja(fila("Zabala", "2.300,00", ae="-", estado="OPER", arre="408388046", arme="408388048"),
           BLANCO, fila("Zabala", "2348"))
check("también con la cabecera '2.300,00'", (agrupar(CAB)[0], "408388046" in agrupar(CAB)[1][0]), ([], True))
check("si esa orden ya se aceptó, la cuadra se puede relevar otra vez",
      len(cc.agrupar_carga(CAB, D, hoy=HOY, verificadas=frozenset({"408388048"}))[0]), 1)
check("dos bloques de la misma cuadra: ninguno se carga", "está en otro bloque" in avisos[1], True)

print("\n5. textos para Guido: operativos y con el caso identificado")
sys.path.insert(0, r"C:\Users\GCBA\Desktop\claude\_alertas")
try:
    import incidencias as inc
    rows = hoja(fila("bullrich", ""), fila("bullrich", ""), BLANCO, fila("", "", ae="-"), BLANCO,
                fila("Santa Fe Av.", "3205", aviso="S00489800/26"), BLANCO,
                fila("Arenales", "3832"), fila("Arenales", "3910"), BLANCO,
                fila("Zabala", "2360", estado="OPER", arre="408388046", arme="408388048"),
                BLANCO, fila("Zabala", "2348"))
    _, avisos = agrupar(rows)
    check("5 avisos", len(avisos), 5)
    for a in avisos:
        check(f"operativo: {a[:50]}…", inc.es_motivo_tecnico(a), False)
        check(f"sin 'aviso ' + palabra: {a[:40]}…", bool(inc.RE_AVISO_INVALIDO.search(a)), False)
except ImportError as e:
    print(f"  (salteado: {e})")

print("\n6. escritura al Drive: ARRE + ARME + OPER en todas las filas del bloque")


class HojaFalsa:
    def __init__(self, rows):
        self.rows = [list(r) for r in rows]

    def get_all_values(self):
        return [list(r) for r in self.rows]

    def batch_update(self, updates):
        from gspread.utils import a1_to_rowcol
        for u in updates:
            r, col = a1_to_rowcol(u["range"])
            fila_ = self.rows[r - 1]
            while len(fila_) < col:
                fila_.append("")
            fila_[col - 1] = u["values"][0][0]


rows = hoja(fila("bullrich", "20"), fila("bullrich", "24", "AR-P212"))
h = HojaFalsa(rows)
o = agrupar(rows)[0][0]
check("escribe", cc.escribir(h, o, "408411226", "408411228", cc.ESTADO_CARGADA), [])
check("las dos filas en OPER", [(r[IDX["ARRE"]], r[IDX["ARME"]], r[IDX["Estado SAP"]]) for r in h.rows[2:]],
      [("408411226", "408411228", "OPER")] * 2)
check("después ya no es candidata", agrupar(h.rows), ([], []))

print("\n7. memoria: una ARRE incierta de la cuadra en otro mes traba la orden")
import main_carga_poda_lineal as mc
o = agrupar(hoja(fila("bullrich", "20")))[0][0]
check("sin nada previo", mc.incierta_de_la_cuadra(o, {}), None)
reg = {"carga :: bullrich :: 0 :: 11/2026": {"arre": "", "fecha": "2026-11-30T13:00:00"}}
check("incierta de noviembre", mc.incierta_de_la_cuadra(o, reg)["fecha"], "2026-11-30T13:00:00")
reg = {"carga :: bullrich :: 0 :: 11/2026": {"arre": "408400001", "arme": "408400002"}}
check("completa de noviembre: no traba (relevamiento nuevo)", mc.incierta_de_la_cuadra(o, reg), None)

check("la carga real espera el OK de Jonathan", mc.CARGA_HABILITADA, False)

print("\n8. motor: el ARME de la carga se verifica como ARC / EJEC / liberado")
try:
    import sap_poda_lineal as sp
    o = agrupar(hoja(fila("bullrich", "20"), fila("bullrich", "24", "AR-P212")))[0][0]
    PER = o.periodo()[2]

    def leido(**extra):
        d = {"aufnr": "408411228", "clase": "ARME", "titulo": "bullrich 20 - PODA LINEAL",
             "status": "EJEC", "status_sistema": "LIB. KKMP PREC", "ingpr": "ARC",
             "ilart": sp.cl_actv_pm(PER), "operaciones": [(k, "") for k in o.operaciones()],
             "stort": "0022", "beber": "C14", "eqfnr": PER}
        d.update(extra)
        return d

    _orig = sp._leer_orden_una_vez
    sp._leer_orden_una_vez = lambda n: leido()
    check("ARC + EJEC + LIB: OK", sp.verificar_arme("408411228", o, aceptado=False), [])
    sp._leer_orden_una_vez = lambda n: leido(status_sistema="ABIE DMNV")
    check("sin liberar: lo dice", "no quedó liberado" in " ".join(
        sp.verificar_arme("408411228", o, aceptado=False)), True)
    sp._leer_orden_una_vez = lambda n: leido(status="ACEP", ingpr="AR3")
    p = sp.verificar_arme("408411228", o, aceptado=False)
    check("aceptado por error: lo dice", any("no EJEC" in x for x in p) and any("AR3" in x for x in p), True)
    sp._leer_orden_una_vez = lambda n: leido(status="ACEP", ingpr="AR3")
    check("la aceptación sigue pidiendo ACEP/AR3", sp.verificar_arme("408411228", o), [])
    sp._leer_orden_una_vez = _orig
    check("ARC para la carga, AR3 para la aceptación",
          (sp.GRUPO_PLAN_ARME_CARGA, sp.STATUS_ARME_CARGA, sp.GRUPO_PLAN_ARME, sp.STATUS_ARME),
          ("ARC", ["EJEC"], "AR3", ["EJEC", "TFIN", "ACEP"]))
except ImportError as e:            # sin win32com no se puede importar el motor
    print(f"  (salteado: {e})")

print("\n" + "=" * 70)
print("TODO OK" if not fallos else f"{len(fallos)} FALLO(S): {fallos}")
sys.exit(1 if fallos else 0)
